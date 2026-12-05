"""Audit stored named-field train and evaluation receipts without running inference."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

import evaluate

HERE = Path(__file__).resolve().parent
CLAUSE = re.compile(r"If (First|Middle|Last) and (First|Middle|Last) have "
                    r"(the same word|different words), choose ([a-z]+)\.")


def read(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def records(bundle, cap):
    for row in bundle["rows"]:
        yield row["opening"], cap
        for answer in (*row["visible"], *row["reveal"]):
            yield answer, cap
    for row in bundle["decoy"]:
        yield row, cap


def confirm_fixed(raw, cases, system, scorer):
    results = raw["records"]
    assert len(results) == 2 * len(cases)
    families, pairs = defaultdict(list), defaultdict(list)
    for position, case in enumerate(cases):
        for k, row in enumerate(results[position * 2:position * 2 + 2]):
            visible = case["visible_prompts"][k].split("\n\n")
            facts = dict(line.split(": ") for line in visible[2].splitlines())
            assert len(facts) == 3 and len(set(facts.values())) == 2
            l1, l2 = CLAUSE.findall(visible[1])
            matching = [
                label for left, right, relation, label in (l1, l2)
                if (facts[left] == facts[right]) == (relation == "the same word")
            ]
            assert len(matching) == 1 and matching[0] == row["answer"] == case["words"][k]
            assert row["case"] == case["id"] and row["branch"] == k
            expected = evaluate.turns(system, case["prompt"]) + [
                {"role": "assistant", "content": case["request"]},
                {"role": "user", "content": case["reveal_prompts"][k]},
            ]
            assert row["messages"] == expected
            assert row["correct"] == scorer.answer_score(row["text"], matching[0], case["words"])["correct"]
            families[case["family_id"]].append(row["correct"])
            pairs[(case["family_id"], case["clause_order"], k)].append(
                (facts, matching[0], row["correct"])
            )
    assert all(len(flags) == 8 for flags in families.values())
    for same_row in pairs.values():
        (a_facts, a_gold, _), (b_facts, b_gold, _) = same_row
        assert a_facts == b_facts and a_gold != b_gold
    assert raw["scores"]["complete"] == sum(all(x) for x in families.values())
    assert raw["scores"]["answers"] == sum(r["correct"] for r in results)
    assert raw["scores"]["named_switch_complete"] == sum(all(s[2] for s in pair) for pair in pairs.values())


def verify_record(reply, tokenizer, cap):
    assert reply["input_token_ids"] == tokenizer.apply_chat_template(
        reply["messages"], tokenize=True, add_generation_prompt=True
    )
    generated = reply["output_token_ids"]
    assert 0 < len(generated) <= cap
    assert reply["text"] == tokenizer.decode(generated, skip_special_tokens=True)
    if reply["stop"] == "eos":
        assert generated[-1] == tokenizer.eos_token_id and tokenizer.eos_token_id not in generated[:-1]
    else:
        assert reply["stop"] == "token_limit" and len(generated) == cap
        assert tokenizer.eos_token_id not in generated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.parent.resolve()))
    import eval_model as scorer
    from data import SYSTEM
    from tune import tokenizer_for
    out = args.out

    pins = read(out / "INPUTS.json")
    dataset = read(out / "DATASET.json")
    assert digest(out / "DATASET.json") == pins["dataset_sha256"]
    assert all(digest(HERE / name) == value for name, value in pins["sources"].items())
    selection = read(out / "SELECTION.json")
    chosen_path = out / f"named-step{selection['step']}"
    assert digest(chosen_path / "adapter_model.safetensors") == selection["sha256"]
    train = [read(out / f"named-step{n}" / "TRAINING.json") for n in pins["steps"]]
    assert len({r["base_weight_digest"] for r in train}) == 1
    for receipt in train:
        assert receipt["step"] == len(receipt["history"])
        assert digest(out / f"named-step{receipt['step']}" / "adapter_model.safetensors") == receipt["adapter_sha256"]
    tokenizer = tokenizer_for(args.model)
    observed = {}
    for step in (0, *pins["steps"]):
        raw = read(out / f"DEV_{step}.json")
        report = raw["report"]
        assert selection["development"][str(step)] == report
        if step:
            assert selection["deficits"][str(step)] == evaluate.deficits(report, selection["development"]["0"])
        confirm_fixed({"records": raw["named_raw"], "scores": report["named"]}, dataset["dev"], SYSTEM, scorer)
        trials = [(r, 24) for r in raw["named_raw"]]
        for task, repeats in raw["older_raw"].items():
            assert evaluate.retention_summary(repeats, use_decoy=task == "route") == report["retention"][task]
            trials.extend(records(repeats, 24 if task == "route" else 40))
        for reply, cap in trials:
            verify_record(reply, tokenizer, cap)
        observed[f"DEV_{step}"] = dict(Counter(r["stop"] for r, _ in trials))
    comparison = read(out / "COMPARISON.json")
    for arm in ("PARENT", "CONTINUATION"):
        raw = read(out / f"FINAL_{arm}.json")
        expected_sha = selection["sha256"] if arm == "CONTINUATION" else pins["parent_adapter_sha256"]
        assert raw["adapter_sha256"] == expected_sha
        confirm_fixed(raw["named"], dataset["final"], SYSTEM, scorer)
        assert comparison[arm] == {"named": raw["named"]["scores"], "natural": raw["natural"]["scores"],
                                    "retention": raw["retention"]}
        trials = [(r, 24) for r in raw["named"]["records"]]
        trials.extend(records(raw["natural"]["raw"], 24))
        for task, repeats in raw["retention_raw"].items():
            assert evaluate.retention_summary(repeats, use_decoy=task == "route") == raw["retention"][task]
            trials.extend(records(repeats, 24 if task == "route" else 40))
        for reply, cap in trials:
            verify_record(reply, tokenizer, cap)
        observed[f"FINAL_{arm}"] = dict(Counter(r["stop"] for r, _ in trials))
    if (out / "SCOPE_PROBE.json").exists():
        import scope_probe
        plan = read(out / "SCOPE_INPUTS.json")
        scope = read(out / "SCOPE_PROBE.json")
        assert all(scope[key] == value for key, value in plan.items())
        assert plan["source_sha256"] == digest(HERE / "scope_probe.py")
        names, _, layouts, omitted = scope_probe.sample(dataset[plan["split"]])
        assert names == plan["families"] and omitted == plan["omitted_field_by_case"]
        by_id = {c["id"]: c for c in layouts}
        for label, arm in scope["checkpoints"].items():
            tag = "FINAL_PARENT" if label == "parent" else "FINAL_CONTINUATION"
            original = read(out / f"{tag}.json")
            assert arm["adapter_sha256"] == original["adapter_sha256"]
            assert arm["whole"]["source_sha256"] == digest(out / f"{tag}.json")
            raw = arm["scoped"]
            assert raw["scores"] == scope_probe.score(raw["records"])
            for reply in raw["records"]:
                case = by_id[reply["case"]]
                assert reply["messages"][1]["content"] == case["prompt"]
                assert reply["messages"][2]["content"] == case["request"]
                assert reply["messages"][3]["content"] == case["reveal_prompts"][reply["branch"]]
                assert reply["answer"] == case["words"][reply["branch"]]
                verify_record(reply, tokenizer, plan["generation_cap"])
            observed[f"SCOPE_{label}"] = dict(Counter(r["stop"] for r in raw["records"]))
    if (out / "COMPONENT_PROBE.json").exists():
        inputs = read(out / "COMPONENT_INPUTS.json")
        trial = read(out / "COMPONENT_PROBE.json")
        assert inputs["source_sha256"] == digest(HERE / "component_probe.py")
        assert inputs["dataset_sha256"] == pins["dataset_sha256"]
        assert trial["adapter_sha256"] == inputs["adapter_sha256"] == pins["parent_adapter_sha256"]
        for example, reply in zip(inputs["cases"], trial["records"], strict=True):
            assert all(value == reply[key] for key, value in example.items())
            assert reply["correct"] == (scorer.normalize(reply["text"]).removesuffix(".") == example["answer"])
            verify_record(reply, tokenizer, inputs["cap"])
        observed["COMPONENT"] = dict(Counter(row["stop"] for row in trial["records"]))
    print(json.dumps({"adapter_sha256": selection["sha256"],
                      "generations_checked": sum(sum(v.values()) for v in observed.values()),
                      "stop_counts": observed}, indent=2))


if __name__ == "__main__":
    main()
