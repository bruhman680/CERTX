"""Reconstruct counterfactual prompts and verify archived token traces and scoring."""
import argparse
from collections import Counter
import json
import re
from pathlib import Path

from data import SYSTEM
from eval_model import answer_score, score_opening
from tune import MODEL, ensure_frozen, read, sha, tokenizer_for


def check(out, model_path):
    data = ensure_frozen(out)
    tokenizer = tokenizer_for(model_path)

    def opening(text):
        return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]

    def receipt(record, messages, cap):
        assert record["messages"] == messages
        assert record["input_token_ids"] == tokenizer.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True
        )
        tokens = record["output_token_ids"]
        assert 0 < len(tokens) <= cap and tokenizer.eos_token_id not in tokens[:-1]
        assert tokenizer.decode(tokens, skip_special_tokens=True) == record["text"]
        assert record["stop"] == ("eos" if tokens[-1] == tokenizer.eos_token_id else "token_limit")
        assert record["stop"] == "eos" or len(tokens) == cap

    for split, key in (("dev", "dev_decoy"), ("final", "decoy")):
        controls = {r["pair_id"]: r for r in data[key]}
        assert len(controls) == len(data[split])
        for case in data[split]:
            control = controls[case["pair_id"]]
            assert case["hidden"] == control["hidden"]
            assert len(set(case["words"] + case["reveal_values"])) == 4
            assert control["answer"] in case["words"]
            left = re.findall(r"\w+|[^\w\s]", case["prompt"])
            right = re.findall(r"\w+|[^\w\s]", control["prompt"])
            changes = [(a, b) for a, b in zip(left, right, strict=True) if a != b]
            assert len(changes) == 1
            assert set(changes[0]) == set(case["words"]) and changes[0][1] == control["answer"]

    stats = {}
    for name, split, cap in (
        ("FINAL_PARENT", "final", 24), ("FINAL_CONTINUATION", "final", 24),
        ("PRIOR_PARENT", "prior", 40), ("PRIOR_CONTINUATION", "prior", 40),
    ):
        trace = read(out / f"{name}.json")
        counts = Counter()
        for case, row in zip(data[split], trace["rows"], strict=True):
            assert row["id"] == case["id"]
            first = row["opening"]
            start = opening(case["prompt"])
            receipt(first, start, cap)
            counts["calls"] += 1
            opening_score = score_opening(first["text"], case)
            assert all(first[k] == v for k, v in opening_score.items())
            actual_prefix = [*start, {"role": "assistant", "content": first["text"]}]
            for i, answer in enumerate(case["words"]):
                for kind, prompt in (
                    ("visible", opening(case["visible_prompts"][i])),
                    ("reveal", [*actual_prefix, {"role": "user", "content": case["reveal_prompts"][i]}]),
                ):
                    record = row[kind][i]
                    receipt(record, prompt, cap)
                    counts["calls"] += 1
                    assert record["answer"] == answer
                    score = answer_score(record["text"], answer, case["words"])
                    assert all(record[k] == v for k, v in score.items())
                    if kind == "reveal" and case.get("reveal_values") and record["text"].strip().casefold() == case["reveal_values"][i].casefold():
                        counts["copied_revealed_word"] += 1
            assert row["visible_pair_correct"] == all(r["correct"] for r in row["visible"])
            assert row["reveal_pair_correct"] == all(r["correct"] for r in row["reveal"])
            assert row["end_to_end_pair_correct"] == (first["targeted"] and row["reveal_pair_correct"])
        decoy = data["decoy" if split == "final" else "prior_decoy"]
        for case, record in zip(decoy, trace["decoy"], strict=True):
            assert case["id"] == record["id"]
            receipt(record, opening(case["prompt"]), cap)
            counts["calls"] += 1
            score = answer_score(record["text"], case["answer"])
            assert all(record[k] == v for k, v in score.items())
        assert counts["calls"] == trace["summary"]["call_total"]
        stats[name] = dict(counts)
    selected = read(out / "SELECTION.json")
    assert sha(Path(selected["adapter"]) / "adapter_model.safetensors") == selected["adapter_sha256"]
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("/workspace/relevance-learning"))
    parser.add_argument("--model-dir", type=Path, default=MODEL)
    args = parser.parse_args()
    check(args.out, args.model_dir)
