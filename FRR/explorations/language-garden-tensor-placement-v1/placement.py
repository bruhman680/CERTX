"""Freeze a matched-token placement panel, run it, or audit its saved replies."""
import argparse
from collections import Counter
import importlib.metadata
import json
from pathlib import Path
import platform
import random
import sys

HERE = Path(__file__).resolve().parent
ARMS = ("far", "middle", "near")
FILLERS = (
    "Archive note: The room has a tall window and a low ceiling. A narrow path leads from the entrance to a broad open area. The area is dry and well lit.",
    "Archive note: A small sign hangs above the door. The building opens in the morning and closes in the evening. Questions about opening hours go to the front desk.",
)
SOURCE = "https://github.com/openai/math/blob/3344da59991ed94f9ba711217b29c1d760badfa6/preprints/Euclidean-geometry-in-the-asymptotic-spectrum-of-tensors-November-24-2026/paper.pdf"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("freeze", "run", "audit"))
    cli.add_argument("--reference", type=Path, default=HERE.parent / "language-garden-practice-feedback-v1")
    cli.add_argument("--scorer", type=Path, default=HERE.parent / "language-garden-feedback-length-match-v1")
    cli.add_argument("--model-dir", type=Path)
    args = cli.parse_args()
    reference, score_root = args.reference.resolve(), args.scorer.resolve()
    sys.path[:0] = [str(reference), str(score_root)]
    from study import (MODEL, Guard, digest, generate, opening, prompt, read, row, rows,
                       verify_weights, write)
    from scorer import assess, check
    from transformers import AutoTokenizer

    contract = read(reference / "CONTRACT.json")
    model_dir = args.model_dir or MODEL
    dep_paths = [(reference, n) for n in ("CONTRACT.json", "study.py", "generation.py", "runtime_reference.py")]
    dep_paths.append((score_root, "scorer.py"))
    for parent, name in dep_paths:
        if digest(parent / name) != read(parent / "MANIFEST.json")["sha256"][name]:
            raise ValueError(f"Archived dependency changed: {name}")
    for name, expected in contract["asset_sha256"].items():
        if digest(model_dir / name) != expected:
            raise ValueError(f"Unexpected model asset: {name}")
    versions = {name: importlib.metadata.version(name) for name in contract["packages"]}
    if versions != contract["packages"] or platform.python_version() != contract["python"]:
        raise ValueError("Runtime version mismatch")
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True, trust_remote_code=False)

    def render(sample, example, arm):
        practice = "Practice example\n" + prompt(example) + f"\nAnswer: {example['gold']}."
        test = "Test row\n" + prompt(sample)
        blocks = list(FILLERS)
        blocks.insert(ARMS.index(arm), practice)
        messages = opening("\n\n".join([*blocks, test]))
        displayed = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        encoded = tokenizer(displayed, add_special_tokens=False, return_offsets_mapping=True)
        ids = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        if encoded["input_ids"] != ids:
            raise ValueError("Token offsets do not align with model input")
        practice_tail = displayed.index(practice) + len(practice)
        target_start = displayed.index(test)
        offsets = encoded["offset_mapping"]
        practice_token = max(i for i, (a, b) in enumerate(offsets) if a < practice_tail <= b)
        target_token = next(i for i, (a, b) in enumerate(offsets) if a <= target_start < b)
        return {
            "id": f"{sample['id']}-{arm}", "arm": arm, "case": sample, "messages": messages,
            "prompt_tokens": len(ids), "target_start_token": target_token,
            "example_end_token": practice_token, "token_gap": target_token - practice_token - 1,
        }

    blocks = (
        (row("practice-fabric", "wool", "silk", "AAB"),
         rows([("food", "bread", "soup"), ("plants", "rose", "fern")])),
        (row("practice-drink", "milk", "cider", "ABB"),
         rows([("birds", "swan", "crow"), ("tools", "rake", "hoe")])),
    )
    fixtures = []
    for example, targets in blocks:
        for sample in targets:
            assert set(example["values"]).isdisjoint(sample["values"])
            trials = [render(sample, example, arm) for arm in ARMS]
            assert len({t["prompt_tokens"] for t in trials}) == 1
            assert len({t["target_start_token"] for t in trials}) == 1
            assert trials[0]["token_gap"] > trials[1]["token_gap"] > trials[2]["token_gap"]
            fixtures.extend(trials)
    random.Random(5109).shuffle(fixtures)
    frozen = {
        "paper": SOURCE, "dependency_sha256": {name: digest(root / name) for root, name in dep_paths},
        "local_sha256": {n: digest(HERE / n) for n in ("placement.py", "PROTOCOL.md")},
        "scorer_fixture_checks": check(), "cases": fixtures,
    }
    lock = HERE / "INPUTS.json"
    if args.mode == "freeze":
        write(lock, frozen)
        for arm in ARMS:
            subset = [t for t in fixtures if t["arm"] == arm]
            print(arm, sorted({t["prompt_tokens"] for t in subset}), sorted({t["token_gap"] for t in subset}))
        return
    if read(lock) != frozen:
        raise ValueError("Frozen plan differs")
    execute = args.mode == "run"
    directory = HERE / "traces"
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
        directory.mkdir(exist_ok=True)
        guard = Guard(5153960755, HERE / "resources.jsonl")
    records = []
    for trial in fixtures:
        name, messages = trial["id"], trial["messages"]
        dest = directory / f"{name}.json"
        if execute and not dest.exists():
            reply = generate(model, tokenizer, messages, guard, name)
            verify_weights(contract, model)
            write(dest, {"id": name, "tensor_digest": contract["tensor_digest"], "reply": reply})
        trace = read(dest)
        reply = trace["reply"]
        ids = reply["generated_token_ids"]
        eos = tokenizer.eos_token_id
        if (trace["id"] != name or trace["tensor_digest"] != contract["tensor_digest"]
                or reply["run_id"] != name or reply["input_token_ids"] !=
                tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
                or reply["messages"] != messages or reply["text"] != tokenizer.decode(ids, skip_special_tokens=True)
                or reply["decoder"] != "greedy_argmax" or not 1 <= len(ids) <= 256
                or eos in ids[:-1] or (ids[-1] != eos and len(ids) != 256)
                or reply["stop"] != ("eos" if ids[-1] == eos else "token_limit")):
            raise ValueError("Prompt or output trace does not match")
        scored = assess(trial["case"], reply["text"])
        records.append({k: trial[k] for k in ("id", "arm", "case", "prompt_tokens", "token_gap")} |
                       scored | {"stop": reply["stop"]})
        if execute:
            print(name, scored["picked"], reply["stop"], flush=True)
    if {p.stem for p in directory.glob("*.json")} != {c["id"] for c in fixtures}:
        raise ValueError("Unexpected trace set")
    summary = summarize(records)
    path = HERE / "RESULTS.json"
    if execute and not path.exists():
        write(path, summary)
    elif read(path) != summary:
        raise ValueError("Saved scores mismatch")
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))


def summarize(records):
    by_arm = {arm: {r["case"]["id"]: r for r in records if r["arm"] == arm} for arm in ARMS}
    summaries = {}
    for arm, cases in by_arm.items():
        families = sorted({k.rsplit("-", 1)[0] for k in cases})
        scores = Counter(r["case"]["id"].rsplit("-", 1)[0] for r in cases.values() if r["correct"])
        summaries[arm] = {
            "correct": sum(scores.values()), "total": len(cases),
            "bare_correct": sum(r["exact_correct"] for r in cases.values()),
            "unidentified": sum(r["picked"] is None for r in cases.values()),
            "families": {key: scores[key] for key in families},
            "switch_pairs_correct": sum(cases[f"{key}-{form}"]["correct"] and
                                        cases[f"{key}-abb"]["correct"]
                                        for key in families for form in ("aab", "aba")),
            "token_gaps": sorted({r["token_gap"] for r in cases.values()}),
        }
    contrasts = {}
    for a, b in (("far", "middle"), ("middle", "near"), ("far", "near")):
        old, new = by_arm[a], by_arm[b]
        contrasts[f"{a}_to_{b}"] = {
            "changed_answer": sorted(k for k in old if old[k]["picked"] != new[k]["picked"]),
            "gains": sorted(k for k in old if not old[k]["correct"] and new[k]["correct"]),
            "losses": sorted(k for k in old if old[k]["correct"] and not new[k]["correct"]),
        }
    return {"conditions": summaries, "contrasts": contrasts,
            "stops": dict(Counter(r["stop"] for r in records)), "rows": records}


if __name__ == "__main__":
    main()
