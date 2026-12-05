"""Fixed-question observer probe with just the named row fields exposed.

Use the first six complete families in frozen order for either split. Remove
one line from the masked row. The omission also changes prompt length and
position cues, so it tests the full edit.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

import evaluate

HERE = Path(__file__).resolve().parent
FIELDS = ("First", "Middle", "Last")
FAMILY_LIMIT = 6
NAMED_RULE = re.compile(r"\bIf (First|Middle|Last) and (First|Middle|Last) have\b")


def read(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def omit_unnamed(case):
    raw = case["prompt"]
    chunks = raw.split("\n\n")
    assert len(chunks) == 5
    row_lines = chunks[2].splitlines()
    field_values = [line.split(": ", 1) for line in row_lines]
    assert tuple(field for field, _ in field_values) == FIELDS
    named_pairs = NAMED_RULE.findall(chunks[1])
    assert len(named_pairs) == 2
    named = {FIELDS[case["hidden"]], FIELDS[case["anchor_index"]]}
    assert all(set(pair) == named for pair in named_pairs)
    assert field_values[case["hidden"]][1] == "[hidden]"
    unused, = set(FIELDS) - named
    index = FIELDS.index(unused)
    revised_lines = row_lines[:index] + row_lines[index + 1:]
    assert {line.split(": ", 1)[0] for line in revised_lines} == named
    revised = "\n\n".join(chunks[:2] + ["\n".join(revised_lines)] + chunks[3:])
    restored_lines = revised.splitlines()
    line_number = chunks[0].count("\n") + chunks[1].count("\n") + 4 + index
    restored_lines.insert(line_number, row_lines[index])
    assert "\n".join(restored_lines) == raw
    return case | {"prompt": revised}, unused


def sample(cases):
    ids = list(dict.fromkeys(case["family_id"] for case in cases))[:FAMILY_LIMIT]
    assert len(ids) == FAMILY_LIMIT
    selected = [case for case in cases if case["family_id"] in ids]
    assert len(selected) == 4 * FAMILY_LIMIT
    scoped, omitted = zip(*(omit_unnamed(case) for case in selected), strict=True)
    return ids, selected, list(scoped), dict(zip((case["id"] for case in selected), omitted, strict=True))


def score(records):
    families, pairs = defaultdict(list), defaultdict(list)
    for entry in records:
        families[entry["family"]].append(entry["correct"])
        pairs[(entry["family"], entry["clause_order"], entry["branch"])].append(entry["correct"])
    assert all(len(a) == 8 for a in families.values())
    assert all(len(a) == 2 for a in pairs.values())
    return {"families": len(families), "complete": sum(all(a) for a in families.values()),
            "answers": sum(entry["correct"] for entry in records), "answer_total": len(records),
            "named_switch_complete": sum(all(a) for a in pairs.values()), "named_switch_total": len(pairs)}


def saved_whole(out, split, step, cases, adapter_sha):
    path = out / (f"DEV_{step}.json" if split == "dev" else
                  f"FINAL_{'CONTINUATION' if step else 'PARENT'}.json")
    if not path.exists():
        return None
    raw = read(path)
    if split == "dev":
        assert raw["report"]["adapter_sha256"] == adapter_sha
        entries = raw["named_raw"]
    else:
        assert raw["adapter_sha256"] == adapter_sha
        entries = raw["named"]["records"]
    by_id = {(case["id"], branch): case for case in cases for branch in range(2)}
    records = [entry for entry in entries if (entry["case"], entry["branch"]) in by_id]
    assert {(entry["case"], entry["branch"]) for entry in records} == set(by_id)
    assert len(records) == len(by_id)
    for entry in records:
        case = by_id[(entry["case"], entry["branch"])]
        assert entry["messages"][1]["content"] == case["prompt"]
        assert entry["messages"][2]["content"] == case["request"]
        assert entry["messages"][3]["content"] == case["reveal_prompts"][entry["branch"]]
        assert entry["answer"] == case["words"][entry["branch"]]
    return {"record_source": path.name, "source_sha256": digest(path), "scores": score(records)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "measure"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--split", choices=("dev", "final"), default="final")
    parser.add_argument("--checkpoint", choices=("parent", "selected", "both"), default="both")
    parser.add_argument("--parent", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    parser.add_argument("--model", type=Path)
    args = parser.parse_args()
    frozen = read(args.out / "INPUTS.json")
    data_path = args.out / "DATASET.json"
    assert digest(data_path) == frozen["dataset_sha256"]
    assert digest(HERE / "evaluate.py") == frozen["sources"]["evaluate.py"]
    ids, full, scoped, omitted = sample(read(data_path)[args.split])
    result = {
        "source_sha256": digest(Path(__file__)), "dataset_sha256": frozen["dataset_sha256"],
        "evaluate_sha256": frozen["sources"]["evaluate.py"], "split": args.split,
        "families": ids, "omitted_field_by_case": omitted, "generation_cap": evaluate.CAP,
    }
    if args.phase == "freeze":
        print(json.dumps(result, indent=2))
        return
    if args.model is None:
        parser.error("--model is required for measure")
    parent = args.parent.resolve()
    manifest = read(parent / "MANIFEST.json")["sha256"]
    for file in ("data.py", "tune.py", "eval_model.py", "BASE_CONTRACT.json",
                 "adapter/adapter_model.safetensors", "adapter/adapter_config.json"):
        assert digest(parent / file) == manifest[file], file
    sys.path.insert(0, str(parent))
    import tune
    import torch
    import eval_model as scorer
    from data import SYSTEM
    from peft import PeftModel

    torch.set_num_threads(2)
    scorer.run_scorer_checks()
    tok = tune.tokenizer_for(args.model)
    candidates = {}
    if args.checkpoint in ("both", "parent"):
        candidates["parent"] = (0, frozen["parent_adapter_sha256"], parent / "adapter")
    if args.checkpoint in ("both", "selected"):
        selection = read(args.out / "SELECTION.json")
        step = selection["step"]
        candidates["selected"] = (step, selection["sha256"], args.out / f"named-step{step}")
    result["checkpoints"] = {}
    for label, (step, expected, path) in candidates.items():
        assert digest(path / "adapter_model.safetensors") == expected
        if step:
            assert read(path / "TRAINING.json")["adapter_sha256"] == expected
        prior = saved_whole(args.out, args.split, step, full, expected)
        model = PeftModel.from_pretrained(tune.load_base(args.model), path, is_trainable=False).eval()
        switched = evaluate.fixed(model, tok, scoped, scorer, SYSTEM)
        assert switched["scores"] == score(switched["records"])
        result["checkpoints"][label] = {"step": step, "adapter_sha256": expected,
                                        "whole": prior, "scoped": switched}
        del model
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
