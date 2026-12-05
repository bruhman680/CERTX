"""Check saved transcripts and receipts for this equality training run."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def load(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def primary(result):
    for row in result["rows"]:
        yield row["opening"]
        yield from row["visible"]
        yield from row["reveal"]
    yield from result["decoy"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    args = parser.parse_args()
    out = args.out
    sys.path.insert(0, str(args.parent.resolve()))
    from data import SYSTEM
    from tune import tokenizer_for

    frozen = load(out / "INPUTS.json")
    challenge = load(out / "CHALLENGE_INPUTS.json")
    assert sha(out / "DATASET.json") == frozen["dataset_sha256"] == challenge["dataset_sha256"]
    assert sha(out / "CHALLENGE_FIXTURES.json") == challenge["challenge_sha256"]
    assert sha(HERE / "challenge.py") == challenge["challenge_source_sha256"]
    assert all(sha(HERE / name) == expected for name, expected in frozen["source_sha256"].items())
    selection = load(out / "SELECTION.json")
    steps = frozen["steps"]
    receipts = [load(out / f"equality-step{n}" / "TRAINING.json") for n in steps]
    for receipt in receipts:
        path = out / f"equality-step{receipt['step']}" / "adapter_model.safetensors"
        assert sha(path) == receipt["adapter_sha256"]
        assert list(range(1, receipt["step"] + 1)) == [event["step"] for event in receipt["logs"]]
    assert len({r["base_weight_digest"] for r in receipts}) == 1

    tokenizer = tokenizer_for(args.model)
    stats = {}
    for file in (["DEV_0.json"] + [f"DEV_{step}.json" for step in steps]
                 + ["FINAL_PARENT.json", "FINAL_CONTINUATION.json", "CHALLENGE_RESULTS.json",
                    "RETENTION_ROUTING.json", "RETENTION_REPETITION.json"]):
        raw = load(out / file)
        if file.startswith(("DEV_", "FINAL_")):
            key = int(file.removeprefix("DEV_").removesuffix(".json")) if file.startswith("DEV_") else None
            if key is not None:
                assert raw["metrics"] == selection["development"][str(key)]
            else:
                label = file.removeprefix("FINAL_").removesuffix(".json")
                assert raw["metrics"] == load(out / "COMPARISON.json")["reserve"][label]
                assert raw["checkpoint_sha256"] == (
                    selection["sha256"] if label == "CONTINUATION" else frozen["parent_adapter_sha256"]
                )
            records = [*primary(raw["raw"]), *raw["fixed"], *raw["development_visible"]]
        elif file == "CHALLENGE_RESULTS.json":
            records = [r for arm in raw.values() for r in arm["replies"]]
            assert raw["parent"]["checkpoint_sha256"] == frozen["parent_adapter_sha256"]
            assert raw["continuation"]["checkpoint_sha256"] == selection["sha256"]
            for arm in raw.values():
                assert arm["answer_correct"] == sum(r["correct"] for r in arm["replies"])
                assert arm["complete_families"] == sum(
                    all(all(order["correct"]) for order in family) for family in arm["families"].values()
                )
        else:
            records = list(primary(raw))
            assert len(records) == raw["summary"]["call_total"]
        cap = 40 if file == "RETENTION_REPETITION.json" else frozen["generation_cap"]
        for reply in records:
            assert reply["messages"][0] == {"role": "system", "content": SYSTEM}
            assert reply["input_token_ids"] == tokenizer.apply_chat_template(
                reply["messages"], tokenize=True, add_generation_prompt=True
            )
            tokens = reply["output_token_ids"]
            assert 0 < len(tokens) <= cap
            assert reply["text"] == tokenizer.decode(tokens, skip_special_tokens=True)
            if reply["stop"] == "eos":
                assert tokens[-1] == tokenizer.eos_token_id
                assert tokenizer.eos_token_id not in tokens[:-1]
            else:
                assert reply["stop"] == "token_limit" and len(tokens) == cap
                assert tokenizer.eos_token_id not in tokens
        stats[file] = {"generations": len(records), "stops": dict(Counter(r["stop"] for r in records))}
    print(json.dumps({
        "saved_generations_checked": sum(r["generations"] for r in stats.values()),
        "selected_adapter_sha256": selection["sha256"], "transcripts": stats,
    }, indent=2))


if __name__ == "__main__":
    main()
