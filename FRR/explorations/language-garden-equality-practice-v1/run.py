"""Train, select and test the paired equality continuation."""
import argparse
import collections
from pathlib import Path
import sys

import curriculum
import evaluation
import training

HERE = Path(__file__).resolve().parent
PARENT_SHA = "cfe2c65f0f10e9c1330a1e14c8c483bccea6d969f1f066375d0c7528010f6b43"
PARENT_COMMIT = "467bb3c63c5c1df7813c4aed711c51176ce4704f"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("phase", choices=("prepare", "train", "select", "final"))
    args = parser.parse_args()
    parent = args.parent.resolve()
    sys.path.insert(0, str(parent))
    import tune
    import torch
    import eval_model as scorer
    from data import SYSTEM
    from peft import PeftModel

    torch.set_num_threads(2)
    out = args.out
    manifest = tune.read(parent / "MANIFEST.json")["sha256"]
    for name in ("data.py", "tune.py", "eval_model.py", "BASE_CONTRACT.json", "DATASET.json",
                 "REHEARSAL.json", "adapter/adapter_model.safetensors", "adapter/adapter_config.json",
                 "FINAL_CONTINUATION.json", "PRIOR_CONTINUATION.json"):
        assert tune.sha(parent / name) == manifest[name], name
    assert tune.sha(parent / "adapter/adapter_model.safetensors") == PARENT_SHA
    source = ("curriculum.py", "training.py", "evaluation.py", "run.py", "PROTOCOL.md")
    if args.phase == "prepare":
        if out.exists() and any(out.iterdir()):
            raise FileExistsError(out)
        out.mkdir(parents=True, exist_ok=True)
        dataset = curriculum.make_dataset()
        prior = tune.read(parent / "DATASET.json")
        old = tune.read(parent / "REHEARSAL.json")
        dataset["train"] += [row | {"rehearsal_role": "route"} for row in prior["train"]
                             if row.get("domain") == "route" and not row.get("rehearsal")]
        dataset["train"] += [row | {"rehearsal_role": "older"} for row in old["train"]]
        schedule = list(training.make_batches(dataset["train"]))
        assert len(schedule) == training.STEPS[-1]
        tok = tune.tokenizer_for(args.model)
        corpus = tune.examples(tok, dataset["train"])
        tune.write(out / "DATASET.json", dataset)
        tune.write(out / "INPUTS.json", {
            "parent_commit": PARENT_COMMIT, "parent_adapter_sha256": PARENT_SHA,
            "dataset_sha256": tune.sha(out / "DATASET.json"),
            "source_sha256": {file: tune.sha(HERE / file) for file in source},
            "counts": {k: len(v) for k, v in dataset.items() if isinstance(v, list)},
            "training_roles": dict(collections.Counter(r.get("rehearsal_role", "new_equality")
                                                       for r in dataset["train"])),
            "training_max_tokens": max(len(ids) for ids, _ in corpus),
            "steps": training.STEPS, "seed": training.SEED, "learning_rate": training.LR,
            "generation_cap": evaluation.CAP,
        })
        print("Frozen", out, flush=True)
        return
    frozen = tune.read(out / "INPUTS.json")
    assert tune.sha(out / "DATASET.json") == frozen["dataset_sha256"]
    assert all(tune.sha(HERE / name) == digest for name, digest in frozen["source_sha256"].items())
    dataset = tune.read(out / "DATASET.json")
    if args.phase == "train":
        training.train(out, args.model, parent, dataset, tune)
        return
    scorer.run_scorer_checks()
    tok = tune.tokenizer_for(args.model)

    def measure(adapter, split):
        model = PeftModel.from_pretrained(tune.load_base(args.model), adapter, is_trainable=False).eval()
        decoy_key = "dev_decoy" if split == "dev" else "decoy"
        return evaluation.eval_set(model, tok, dataset[split], dataset[decoy_key], scorer, SYSTEM,
                                   development=split == "dev")

    if args.phase == "select":
        scores = {}
        for step in (0, *training.STEPS):
            adapter = parent / "adapter" if step == 0 else out / f"equality-step{step}"
            path = out / f"DEV_{step}.json"
            if path.exists():
                report = tune.read(path)
                assert report["checkpoint_sha256"] == tune.sha(adapter / "adapter_model.safetensors")
            else:
                report = measure(adapter, "dev")
                report["checkpoint_sha256"] = tune.sha(adapter / "adapter_model.safetensors")
                tune.write(path, report)
            scores[step] = report
            print("Development", step, report["metrics"], flush=True)
        selected = max(training.STEPS, key=lambda step: evaluation.ranking(scores[step], step))
        tune.write(out / "SELECTION.json", {
            "step": selected, "sha256": scores[selected]["checkpoint_sha256"],
            "development": {step: result["metrics"] for step, result in scores.items()},
        })
        print("Selected", selected, flush=True)
        return

    selection = tune.read(out / "SELECTION.json")
    adapter = out / f"equality-step{selection['step']}"
    assert tune.sha(adapter / "adapter_model.safetensors") == selection["sha256"]
    final = {}
    for name, weights in (("PARENT", parent / "adapter"), ("CONTINUATION", adapter)):
        path = out / f"FINAL_{name}.json"
        if path.exists():
            result = tune.read(path)
            assert result["checkpoint_sha256"] == tune.sha(weights / "adapter_model.safetensors")
        else:
            result = measure(weights, "final")
            result["checkpoint_sha256"] = tune.sha(weights / "adapter_model.safetensors")
            tune.write(path, result)
        final[name] = result["metrics"]
        print("Reserve", name, result["metrics"], flush=True)

    prior_data = tune.read(parent / "DATASET.json")
    prior_raw = tune.read(parent / "FINAL_CONTINUATION.json")
    route_cases = [r for r in prior_data["final"] if r["template"] == "route"]
    route_keys = {r["pair_id"] for r in route_cases}
    route_decoys = [c for c in prior_data["decoy"] if c["pair_id"] in route_keys]
    route_decoy_ids = {c["id"] for c in route_decoys}
    parent_routes = {"rows": [r for r in prior_raw["rows"] if r["template"] == "route"],
                     "decoy": [r for r in prior_raw["decoy"] if r["id"] in route_decoy_ids]}
    model = PeftModel.from_pretrained(tune.load_base(args.model), adapter, is_trainable=False).eval()
    route_after = scorer.evaluate(model, tok, route_cases, decoy=route_decoys,
                                  max_new_tokens=evaluation.CAP)
    repeat_after = scorer.evaluate(model, tok, prior_data["prior"], decoy=prior_data["prior_decoy"],
                                   max_new_tokens=40)
    tune.write(out / "RETENTION_ROUTING.json", route_after)
    tune.write(out / "RETENTION_REPETITION.json", repeat_after)

    def route_scores(raw):
        return {"targeted": sum(r["opening"]["targeted"] for r in raw["rows"]),
                "direct": sum(r["correct"] and not r["asked"] for r in raw["decoy"]),
                "visible_correct": sum(b["correct"] for r in raw["rows"] for b in r["visible"]),
                "reveal_correct": sum(b["correct"] for r in raw["rows"] for b in r["reveal"]),
                "complete": sum(r["end_to_end_pair_correct"] and c["correct"] and not c["asked"]
                                for r, c in zip(raw["rows"], raw["decoy"], strict=True)),
                "families": len(raw["rows"])}

    before, after = (tune.read(out / f"FINAL_{name}.json")["families"]
                     for name in ("PARENT", "CONTINUATION"))
    changes = {}
    for mode in ("fixed", "visible", "natural"):
        def complete(group):
            return all(all(row[mode]) if mode != "natural" else row[mode] for row in group)
        changes[mode] = {
            "gains": [name for name in before if not complete(before[name]) and complete(after[name])],
            "losses": [name for name in before if complete(before[name]) and not complete(after[name])],
        }
    tune.write(out / "COMPARISON.json", {
        "reserve": final, "paired_gains_and_losses": changes,
        "archived_route": {"parent": route_scores(parent_routes), "selected": route_scores(route_after)},
        "archived_repetition": {
            "parent": tune.read(parent / "PRIOR_CONTINUATION.json")["summary"],
            "selected": repeat_after["summary"],
        },
    })


if __name__ == "__main__":
    main()
