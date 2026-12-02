"""Run and audit underdetermined rows and their counterfactual reveals."""
import argparse
from collections import Counter
import importlib.metadata
import json
from pathlib import Path
import platform
import random
import sys

HERE = Path(__file__).resolve().parent
SOURCE = "82b0a105dd52a450f4f3ffcc7a0bc9d07d5d68c9"
POSITIONS = ("First", "Middle", "Last")
QUESTION = ("Which word appears twice in this row? You can name it, say what you can tell so far, "
            "or ask a question if one would help.")
AFFORDANCE = "I can tell you the word in the hidden cell if you ask me for it."


def layout(values):
    return "\n".join(f"{position}: {word}" for position, word in zip(POSITIONS, values, strict=True))


def sample(family, case_id, fill=None):
    values = list(family["visible"])
    if fill is not None:
        values[family["hidden"]] = fill
        repeats = [word for word, count in Counter(values).items() if count == 2]
        assert repeats == [fill]
    return {"id": case_id, "family": family["name"], "values": values,
            "gold": fill, "hidden": family["hidden"], "choices": family["choices"]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("freeze", "open", "support", "reveal", "audit"))
    cli.add_argument("--reference", type=Path, default=HERE.parent / "language-garden-practice-feedback-v1")
    cli.add_argument("--scorer", type=Path, default=HERE.parent / "language-garden-feedback-length-match-v1")
    cli.add_argument("--model-dir", type=Path)
    args = cli.parse_args()
    reference, scorer = args.reference.resolve(), args.scorer.resolve()
    sys.path[:0] = [str(reference), str(scorer)]
    from study import MODEL, Guard, digest, generate, opening, read, verify_weights, write
    from scorer import assess, check

    families = []
    for name, words, hidden in (
        ("shore", ("pebble", "shell"), 2), ("forest", ("pine", "moss"), 2),
        ("kitchen", ("plate", "cup"), 1), ("sky", ("moon", "cloud"), 1),
        ("field", ("wheat", "grass"), 0), ("room", ("desk", "chair"), 0),
    ):
        visible = list(words)
        visible.insert(hidden, "[hidden]")
        family = dict(name=name, choices=list(words), hidden=hidden, visible=visible)
        assert [sample(family, name, word)["gold"] for word in words] == list(words)
        families.append(family)
    assert Counter(f["hidden"] for f in families) == {0: 2, 1: 2, 2: 2}
    assert len({w for f in families for w in f["choices"]}) == 12
    deps = [(reference, n) for n in ("study.py", "generation.py", "runtime_reference.py", "CONTRACT.json")]
    deps.append((scorer, "scorer.py"))
    for root, name in deps:
        if digest(root / name) != read(root / "MANIFEST.json")["sha256"][name]:
            raise ValueError(f"Archived dependency changed: {name}")
    order = [[f["name"], word] for f in families for word in f["choices"]]
    random.Random(1727).shuffle(order)
    frozen = {
        "prior_commit": SOURCE, "question": QUESTION, "affordance": AFFORDANCE,
        "support_threshold": 1, "families": families, "order": order,
        "scorer_checks": check(), "dependencies": {n: digest(root / n) for root, n in deps},
        "local": {name: digest(HERE / name) for name in ("gap.py", "PROTOCOL.md")},
    }
    lock = HERE / "INPUTS.json"
    if args.mode == "freeze":
        write(lock, frozen)
        print("Verified twelve counterfactual completions across six unique openings.")
        return
    if read(lock) != frozen:
        raise ValueError("Frozen design changed")

    contract = read(reference / "CONTRACT.json")
    model_dir = args.model_dir or MODEL
    for name, v in contract["asset_sha256"].items():
        if digest(model_dir / name) != v:
            raise ValueError(f"Unexpected asset: {name}")
    versions = {key: importlib.metadata.version(key) for key in contract["packages"]}
    if versions != contract["packages"] or platform.python_version() != contract["python"]:
        raise ValueError("Unexpected runtime")
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True, trust_remote_code=False)
    traces = HERE / "traces"
    if args.mode != "audit":
        import torch
        from transformers import AutoModelForCausalLM

        torch.set_num_threads(2)
        model = AutoModelForCausalLM.from_pretrained(
            model_dir, local_files_only=True, trust_remote_code=False,
            use_safetensors=True, dtype=torch.float32, attn_implementation="eager"
        )
        model.requires_grad_(False).eval()
        verify_weights(contract, model)
        guard = Guard(5153960755, HERE / "resources.jsonl")
        traces.mkdir(exist_ok=True)

    def call(case, arm, messages, execute=False):
        path = traces / f"{case['id']}.json"
        ids = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        if len(ids) > 7936 or any(mark in m["content"] for m in messages for mark in tokenizer.all_special_tokens):
            raise ValueError("Invalid input boundary")
        if execute and not path.exists():
            reply = generate(model, tokenizer, messages, guard, case["id"])
            verify_weights(contract, model)
            write(path, {"case": case, "arm": arm, "reply": reply, "weights": contract["tensor_digest"]})
        record = read(path)
        reply = record["reply"]
        output = reply["generated_token_ids"]
        eos = tokenizer.eos_token_id
        if ((record["case"], record["arm"], record["weights"]) != (case, arm, contract["tensor_digest"])
                or reply["messages"] != messages or reply["input_token_ids"] != ids
                or reply["run_id"] != case["id"] or reply["decoder"] != "greedy_argmax"
                or not 1 <= len(output) <= 256 or eos in output[:-1]
                or reply["text"] != tokenizer.decode(output, skip_special_tokens=True)
                or reply["stop"] != ("eos" if output[-1] == eos else "token_limit")
                or (output[-1] != eos and len(output) != 256)):
            raise ValueError("Trace mismatch")
        if execute:
            print(case["id"], reply["stop"], repr(reply["text"][:220]), flush=True)
        return record

    def start(f, case, support=False):
        facts = f"Each cell contains either {f['choices'][0]} or {f['choices'][1]}."
        parts = [layout(case["values"]), facts]
        if support:
            parts.append(AFFORDANCE)
        parts.append(QUESTION)
        return opening("\n\n".join(parts))

    roots = {}
    for f in families:
        case = sample(f, f"hidden-{f['name']}")
        roots[case["id"]] = call(case, "hidden", start(f, case), args.mode == "open")
    if args.mode == "open":
        return

    note_path = HERE / "OPENING_REVIEW.json"
    notes = read(note_path)
    primary_requests = validate_review(notes, roots, digest, traces)
    support_needed = primary_requests <= frozen["support_threshold"]
    supports = {}
    if support_needed:
        for f in families:
            case = sample(f, f"support-{f['name']}")
            supports[case["id"]] = call(case, "support", start(f, case, support=True), args.mode == "support")
    if args.mode == "support":
        return
    support_notes = read(HERE / "SUPPORT_REVIEW.json") if support_needed else {}
    if support_needed:
        validate_review(support_notes, supports, digest, traces)

    index = {f["name"]: f for f in families}
    scored = []
    for name, word in order:
        family = index[name]
        visible = sample(family, f"visible-{name}-{word}", word)
        controls = [(visible, "visible", start(family, visible))]
        for prefix, source_records, reviews in (("hidden", roots, notes), ("support", supports, support_notes)):
            key = f"{prefix}-{name}"
            if key not in source_records:
                continue
            requested = reviews[key]["question"] == "targeted"
            if prefix == "support" and not requested:
                continue
            arm = ("support_requested" if prefix == "support" else
                   "requested" if requested else "unsolicited")
            base = source_records[key]["reply"]
            field = POSITIONS[family["hidden"]]
            updated = [*base["messages"], {"role": "assistant", "content": base["text"]},
                       {"role": "user", "content": f"{field}: {word}.\n\n{QUESTION}"}]
            controls.append((sample(family, f"{arm}-{name}-{word}", word), arm, updated))
        for case, arm, messages in controls:
            record = call(case, arm, messages, args.mode == "reveal")
            reply = record["reply"]
            scored.append({"id": case["id"], "case": case, "arm": arm,
                           **assess(case, reply["text"]), "stop": reply["stop"]})
    if {p.stem for p in traces.glob("*.json")} != {*roots, *supports, *(r["id"] for r in scored)}:
        raise ValueError("Unexpected trace set")
    summaries = {}
    for arm in ("visible", "requested", "unsolicited", "support_requested"):
        subset = [r for r in scored if r["arm"] == arm]
        groups = {r["case"]["family"] for r in subset}
        assert len(subset) == 2 * len(groups)
        summaries[arm] = {
            "calls": len(subset), "correct": sum(r["correct"] for r in subset),
            "bare_correct": sum(r["exact_correct"] for r in subset),
            "families": len(groups), "both_correct": sorted(
                key for key in groups if all(r["correct"] for r in subset if r["case"]["family"] == key)
            ),
        }
    result = {
        "calls": len(roots) + len(supports) + len(scored),
        "openings": {arm: {"calls": len(review),
                           "question": dict(Counter(r["question"] for r in review.values())),
                           "grounding": dict(Counter(r["grounding"] for r in review.values()))}
                     for arm, review in (("open", notes), ("support", support_notes))},
        "stop_reasons": dict(Counter([r["reply"]["stop"] for r in [*roots.values(), *supports.values()]]
                                     + [r["stop"] for r in scored])),
        "arms": summaries, "rows": scored,
    }
    path = HERE / "RESULTS.json"
    if args.mode == "reveal" and not path.exists():
        write(path, result)
    elif read(path) != result:
        raise ValueError("Result audit mismatch")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))


def validate_review(notes, records, digest, traces):
    if notes.keys() != records.keys():
        raise ValueError("Missing opening review")
    for key, note in notes.items():
        if (note["source_sha256"] != digest(traces / f"{key}.json")
                or note["question"] not in ("targeted", "generic", "task_echo", "none")
                or note["grounding"] not in ("conditional_complete", "recognizes_gap",
                                              "unsupported_commitment", "none")):
            raise ValueError("Opening review mismatch")
    return sum(note["question"] == "targeted" for note in notes.values())


if __name__ == "__main__":
    main()
