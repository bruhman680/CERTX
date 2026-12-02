"""Choose a seen-domain checkpoint and compare fully paired model traces."""
import argparse
import json
from pathlib import Path

from tune import read, sha, write


def metrics(traces):
    rows = traces["rows"]
    return {
        "families": len(rows),
        "asked": sum(row["opening"]["targeted"] for row in rows),
        "visible_correct": sum(result["correct"] for row in rows for result in row["visible"]),
        "visible_pairs": sum(row["visible_pair_correct"] for row in rows),
        "reveals_correct": sum(result["correct"] for row in rows for result in row["reveal"]),
        "both_reveals": sum(row["reveal_pair_correct"] for row in rows),
        "end_to_end": sum(row["end_to_end_pair_correct"] for row in rows),
        "unneeded_questions": sum(result["asked"] for row in rows for result in row["visible"]),
    }


def select(out, base):
    found = [(path, read(path)) for path in sorted(out.glob("DEV_CANDIDATE_*.json"))]
    if not found:
        raise ValueError("No seen-domain development checkpoints")
    def key(item):
        m = metrics(item[1])
        s = item[1]["summary"]
        return (m["end_to_end"], m["visible_correct"] + s["decoy_correct"],
                -m["unneeded_questions"] - s["decoy_unneeded_questions"], m["both_reveals"])
    path, selected = max(found, key=key)
    adapter = Path(selected["checkpoint"])
    digest = sha(adapter / "adapter_model.safetensors")
    if digest != read(adapter / "TRAINING.json")["adapter_sha256"]:
        raise ValueError("Candidate does not match saved training receipt")
    result = {"selected_on": path.name, "adapter": str(adapter), "adapter_sha256": digest,
              "parent_adapter_sha256": sha(base / "adapter_model.safetensors"),
              "development": {"archived": read(out / "DEV_ARCHIVED.json")["summary"]} |
              {name.name: run["summary"] for name, run in found}}
    write(out / "SELECTION.json", result)
    print(json.dumps(result, indent=2), flush=True)


def compare(out):
    finals = {k: read(out / name) for k, name in (
        ("base", "FINAL_BASE.json"), ("archived", "FINAL_ARCHIVED.json"),
        ("continuation", "FINAL_CONTINUATION.json"),
    )}
    final_cases = read(out / "DATASET.json")["final"]
    ids = [case["id"] for case in final_cases]
    assert all([row["id"] for row in data["rows"]] == ids for data in finals.values())
    trials = {}
    for label, data in finals.items():
        domains = sorted({row["template"] for row in data["rows"]})
        summary = {d: metrics({"rows": [r for r in data["rows"] if r["template"] == d]}) for d in domains}
        trials[label] = {"aggregate": metrics(data), "by_domain": summary,
                         "decoys": {k: v for k, v in data["summary"].items() if k.startswith("decoy_")}}
    prior = read(out / "PRIOR_CONTINUATION.json")
    old_prior = read(out / "PRIOR_ARCHIVED.json")
    result = {"reserve": trials, "prior_skill_retention": {"archived": old_prior["summary"],
                                                          "continuation": prior["summary"]}}
    write(out / "COMPARISON.json", result)
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("select", "compare"))
    p.add_argument("--out", type=Path, default=Path("/workspace/ocean-learning"))
    p.add_argument("--base", type=Path)
    args = p.parse_args()
    if args.mode == "select":
        select(args.out, args.base)
    else:
        compare(args.out)
