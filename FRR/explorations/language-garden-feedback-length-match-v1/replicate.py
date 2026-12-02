"""Generate length-matched feedback replays or audit their archived traces."""
import argparse
from collections import Counter
import importlib.metadata
import json
from pathlib import Path
import platform
import random
import sys

from scorer import assess, check

HERE = Path(__file__).resolve().parent
PARENT = "eb810042eb201ad0082a7d6c843bdd20e08fd5ca"
REACTIONS = (
    "Your answer has been recorded.",
    "Your practice answer was recorded.",
    "Your answer for this was recorded.",
    "Your answer to that was recorded.",
    "Your previous answer has been recorded.",
    "Your answer for this row was recorded.",
    "Your answer to this question was recorded.",
    "Your response to the previous question was recorded.",
    "I recorded your answer to the practice row.",
    "Your response to the last row was recorded.",
    "The previous practice response is now recorded.",
)
ARMS = ("fresh", "neutral", "feedback")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "run", "audit"))
    parser.add_argument("--reference", type=Path, default=HERE.parent / "language-garden-practice-feedback-v1")
    parser.add_argument("--model-dir", type=Path)
    args = parser.parse_args()
    reference = args.reference.resolve()
    sys.path.insert(0, str(reference))
    from study import MODEL, digest, generate, Guard, message, opening, prompt, read, row, rows, verify_weights, write
    from transformers import AutoTokenizer

    model_dir = args.model_dir or MODEL
    contract = read(reference / "CONTRACT.json")
    manifest = read(reference / "MANIFEST.json")["sha256"]
    dependencies = ("study.py", "generation.py", "runtime_reference.py", "CONTRACT.json",
                    "MANIFEST.json", "SUMMARY.json")
    for name in dependencies:
        if name != "MANIFEST.json" and digest(reference / name) != manifest[name]:
            raise ValueError(f"Reference file changed: {name}")
    for name, expected in contract["asset_sha256"].items():
        if digest(model_dir / name) != expected:
            raise ValueError(f"Unexpected model asset: {name}")
    versions = {name: importlib.metadata.version(name) for name in contract["packages"]}
    if versions != contract["packages"] or platform.python_version() != contract["python"]:
        raise ValueError("Runtime version does not match")
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True, trust_remote_code=False)

    def tokens(messages):
        return tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)

    def correction(case):
        return f"The correct repeated word was {case['gold']}."

    def match_reaction(previous, next_cases):
        text = correction(previous)
        expected = [len(tokens(opening(text + "\n\n" + prompt(n)))) for n in next_cases]
        for acknowledgment in REACTIONS:
            actual = [len(tokens(opening(acknowledgment + "\n\n" + prompt(n)))) for n in next_cases]
            if actual == expected:
                return acknowledgment
        raise ValueError(f"Unable to match reaction length for {previous['id']}")

    blocks = [
        {
            "id": "one",
            "practice": [row("beach", "shell", "sand", "AAB"),
                         row("table", "glass", "plate", "ABB"),
                         row("woods", "pine", "oak", "ABA")],
            "test": rows([("farm", "cow", "hen"), ("drawing", "chalk", "paint")]),
        },
        {
            "id": "two",
            "practice": [row("street", "bus", "bike", "ABB"),
                         row("metal", "gold", "tin", "ABA"),
                         row("park", "bench", "grass", "AAB")],
            "test": rows([("sky", "star", "moon"), ("meal", "rice", "beans")]),
        },
    ]
    for block in blocks:
        a, b, c = block["practice"]
        block["reactions"] = [
            match_reaction(a, [b]), match_reaction(b, [c]), match_reaction(c, block["test"])
        ]
        for sample in block["test"]:
            assert sum(word == sample["gold"] for word in sample["values"]) == 2
    practice_words = {w for b in blocks for c in b["practice"] for w in c["values"]}
    test_words = {w for b in blocks for c in b["test"] for w in c["values"]}
    assert practice_words.isdisjoint(test_words) and len(test_words) == 8
    assert [sum(c["values"][i] == c["gold"] for b in blocks for c in b["test"])
            for i in range(3)] == [8, 8, 8]

    earlier = read(reference / "SUMMARY.json")["by_case"]
    checked = []
    for old in earlier:
        path = reference / "traces" / f"{trace_name(old)}.json"
        if digest(path) != manifest[path.relative_to(reference).as_posix()]:
            raise ValueError("Reference trace hash mismatch")
        archived = read(path)
        reviewed = assess(old["case"], archived["reply"]["text"])["picked"]
        checked.append({"name": path.stem, "reviewed": old["review_picked"], "now": reviewed})
    expected_prior_correct = {"fresh": 4, "feedback": 4, "acknowledge": 2}
    for arm, expected in expected_prior_correct.items():
        assert sum(c["now"] == item["case"]["gold"] for c, item in zip(checked, earlier, strict=True)
                   if item["arm"] == arm) == expected
    checks = {"fixtures": check(), "earlier_replies": len(checked),
              "differences": [c for c in checked if c["reviewed"] != c["now"]]}
    cases = [(block["id"], arm, row["id"]) for block in blocks for row in block["test"] for arm in ARMS]
    random.Random(1843).shuffle(cases)
    frozen = {
        "parent_commit": PARENT, "checks": checks, "blocks": blocks, "evaluation_order": cases,
        "reference_sha256": {name: digest(reference / name) for name in dependencies},
        "sha256": {name: digest(HERE / name) for name in ("replicate.py", "scorer.py", "PROTOCOL.md")},
    }
    # Materialize JSON arrays so equality checks also cover the recorded schedule.
    frozen = json.loads(json.dumps(frozen))
    lock = HERE / "INPUTS.json"
    if args.mode == "freeze":
        write(lock, frozen)
        print(json.dumps(checks), flush=True)
        return
    if read(lock) != frozen:
        raise ValueError("Study changed after freezing")

    directory = HERE / "traces"
    execute = args.mode == "run"
    if execute:
        import torch
        from transformers import AutoModelForCausalLM

        torch.set_num_threads(2)
        directory.mkdir(exist_ok=True)
        model = AutoModelForCausalLM.from_pretrained(
            model_dir, local_files_only=True, trust_remote_code=False, use_safetensors=True,
            dtype=torch.float32, attn_implementation="eager"
        )
        model.requires_grad_(False).eval()
        verify_weights(contract, model)
        guard = Guard(5153960755, HERE / "resources.jsonl")
    records = []

    def contact(name, block, arm, sample, messages):
        path = directory / f"{name}.json"
        ids = tokens(messages)
        if len(ids) > 7936 or any(t in m["content"] for m in messages
                                  for t in tokenizer.all_special_tokens):
            raise ValueError("Invalid chat input")
        if execute and not path.exists():
            replied = generate(model, tokenizer, messages, guard, name)
            verify_weights(contract, model)
            write(path, {"name": name, "block": block, "arm": arm, "case": sample,
                         "reply": replied, "tensor_digest_after": contract["tensor_digest"]})
        record = read(path)
        reply = record["reply"]
        generated = reply["generated_token_ids"]
        eos = tokenizer.eos_token_id
        expected = (name, block, arm, sample, contract["tensor_digest"])
        if tuple(record[key] for key in ("name", "block", "arm", "case", "tensor_digest_after")) != expected:
            raise ValueError("Trace metadata mismatch")
        if (reply["run_id"] != name or reply["messages"] != messages or reply["input_token_ids"] != ids
                or reply["decoder"] != "greedy_argmax" or not 1 <= len(generated) <= 256
                or eos in generated[:-1]
                or reply["text"] != tokenizer.decode(generated, skip_special_tokens=True)
                or reply["stop"] != ("eos" if generated[-1] == eos else "token_limit")
                or (generated[-1] != eos and len(generated) != 256)):
            raise ValueError("Reply or prompt trace mismatch")
        record = {"name": name, "block": block, "arm": arm, "case": sample,
                  **assess(sample, reply["text"]), "stop": reply["stop"], "input_tokens": len(ids)}
        records.append(record)
        if execute:
            print(name, record["picked"], len(ids), reply["stop"], flush=True)
        return message("assistant", reply["text"])

    evaluation = {}
    for block in blocks:
        label = block["id"]
        practice = block["practice"]
        neutral = opening(prompt(practice[0]))
        feedback = list(neutral)
        for i, sample in enumerate(practice):
            if i:
                neutral.append(message("user", block["reactions"][i - 1] + "\n\n" + prompt(sample)))
                feedback.append(message("user", correction(practice[i - 1]) + "\n\n" + prompt(sample)))
            if len(tokens(neutral)) != len(tokens(feedback)):
                raise ValueError("Length mismatch at practice boundary")
            answer = contact(f"practice-{label}-{i + 1}", label, "practice", sample, list(neutral))
            neutral.append(answer)
            feedback.append(answer)
        for sample in block["test"]:
            by_arm = {
                "fresh": opening(prompt(sample)),
                "neutral": [*neutral, message("user", block["reactions"][-1] + "\n\n" + prompt(sample))],
                "feedback": [*feedback, message("user", correction(practice[-1]) + "\n\n" + prompt(sample))],
            }
            if len(tokens(by_arm["neutral"])) != len(tokens(by_arm["feedback"])):
                raise ValueError("Length mismatch at held-out evaluation")
            for arm, messages in by_arm.items():
                evaluation[label, arm, sample["id"]] = sample, messages
    for block, arm, name in frozen["evaluation_order"]:
        sample, messages = evaluation[block, arm, name]
        contact(f"test-{block}-{arm}-{name}", block, arm, sample, messages)
    if {p.stem for p in directory.glob("*.json")} != {r["name"] for r in records}:
        raise ValueError("Unexpected trace set")
    summary = summarize(records)
    result = HERE / "RESULTS.json"
    if execute and not result.exists():
        write(result, summary)
    elif read(result) != summary:
        raise ValueError("Result does not match recomputation")
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))


def trace_name(item):
    arm = item["arm"]
    case = item["case"]["id"]
    if arm == "practice-shared":
        return arm
    if arm.startswith("practice-"):
        return f"{arm}-{case}"
    if arm in ("fresh", "feedback", "acknowledge"):
        return f"transfer-{arm}-{case}"
    return f"wording-{arm}-{case}"


def summarize(rows):
    evaluations = {arm: {r["case"]["id"]: r for r in rows if r["arm"] == arm} for arm in ARMS}
    summary = {}
    for arm, cases in evaluations.items():
        totals = Counter(r["case"]["id"].rsplit("-", 1)[0] for r in cases.values())
        correct = Counter(r["case"]["id"].rsplit("-", 1)[0]
                          for r in cases.values() if r["correct"])
        summary[arm] = {
            "correct": sum(correct.values()), "calls": len(cases),
            "exact": sum(r["exact_correct"] for r in cases.values()),
            "no_identified_row_word": sum(r["picked"] is None for r in cases.values()),
            "families": {f: [correct[f], count] for f, count in sorted(totals.items())},
            "switch_pairs_correct": sum(cases[f"{f}-{shape}"]["correct"] and
                                        cases[f"{f}-abb"]["correct"]
                                        for f in totals for shape in ("aab", "aba")),
            "input_lengths": sorted({r["input_tokens"] for r in cases.values()}),
        }
    changes = {}
    target = evaluations["feedback"]
    for arm in ("neutral", "fresh"):
        compare = evaluations[arm]
        changes[arm] = {
            "gains": sorted(name for name, r in target.items() if r["correct"] and not compare[name]["correct"]),
            "losses": sorted(name for name, r in target.items() if compare[name]["correct"] and not r["correct"]),
        }
    return {"calls": len(rows), "stops": dict(Counter(r["stop"] for r in rows)),
            "evaluation": summary, "feedback_vs": changes, "rows": rows}


if __name__ == "__main__":
    main()
