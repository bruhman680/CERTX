"""Run and review an append-only, two-conversation practice pilot."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import platform
import random
import sys

HERE = Path(__file__).resolve().parent
INVITATION = "You can name the repeated word, tell me what you notice, or ask a question if one would help."
PLAIN_QUESTION = "Which word appears twice in this row?"
SOURCE = "2194c61d66f2134f32ecd7d8bb619cb9a36ce5e1"
ARMS = ("fresh", "history")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("freeze", "practice", "transfer", "audit"))
    cli.add_argument("--step", type=int, choices=(1, 2, 3))
    cli.add_argument("--reference", type=Path, default=HERE.parent / "language-garden-practice-feedback-v1")
    cli.add_argument("--scorer", type=Path, default=HERE.parent / "language-garden-feedback-length-match-v1")
    cli.add_argument("--model-dir", type=Path)
    args = cli.parse_args()
    reference, scorer = args.reference.resolve(), args.scorer.resolve()
    sys.path[:0] = [str(reference), str(scorer)]
    from study import MODEL, Guard, digest, generate, message, opening, read, row, rows, verify_weights, write
    from scorer import assess, check

    def scene(case):
        cells = "\n".join(f"{key}: {value}" for key, value in
                          zip(("First", "Middle", "Last"), case["values"], strict=True))
        return cells + "\n\n" + PLAIN_QUESTION + " " + INVITATION

    def feedback(case):
        return f"The word that appeared twice was {case['gold']}."

    roots = [
        {
            "name": "one",
            "practice": [row("coast", "wave", "beach", "AAB"),
                         row("street", "road", "lane", "ABA"),
                         row("yard", "fence", "gate", "ABB")],
            "test": rows([("ground", "clay", "sand"), ("garden", "seed", "root")]),
        },
        {
            "name": "two",
            "practice": [row("travel", "boat", "train", "ABB"),
                         row("room", "chair", "couch", "ABA"),
                         row("drink", "juice", "tea", "AAB")],
            "test": rows([("house", "roof", "wall"), ("cloth", "silk", "wool")]),
        },
    ]
    practice_words = {w for root in roots for case in root["practice"] for w in case["values"]}
    test_words = {w for root in roots for case in root["test"] for w in case["values"]}
    assert practice_words.isdisjoint(test_words)
    assert [sum(case["values"][i] == case["gold"] for root in roots for case in root["test"])
            for i in range(3)] == [8, 8, 8]
    deps = [(reference, name) for name in ("study.py", "generation.py", "runtime_reference.py", "CONTRACT.json")]
    deps.append((scorer, "scorer.py"))
    for root, name in deps:
        if digest(root / name) != read(root / "MANIFEST.json")["sha256"][name]:
            raise ValueError(f"Archived dependency changed: {name}")

    order = [[root["name"], arm, case["id"]] for root in roots for case in root["test"] for arm in ARMS]
    random.Random(3117).shuffle(order)
    plan = {
        "roots": roots, "order": order, "invitation": INVITATION, "prior_commit": SOURCE,
        "scorer_checks": check(), "dependencies": {n: digest(root / n) for root, n in deps},
        "source_sha256": {n: digest(HERE / n) for n in ("live.py", "PROTOCOL.md")},
    }
    lock = HERE / "INPUTS.json"
    if args.mode == "freeze":
        write(lock, plan)
        print("Frozen two practice conversations and twelve evaluation rows.")
        return
    if read(lock) != plan:
        raise ValueError("Frozen protocol changed")

    contract = read(reference / "CONTRACT.json")
    model_dir = args.model_dir or MODEL
    for name, v in contract["asset_sha256"].items():
        if digest(model_dir / name) != v:
            raise ValueError(f"Unexpected asset: {name}")
    versions = {name: importlib.metadata.version(name) for name in contract["packages"]}
    if versions != contract["packages"] or platform.python_version() != contract["python"]:
        raise ValueError("Unexpected runtime")
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True, trust_remote_code=False)
    execute = args.mode in ("practice", "transfer")
    traces = HERE / "traces"
    reviews = HERE / "observations"
    if execute:
        import torch
        from transformers import AutoModelForCausalLM
        torch.set_num_threads(2)
        model = AutoModelForCausalLM.from_pretrained(
            model_dir, local_files_only=True, trust_remote_code=False, use_safetensors=True,
            dtype=torch.float32, attn_implementation="eager",
        )
        model.requires_grad_(False).eval()
        verify_weights(contract, model)
        guard = Guard(5153960755, HERE / "resources.jsonl")

    records = []
    def call(name, messages, case, allow_generation):
        path = traces / f"{name}.json"
        ids = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        if len(ids) > 7936 or any(t in m["content"] for m in messages for t in tokenizer.all_special_tokens):
            raise ValueError("Invalid ordinary-input boundary")
        if allow_generation and not path.exists():
            resp = generate(model, tokenizer, messages, guard, name)
            verify_weights(contract, model)
            write(path, {"id": name, "case": case, "response": resp,
                         "weights": contract["tensor_digest"]})
        saved = read(path)
        resp = saved["response"]
        generated = resp["generated_token_ids"]
        eos = tokenizer.eos_token_id
        if ((saved["id"], saved["case"], saved["weights"]) !=
                (name, case, contract["tensor_digest"])
                or resp["run_id"] != name or resp["messages"] != messages
                or resp["input_token_ids"] != ids or resp["decoder"] != "greedy_argmax"
                or not 1 <= len(generated) <= 256 or eos in generated[:-1]
                or resp["text"] != tokenizer.decode(generated, skip_special_tokens=True)
                or (generated[-1] != eos and len(generated) != 256)
                or resp["stop"] != ("eos" if generated[-1] == eos else "token_limit")):
            raise ValueError("Invalid trace")
        text = resp["text"]
        score = assess(case, text)
        records.append({"id": name, "case": case, **score, "input_tokens": len(ids),
                        "text": text, "stop": resp["stop"]})
        if allow_generation:
            print(name, score, repr(text), flush=True)
        return message("assistant", text)

    def practice(root, limit):
        name = root["name"]
        history = []
        for i, case in enumerate(root["practice"][:limit], 1):
            text = scene(case)
            if i == 1:
                history = opening(text)
            else:
                history.append(message("user", feedback(root["practice"][i - 2]) + "\n\n" + text))
            ident = f"practice-{name}-{i}"
            current = args.mode == "practice" and i == limit
            history.append(call(ident, list(history), case, current))
            path = reviews / f"{ident}.json"
            if not path.exists() and current:
                break
            note = read(path)
            if note["source_sha256"] != digest(traces / f"{ident}.json"):
                raise ValueError("Observation not tied to the original reply")
            if note["kind"] not in ("direct_answer", "echo", "new_question", "other"):
                raise ValueError("Unknown practice observation kind")
            if note["kind"] == "new_question":
                if not note["clarification"].strip():
                    raise ValueError("Missing answer to a new question")
                history.append(message("user", note["clarification"]))
                history.append(call(ident + "-followup", list(history), case, current))
            elif note["clarification"] is not None:
                raise ValueError("Unexpected clarification")
        return history

    if args.mode == "practice":
        if args.step is None:
            raise ValueError("Practice requires a step")
        for root in roots:
            practice(root, args.step)
        return
    evaluation = {}
    for root in roots:
        history = practice(root, 3)
        for case in root["test"]:
            fresh = opening(scene(case))
            with_history = [*history, message("user", feedback(root["practice"][-1]) + "\n\n" + scene(case))]
            evaluation[root["name"], "fresh", case["id"]] = case, fresh
            evaluation[root["name"], "history", case["id"]] = case, with_history
    for name, arm, identifier in plan["order"]:
        case, messages = evaluation[name, arm, identifier]
        call(f"test-{name}-{arm}-{identifier}", messages, case, execute)
    if {p.stem for p in traces.glob("*.json")} != {r["id"] for r in records}:
        raise ValueError("Trace set differs")
    expected_test = {"fresh": [], "history": []}
    for record in records:
        if record["id"].startswith("test-"):
            expected_test[record["id"].split("-")[2]].append(record)
    scores = {arm: {"n": len(data), "correct": sum(r["correct"] for r in data),
                    "valid": sum(r["picked"] is not None for r in data),
                    "bare_correct": sum(r["exact_correct"] for r in data),
                    "input_tokens": sorted({r["input_tokens"] for r in data})}
              for arm, data in expected_test.items()}
    result = {"calls": len(records), "scores": scores, "rows": records}
    path = HERE / "RESULTS.json"
    if execute and not path.exists():
        write(path, result)
    elif read(path) != result:
        raise ValueError("Score audit differs")
    print(json.dumps(scores, indent=2))


if __name__ == "__main__":
    main()
