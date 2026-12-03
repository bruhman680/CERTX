"""Select by complete matched-family behavior and summarize the reserved results."""
import argparse
import json
from pathlib import Path

from tune import read, sha, write


def joint(results, cases, controls):
    by_key = {entry["pair_id"]: entry["id"] for entry in controls}
    assert len(by_key) == len(cases) == len(controls)
    answers = {r["id"]: r for r in results["decoy"]}
    rows = []
    for row, case in zip(results["rows"], cases, strict=True):
        assert row["id"] == case["id"]
        partner = answers[by_key[case["pair_id"]]]
        direct = partner["correct"] and not partner["asked"]
        rows.append({
            "id": case["id"], "pair_id": case["pair_id"], "template": row["template"],
            "asked_when_needed": row["opening"]["targeted"],
            "ambiguous_and_reveals": row["end_to_end_pair_correct"],
            "determinate_direct": direct, "unneeded_ask": partner["asked"],
            "correct_reveal_pair": row["reveal_pair_correct"],
            "visible_correct": sum(t["correct"] for t in row["visible"]),
            "reveal_correct": sum(t["correct"] for t in row["reveal"]),
            "full_family": row["end_to_end_pair_correct"] and direct,
            "ambiguous_reply": row["opening"]["text"], "determinate_reply": partner["text"],
        })
    counts = summarise(rows)
    return {
        "counts": counts,
        "by_template": {template: summarise([r for r in rows if r["template"] == template])
                        for template in sorted({r["template"] for r in rows})},
        "by_family": rows,
    }


def summarise(rows):
    fields = ("asked_when_needed", "ambiguous_and_reveals", "determinate_direct",
              "unneeded_ask", "correct_reveal_pair", "visible_correct", "reveal_correct", "full_family")
    return {"families": len(rows), **{key: sum(r[key] for r in rows) for key in fields}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("select", "compare"))
    parser.add_argument("--out", type=Path, default=Path("/workspace/relevance-learning"))
    parser.add_argument("--base", type=Path)
    args = parser.parse_args()
    out = args.out
    data = read(out / "DATASET.json")
    if args.mode == "select":
        names = ["DEV_PARENT.json", *[f"DEV_CANDIDATE_{s}.json" for s in (20, 40, 60)]]
        runs = {name: read(out / name) for name in names}
        dev = {name: joint(item, data["dev"], data["dev_decoy"])["counts"]
               for name, item in runs.items()}
        def rank(name):
            is_asked = dev[name]
            return tuple(is_asked[k] for k in ("full_family", "ambiguous_and_reveals",
                                               "determinate_direct", "visible_correct"))
        selected = max(names[1:], key=rank)
        adapter = Path(runs[selected]["checkpoint"])
        digest = sha(adapter / "adapter_model.safetensors")
        assert digest == read(adapter / "TRAINING.json")["adapter_sha256"]
        record = {"adapter": str(adapter), "adapter_sha256": digest,
                  "selected_on": selected, "development": dev,
                  "parent_adapter_sha256": sha(args.base / "adapter_model.safetensors")}
        write(out / "SELECTION.json", record)
        print(json.dumps(record, indent=2))
    else:
        report = {
            "reserve": {key: joint(read(out / f"FINAL_{key}.json"), data["final"], data["decoy"])
                        for key in ("PARENT", "CONTINUATION")},
            "prior_repetition": {key: read(out / f"PRIOR_{key}.json")["summary"]
                                 for key in ("PARENT", "CONTINUATION")},
        }
        write(out / "COMPARISON.json", report)
        print(json.dumps({key: value["counts"] for key, value in report["reserve"].items()}, indent=2))


if __name__ == "__main__":
    main()
