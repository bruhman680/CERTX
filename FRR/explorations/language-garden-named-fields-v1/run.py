"""Freeze, train, select, and test a named-field comparison checkpoint."""
import argparse
from collections import Counter
from pathlib import Path
import sys

import curriculum
import evaluate
import train

HERE = Path(__file__).resolve().parent
PARENT_COMMIT = "e7fa93cb27be9666bd74e583a1ccccec2f118635"
PARENT_SHA = "cfe2c65f0f10e9c1330a1e14c8c483bccea6d969f1f066375d0c7528010f6b43"
FILES = ("curriculum.py", "evaluate.py", "train.py", "run.py", "PROTOCOL.md", "RETENTION_DEV.json")


def task_records(data, split):
    cases = [r for r in data[split] if r["template"] == "route"]
    ids = {r["pair_id"] for r in cases}
    key = "dev_decoy" if split == "dev" else "decoy"
    return cases, [r for r in data[key] if r["pair_id"] in ids]


def family_set(cases):
    return list(dict.fromkeys(r["family_id"] for r in cases))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "train", "select", "final"))
    parser.add_argument("--parent", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out, parent = args.out, args.parent.resolve()
    sys.path.insert(0, str(parent))
    import torch
    import tune
    import eval_model as scorer
    from data import SYSTEM
    from peft import PeftModel

    torch.set_num_threads(2)
    manifest = tune.read(parent / "MANIFEST.json")["sha256"]
    for name in ("data.py", "tune.py", "eval_model.py", "BASE_CONTRACT.json", "DATASET.json",
                 "FINAL_CONTINUATION.json", "PRIOR_CONTINUATION.json",
                 "adapter/adapter_model.safetensors", "adapter/adapter_config.json"):
        assert tune.sha(parent / name) == manifest[name], name
    assert manifest["adapter/adapter_model.safetensors"] == PARENT_SHA
    archived = tune.read(parent / "DATASET.json")
    older_dev = tune.read(HERE / "RETENTION_DEV.json")
    assert tuple(task_records(archived, "dev")) == (older_dev["route"]["cases"], older_dev["route"]["decoys"])

    if args.phase == "prepare":
        if out.exists() and any(out.iterdir()):
            raise FileExistsError(out)
        out.mkdir(parents=True, exist_ok=True)
        data = curriculum.make_dataset()
        for row in archived["train"]:
            if row.get("domain") == "route" and row["kind"] in ("ask", "determinate_mask", "reveal", "visible"):
                data["train"].append(row | {"rehearsal_role": "route"})
            elif row.get("rehearsal") and row.get("domain") is None and row["kind"] in {
                "ask", "determinate_mask", "reveal", "visible", "paraphrased_ask",
                "paraphrased_reveal", "paraphrased_solvable", "paraphrased_visible",
            }:
                data["train"].append(row | {"rehearsal_role": "repeat"})
        roles = dict(Counter(r.get("rehearsal_role", "named") for r in data["train"]))
        assert len(list(train.batches(data["train"]))) == train.STEPS[-1]
        seen = {t["content"] for row in data["train"] for t in row["messages"] if t["role"] == "user"}
        all_dev = data["dev"] + data["dev_decoy"] + [row for task in older_dev.values()
                  for row in task["cases"] + task["decoys"]]
        all_reserve = data["final"] + data["decoy"]
        for row in all_dev + all_reserve:
            assert row["prompt"] not in seen, row["id"]
            assert not set(row.get("visible_prompts", [])) & seen, row["id"]
        tok = tune.tokenizer_for(args.model)
        tokenized = tune.examples(tok, data["train"])
        tune.write(out / "DATASET.json", data)
        tune.write(out / "INPUTS.json", {
            "parent_commit": PARENT_COMMIT, "parent_adapter_sha256": PARENT_SHA,
            "dataset_sha256": tune.sha(out / "DATASET.json"),
            "sources": {name: tune.sha(HERE / name) for name in FILES},
            "training_pool": roles, "training_max_tokens": max(len(ids) for ids, _ in tokenized),
            "steps": train.STEPS, "seed": train.SEED, "lr": train.LR,
            "natural_reserve": family_set(data["final"])[:6], "generation_cap": evaluate.CAP,
        })
        print("Frozen training and reserves", roles, flush=True)
        return
    frozen = tune.read(out / "INPUTS.json")
    assert tune.sha(out / "DATASET.json") == frozen["dataset_sha256"]
    assert all(tune.sha(HERE / name) == sha for name, sha in frozen["sources"].items())
    data = tune.read(out / "DATASET.json")
    if args.phase == "train":
        train.fit(out, args.model, parent, data["train"], tune)
        return

    tok = tune.tokenizer_for(args.model)
    scorer.run_scorer_checks()

    def load_checkpoint(step):
        path = out / f"named-step{step}" if step else parent / "adapter"
        expected = tune.read(path / "TRAINING.json")["adapter_sha256"] if step else PARENT_SHA
        assert tune.sha(path / "adapter_model.safetensors") == expected
        model = PeftModel.from_pretrained(tune.load_base(args.model), path, is_trainable=False).eval()
        return model, expected

    def old_tasks(model, tasks):
        records = {task: scorer.evaluate(model, tok, info["cases"], decoy=info["decoys"],
                                          max_new_tokens=info["cap"])
                   for task, info in tasks.items()}
        scores = {task: evaluate.retention_summary(raw, use_decoy=task == "route")
                  for task, raw in records.items()}
        return scores, records

    if args.phase == "select":
        reports = {}
        for step in (0, *train.STEPS):
            path = out / f"DEV_{step}.json"
            if path.exists():
                saved = tune.read(path)
                report = saved["report"]
            else:
                model, sha = load_checkpoint(step)
                contrast = evaluate.fixed(model, tok, data["dev"], scorer, SYSTEM)
                older_scores, older_raw = old_tasks(model, older_dev)
                report = {"named": contrast["scores"], "retention": older_scores,
                          "adapter_sha256": sha}
                tune.write(path, {"report": report, "named_raw": contrast["records"], "older_raw": older_raw})
                del model
            reports[step] = report
            print(f"Development {step}: {report}", flush=True)
        deficits = {step: evaluate.deficits(reports[step], reports[0]) for step in train.STEPS}
        eligible = [step for step in train.STEPS if not deficits[step]]
        improved = [step for step in eligible if evaluate.rank(reports[step], 0) > evaluate.rank(reports[0], 0)]
        selected = max(improved or list(train.STEPS), key=lambda step: evaluate.rank(reports[step], step))
        tune.write(out / "SELECTION.json", {"step": selected, "sha256": reports[selected]["adapter_sha256"],
                   "status": "qualified_on_development" if improved else "diagnostic_only",
                   "eligible_steps": eligible, "improved_eligible_steps": improved,
                   "deficits": deficits, "development": reports})
        print(f"Selected {selected} on development with status {'qualified' if improved else 'diagnostic'}",
              flush=True)
        return

    selection = tune.read(out / "SELECTION.json")
    case_order = set(frozen["natural_reserve"])
    cases = [c for c in data["final"] if c["family_id"] in case_order]
    decoys = [c for c in data["decoy"] if c["family_id"] in case_order]
    route_cases, route_decoys = task_records(archived, "final")
    prior_route = tune.read(parent / "FINAL_CONTINUATION.json")
    route_ids = {r["id"] for r in route_decoys}
    prior_route = {"rows": [r for r in prior_route["rows"] if r["template"] == "route"],
                   "decoy": [r for r in prior_route["decoy"] if r["id"] in route_ids]}
    old_before = {
        "route": evaluate.retention_summary(prior_route, use_decoy=True),
        "repeat": evaluate.retention_summary(tune.read(parent / "PRIOR_CONTINUATION.json"), use_decoy=False),
    }
    older_final = {
        "route": {"cases": route_cases, "decoys": route_decoys, "cap": 24},
        "repeat": {"cases": archived["prior"], "decoys": archived["prior_decoy"], "cap": 40},
    }
    comparison = {}
    for name, step in (("PARENT", 0), ("CONTINUATION", selection["step"])):
        path = out / f"FINAL_{name}.json"
        if path.exists():
            result = tune.read(path)
        else:
            model, sha = load_checkpoint(step)
            assert sha == (selection["sha256"] if step else PARENT_SHA)
            contrast = evaluate.fixed(model, tok, data["final"], scorer, SYSTEM)
            action = evaluate.natural(model, tok, cases, decoys, scorer)
            older, raw = old_tasks(model, older_final) if step else (old_before, {})
            result = {"adapter_sha256": sha, "named": contrast, "natural": action,
                      "retention": older, "retention_raw": raw}
            tune.write(path, result)
            del model
        comparison[name] = {key: result[key]["scores"] for key in ("named", "natural")}
        comparison[name]["retention"] = result["retention"]
        print(name, comparison[name], flush=True)
    tune.write(out / "COMPARISON.json", comparison)


if __name__ == "__main__":
    main()
