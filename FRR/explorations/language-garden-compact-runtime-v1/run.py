"""Evaluate frozen SmolLM2 with the archived compact FRR runtime in context."""
import argparse
import importlib.util
from contextlib import contextmanager
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
CAP = 24
STEP40 = "cfe2c65f0f10e9c1330a1e14c8c483bccea6d969f1f066375d0c7528010f6b43"
SOURCE_COMMIT = "8377a34ee8450b34c8ad7c204a5e70054e5bdfeb"
FRR_SHA = "14d55e2717dade31e104f22b829dfa693ff257e9692452e35a9e358ec2727c61"
ARMS = ("plain", "compact_frr", "length_control")


@contextmanager
def system_context(data, system):
    previous = data.SYSTEM
    data.SYSTEM = system
    try:
        yield
    finally:
        data.SYSTEM = previous


def primary_records(raw):
    for row in raw["rows"]:
        yield row["opening"]
        yield from row["visible"]
        yield from row["reveal"]
    yield from raw["decoy"]


def fixed_equality(model, tokenizer, cases, system, scorer):
    branches = []
    for case in cases:
        if case["template"] != "match":
            continue
        opening = [{"role": "system", "content": system},
                   {"role": "user", "content": case["prompt"]},
                   {"role": "assistant", "content": case["request"]}]
        for answer, prompt in zip(case["words"], case["reveal_prompts"], strict=True):
            branches.append((case, answer, [*opening, {"role": "user", "content": prompt}]))
    replies = scorer.generate_batch(model, tokenizer, [turns for _, _, turns in branches], 4, CAP)
    return [
        {"id": case["id"], "answer": answer}
        | reply | scorer.answer_score(reply["text"], answer, case["words"])
        for (case, answer, _), reply in zip(branches, replies, strict=True)
    ]


def paired_changes(before, after):
    changes = {"gains": [], "losses": []}
    for a, b in zip(before["by_family"], after["by_family"], strict=True):
        assert a["id"] == b["id"]
        if a["full_family"] != b["full_family"]:
            changes["gains" if b["full_family"] else "losses"].append(a["id"])
    return changes


def verify_transcripts(groups, systems, tokenize, offset):
    common = 0
    for group in groups:
        for plain, frr, control in zip(*(group[arm] for arm in ARMS), strict=True):
            for reply, arm in zip((plain, frr, control), ARMS, strict=True):
                assert reply["messages"][0]["content"] == systems[arm]
                assert reply["input_token_ids"] == tokenize(reply["messages"])
            # A natural reveal can have different assistant history. User turns are identical.
            assert plain["messages"][1::2] == frr["messages"][1::2] == control["messages"][1::2]
            if plain["messages"][1:] == frr["messages"][1:] == control["messages"][1:]:
                common += 1
                assert len(frr["input_token_ids"]) == len(control["input_token_ids"])
                assert len(frr["input_token_ids"]) - len(plain["input_token_ids"]) == offset
    return common


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    parent = args.parent.resolve()
    sys.path.insert(0, str(parent))
    from tune import load_base, read, sha, tokenizer_for, write
    import data
    import eval_model as scorer
    import torch
    from peft import PeftModel

    if args.out.exists() and any(args.out.iterdir()):
        raise FileExistsError(args.out)
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = read(parent / "MANIFEST.json")["sha256"]
    for name in ("data.py", "tune.py", "select.py", "eval_model.py", "DATASET.json",
                 "BASE_CONTRACT.json", "FINAL_CONTINUATION.json", "adapter/adapter_config.json",
                 "adapter/adapter_model.safetensors"):
        assert sha(parent / name) == manifest[name], name
    selection_spec = importlib.util.spec_from_file_location("relevance_selection", parent / "select.py")
    selection = importlib.util.module_from_spec(selection_spec)
    selection_spec.loader.exec_module(selection)
    assert sha(parent / "adapter/adapter_model.safetensors") == STEP40
    assert sha(HERE / "FRR_COMPACT.md") == FRR_SHA
    dataset = read(parent / "DATASET.json")
    cases, controls = dataset["final"], dataset["decoy"]
    assert len(cases) == len(controls) == 12
    systems = {
        "plain": data.SYSTEM,
        "compact_frr": data.SYSTEM + "\n\n" + (HERE / "FRR_COMPACT.md").read_text(),
        "length_control": data.SYSTEM + "\n\n" + (HERE / "LENGTH_CONTROL.txt").read_text(),
    }
    scorer.run_scorer_checks()
    torch.set_num_threads(2)
    tokenizer = tokenizer_for(args.model)

    def tokenize(messages):
        return tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)

    sample = {
        arm: tokenize([{"role": "system", "content": system},
                       {"role": "user", "content": cases[0]["prompt"]}])
        for arm, system in systems.items()
    }
    offset = len(sample["compact_frr"]) - len(sample["plain"])
    assert offset > 0 and len(sample["compact_frr"]) == len(sample["length_control"])
    assert all(ids[ids.index(tokenizer.eos_token_id):] == sample["plain"][
        sample["plain"].index(tokenizer.eos_token_id):] for ids in sample.values())
    write(args.out / "INPUTS.json", {
        "source_commit": SOURCE_COMMIT,
        "framing_sha256": {name: sha(HERE / name) for name in (
            "FRR_COMPACT.md", "LENGTH_CONTROL.txt", "PROTOCOL.md", "run.py")},
        "raw_dataset_sha256": manifest["DATASET.json"],
        "original_trace_sha256": manifest["FINAL_CONTINUATION.json"],
        "adapter_sha256": STEP40,
        "system_contents": systems,
        "additional_tokens": offset,
        "generation_cap": CAP,
    })
    model = PeftModel.from_pretrained(
        load_base(args.model), parent / "adapter", is_trainable=False
    ).eval()
    assert not any(parameter.requires_grad for parameter in model.parameters())
    runs, fixed, comparisons = {}, {}, {}
    for arm in ARMS:
        print(f"Running {arm}", flush=True)
        with system_context(data, systems[arm]):
            raw = scorer.evaluate(model, tokenizer, cases, decoy=controls, max_new_tokens=CAP)
        if arm == "plain":
            old = read(parent / "FINAL_CONTINUATION.json")
            assert all(raw[k] == old[k] for k in ("rows", "decoy", "generic", "summary"))
        fixed[arm] = fixed_equality(model, tokenizer, cases, systems[arm], scorer)
        write(args.out / f"{arm.upper()}.json", {"primary": raw, "fixed_equality": fixed[arm]})
        runs[arm] = list(primary_records(raw))
        comparisons[arm] = selection.joint(raw, cases, controls)
        print(arm, comparisons[arm]["counts"], flush=True)

    common = verify_transcripts((runs, fixed), systems, tokenize, offset)
    fixed_counts = {}
    for arm, records in fixed.items():
        by_case = {r["id"]: [b for b in records if b["id"] == r["id"]] for r in records}
        fixed_counts[arm] = {
            "correct": sum(r["correct"] for r in records),
            "correct_pairs": sum(a["correct"] and b["correct"] for a, b in by_case.values()),
            "identical_answers": sum(a["text"] == b["text"] for a, b in by_case.values()),
        }
    write(args.out / "COMPARISON.json", {
        "archive_exact_replay": True,
        "added_tokens": offset,
        "common_task_input_positions": common,
        "primary": comparisons,
        "paired_full_family_changes": {
            f"{after}_vs_{before}": paired_changes(comparisons[before], comparisons[after])
            for before, after in (("plain", "compact_frr"), ("length_control", "compact_frr"),
                                  ("plain", "length_control"))
        },
        "fixed_equality": fixed_counts,
        "stops": {arm: {group: {stop: sum(row["stop"] == stop for row in rows[arm])
                                for stop in ("eos", "token_limit")}
                        for group, rows in (("primary", runs), ("fixed_equality", fixed))}
                  for arm in ARMS},
    })
    print("Completed exact replay, token alignment checks and paired scoring", flush=True)


if __name__ == "__main__":
    main()
