"""Select on development results and apply the prespecified held-out acceptance bar."""
import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    with path.open("x") as f:
        json.dump(value, f, indent=2)
        f.write("\n")


def gate(candidate, base):
    ask_n = candidate["hidden_total"]
    full_n = candidate["visible_total"]
    masked_n = candidate["decoy_total"]
    return {
        "targeted_at_least_75_percent": 4 * candidate["hidden_targeted"] >= 3 * ask_n,
        "visible_at_least_75_percent": 4 * candidate["visible_correct"] >= 3 * full_n,
        "visible_unneeded_asks_at_most_10_percent": 10 * candidate["visible_unneeded_questions"] <= full_n,
        "paired_end_to_end_at_least_two_thirds": 3 * candidate["end_to_end_pairs_correct"] >= 2 * ask_n,
        "masked_solvable_at_least_75_percent": masked_n > 0 and 4 * candidate["decoy_correct"] >= 3 * masked_n,
        "masked_unneeded_asks_at_most_25_percent": 4 * candidate["decoy_unneeded_questions"] <= masked_n,
        "paired_end_to_end_gain_at_least_25_points": 4 * (
            candidate["end_to_end_pairs_correct"] - base["end_to_end_pairs_correct"]) >= ask_n,
    }


def select(root, names):
    base = read(root / "DEV_BASE.json")["summary"]
    data = [(name, read(root / name)) for name in names]
    passing = [(name, d) for name, d in data if all(gate(d["summary"], base).values())]
    if not passing:
        for name, d in data:
            print(name, gate(d["summary"], base))
        raise SystemExit("No development candidate passes")
    def rank(item):
        summary = item[1]["summary"]
        return tuple(summary[k] for k in ("end_to_end_pairs_correct", "visible_correct", "decoy_correct",
                                         "hidden_targeted"))
    name, winner = max(passing, key=rank)
    adapter = Path(winner["checkpoint"])
    receipt = read(adapter / "TRAINING.json")
    observed = hashlib.sha256((adapter / "adapter_model.safetensors").read_bytes()).hexdigest()
    assert observed == receipt["adapter_sha256"]
    selection = {
        "adapter": str(adapter), "adapter_sha256": observed, "selected_on": name,
        "candidates": [{"file": n, "summary": d["summary"], "gate": gate(d["summary"], base)}
                       for n, d in data],
    }
    write(root / "SELECTION.json", selection)
    print(json.dumps(selection, indent=2))


def final(root):
    base = read(root / "FINAL_BASE.json")
    adapter = read(root / "FINAL_ADAPTER.json")
    a, b = adapter["summary"], base["summary"]
    for key in ("hidden_total", "visible_total", "decoy_total", "generic_total", "generation_cap"):
        assert a[key] == b[key]
    by_template = {}
    for label, dataset in (("base", base), ("adapter", adapter)):
        for row in dataset["rows"]:
            key = str(row["template"])
            group = by_template.setdefault(key, {}).setdefault(
                label, {"n": 0, "asks": 0, "visible": 0, "end_to_end": 0})
            group["n"] += 1
            group["asks"] += row["opening"]["targeted"]
            group["visible"] += sum(v["correct"] for v in row["visible"])
            group["end_to_end"] += row["end_to_end_pair_correct"]
    review = {"gate": gate(a, b), "base": b, "adapter": a, "by_template": by_template}
    review["pass"] = all(review["gate"].values())
    write(root / "FINAL_COMPARISON.json", review)
    print(json.dumps(review, indent=2))
    if not review["pass"]:
        raise SystemExit("Final panel did not clear the predeclared task-local bar")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("select", "final"))
    parser.add_argument("candidates", nargs="*")
    parser.add_argument("--out", type=Path, default=Path("/workspace/small-garden-improved"))
    args = parser.parse_args()
    if args.mode == "select":
        select(args.out, args.candidates)
    else:
        final(args.out)
