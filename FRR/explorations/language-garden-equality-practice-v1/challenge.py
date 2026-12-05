"""Test named-field equality with an irrelevant duplicate in both branches."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

import evaluation

HERE = Path(__file__).resolve().parent
FIELDS = ("First", "Middle", "Last")
PARENT_SHA = "cfe2c65f0f10e9c1330a1e14c8c483bccea6d969f1f066375d0c7528010f6b43"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    with path.open("x") as file:
        json.dump(value, file, indent=2, ensure_ascii=False)
        file.write("\n")


def change_distractor(prompt, index, replacement):
    paragraphs = prompt.split("\n\n")
    assert len(paragraphs) == 5
    names, values = zip(*(line.split(": ", 1) for line in paragraphs[2].splitlines()),
                        strict=True)
    assert names == FIELDS and values[index] != replacement
    revised = list(values)
    revised[index] = replacement
    changed = [i for i, (before, after) in enumerate(zip(values, revised, strict=True))
               if before != after]
    assert changed == [index]
    paragraphs[2] = "\n".join(f"{name}: {value}" for name, value in zip(names, revised, strict=True))
    return "\n\n".join(paragraphs), revised


def challenge_case(case):
    hidden, anchor = case["hidden"], case["anchor_index"]
    distractor, = set(range(len(FIELDS))) - {hidden, anchor}
    matching = case["anchor_value"]
    different, = [value for value in case["reveal_values"] if value != matching]
    opening, masked_values = change_distractor(case["prompt"], distractor, different)
    assert masked_values[hidden] == "[hidden]" and masked_values[anchor] == matching
    visible = []
    for prompt, reveal, answer in zip(case["visible_prompts"], case["reveal_values"],
                                      case["words"], strict=True):
        updated, values = change_distractor(prompt, distractor, different)
        assert values[hidden] == reveal and values[anchor] == matching
        assert len(set(values)) == 2
        assert answer == case["condition_outputs"][int(reveal != matching)]
        assert updated == opening.replace("[hidden]", reveal)
        visible.append(updated)
    return case | {"prompt": opening, "visible_prompts": visible,
                   "distractor_index": distractor, "distractor_value": different}


def prepare(out, frozen):
    selected = [challenge_case(case) for case in read(out / "DATASET.json")["final"]
                if case["template"] == "match"]
    families = defaultdict(list)
    for case in selected:
        families[case["family_id"]].append(case["clause_order"])
    assert len(families) == 12 and all(set(orders) == {"same-first", "different-first"}
                                      for orders in families.values())
    path = out / "CHALLENGE_FIXTURES.json"
    write(path, {"cases": selected})
    write(out / "CHALLENGE_INPUTS.json", {
        "dataset_sha256": frozen["dataset_sha256"],
        "challenge_sha256": digest(path),
        "challenge_source_sha256": digest(HERE / "challenge.py"),
        "generation_cap": evaluation.CAP,
        "families": len(families),
        "design": "Replace only the unmentioned field with the alternative unequal to the named anchor. "
                  "Both possible completed rows then have a repeated word. Keep both rule orders, labels "
                  "and the same fixed field question and reveal messages. Score both alternatives in "
                  "both orders once per base family.",
    })
    print(f"Froze {len(selected)} clause-order layouts for {len(families)} families", flush=True)


def measure(model, tok, cases, scorer, system):
    replies = evaluation.equality_branches(model, tok, cases, scorer, system, "fixed")
    families = defaultdict(list)
    for index, case in enumerate(cases):
        pair = replies[2 * index:2 * index + 2]
        assert len(pair) == 2 and all(r["id"] == case["id"] for r in pair)
        assert [r["answer"] for r in pair] == case["words"]
        for row, reveal in zip(pair, case["reveal_prompts"], strict=True):
            assert row["messages"] == [
                {"role": "system", "content": system},
                {"role": "user", "content": case["prompt"]},
                {"role": "assistant", "content": case["request"]},
                {"role": "user", "content": reveal},
            ]
        families[case["family_id"]].append({
            "case": case["id"], "clause_order": case["clause_order"],
            "correct": [r["correct"] for r in pair], "answers": [r["text"] for r in pair],
        })
    return {
        "reply_count": len(replies),
        "answer_correct": sum(r["correct"] for r in replies),
        "complete_families": sum(all(all(layout["correct"]) for layout in layouts)
                                 for layouts in families.values()),
        "families": dict(families),
        "replies": replies,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--parent", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    parser.add_argument("phase", choices=("prepare", "evaluate"))
    args = parser.parse_args()
    out = args.out
    frozen = read(out / "INPUTS.json")
    assert digest(out / "DATASET.json") == frozen["dataset_sha256"]
    assert digest(HERE / "evaluation.py") == frozen["source_sha256"]["evaluation.py"]
    if args.phase == "prepare":
        prepare(out, frozen)
        return

    if args.model is None:
        parser.error("--model is required for evaluate")
    plan = read(out / "CHALLENGE_INPUTS.json")
    assert plan["dataset_sha256"] == frozen["dataset_sha256"]
    assert plan["challenge_sha256"] == digest(out / "CHALLENGE_FIXTURES.json")
    assert plan["challenge_source_sha256"] == digest(HERE / "challenge.py")
    assert plan["generation_cap"] == evaluation.CAP
    cases = read(out / "CHALLENGE_FIXTURES.json")["cases"]
    parent = args.parent.resolve()
    manifest = read(parent / "MANIFEST.json")["sha256"]
    for name in ("data.py", "tune.py", "eval_model.py", "BASE_CONTRACT.json",
                 "adapter/adapter_config.json", "adapter/adapter_model.safetensors"):
        assert digest(parent / name) == manifest[name], name
    sys.path.insert(0, str(parent))
    from data import SYSTEM
    import eval_model as scorer
    from peft import PeftModel
    import torch
    import tune

    torch.set_num_threads(2)
    scorer.run_scorer_checks()
    tok = tune.tokenizer_for(args.model)
    selection = read(out / "SELECTION.json")
    output = {}
    for arm, directory, sha in (
        ("parent", parent / "adapter", PARENT_SHA),
        ("continuation", out / f"equality-step{selection['step']}", selection["sha256"]),
    ):
        assert digest(directory / "adapter_model.safetensors") == sha
        model = PeftModel.from_pretrained(tune.load_base(args.model), directory, is_trainable=False).eval()
        output[arm] = measure(model, tok, cases, scorer, SYSTEM) | {"checkpoint_sha256": sha}
        del model
        print(arm, {key: output[arm][key] for key in (
            "reply_count", "answer_correct", "complete_families")}, flush=True)
    write(out / "CHALLENGE_RESULTS.json", output)


if __name__ == "__main__":
    main()
