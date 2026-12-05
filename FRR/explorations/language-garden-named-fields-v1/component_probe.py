"""Probe named equality and use of a stated relation as separate tasks."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

from audit import CLAUSE, digest
from evaluate import CAP, turns


def make_probe(cases, system):
    families = list(dict.fromkeys(case["family_id"] for case in cases))[:4]
    assert len(families) == 4
    routes = []
    for case in cases:
        if case["family_id"] not in families:
            continue
        for branch, prompt in enumerate(case["visible_prompts"]):
            seed, rule, row, *_ = prompt.split("\n\n")
            clauses = CLAUSE.findall(rule)
            assert len(clauses) == 2
            left, right = clauses[0][:2]
            assert all(c[:2] == (left, right) for c in clauses)
            facts = dict(line.split(": ") for line in row.splitlines())
            equality = facts[left] == facts[right]
            relation = "same" if equality else "different"
            gold, = [label for _, _, condition, label in clauses
                     if equality == (condition == "the same word")]
            assert len(set(facts.values())) == 2 and gold == case["words"][branch]
            # Keep the whole row for comparison. Use the given relation alone in the mapping task.
            compare = "\n\n".join((seed, row, f"Compare {left} and {right}. "
                                     "Do they contain the same word or different words? "
                                     "Answer with one word, same or different."))
            given = (f"{left} and {right} have the same word."
                     if equality else f"{left} and {right} have different words.")
            map_label = "\n\n".join((seed, rule, given, "What is the resulting label?"))
            shared = {"case": case["id"], "family": case["family_id"], "branch": branch,
                      "named_variant": case["named_variant"], "clause_order": case["clause_order"],
                      "relation": relation}
            routes.extend([
                shared | {"component": "comparison", "answer": relation, "messages": turns(system, compare)},
                shared | {"component": "mapping", "answer": gold, "messages": turns(system, map_label)},
            ])
    return families, routes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--parent", type=Path, required=True)
    args = p.parse_args()
    args.out = args.out.resolve()
    sys.path.insert(0, str(args.parent.resolve()))
    from data import SYSTEM
    import eval_model as scorer
    from peft import PeftModel
    import torch
    import tune

    torch.set_num_threads(2)
    pins = tune.read(args.out / "INPUTS.json")
    data_path = args.out / "DATASET.json"
    assert digest(data_path) == pins["dataset_sha256"]
    assert digest(args.parent / "adapter" / "adapter_model.safetensors") == pins["parent_adapter_sha256"]
    families, examples = make_probe(tune.read(data_path)["final"], SYSTEM)
    tune.write(args.out / "COMPONENT_INPUTS.json", {
        "families": families, "adapter_sha256": pins["parent_adapter_sha256"],
        "dataset_sha256": pins["dataset_sha256"], "source_sha256": digest(Path(__file__)),
        "cases": examples, "cap": CAP, "design": "adaptive diagnostic after the main reserve",
    })
    tok = tune.tokenizer_for(args.model)
    model = PeftModel.from_pretrained(tune.load_base(args.model), args.parent / "adapter",
                                      is_trainable=False).eval()
    replies = scorer.generate_batch(model, tok, [row["messages"] for row in examples], 4, CAP)
    scores = defaultdict(list)
    raw = []
    for sample, reply in zip(examples, replies, strict=True):
        assert sample["messages"] == reply["messages"]
        bare = scorer.normalize(reply["text"]).removesuffix(".")
        correct = bare == sample["answer"]
        record = sample | reply | {"correct": correct}
        raw.append(record)
        scores[sample["component"]].append(record)
    metrics = {}
    for component, entries in scores.items():
        paired = defaultdict(list)
        families = defaultdict(list)
        for entry in entries:
            paired[(entry["family"], entry["clause_order"], entry["branch"])].append(entry["correct"])
            families[entry["family"]].append(entry["correct"])
        assert all(len(v) == 2 for v in paired.values()) and all(len(v) == 8 for v in families.values())
        metrics[component] = {
            "calls": len(entries), "correct": sum(r["correct"] for r in entries),
            "named_pairs": len(paired), "named_pairs_correct": sum(all(flags) for flags in paired.values()),
            "families": len(families), "families_correct": sum(all(flags) for flags in families.values()),
            "by_relation": {relation: {
                "calls": sum(r["relation"] == relation for r in entries),
                "correct": sum(r["correct"] and r["relation"] == relation for r in entries),
            } for relation in ("same", "different")},
            "caps": sum(r["stop"] == "token_limit" for r in entries),
        }
    tune.write(args.out / "COMPONENT_PROBE.json", {
        "adapter_sha256": pins["parent_adapter_sha256"], "metrics": metrics, "records": raw,
    })
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
