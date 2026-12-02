"""Separate identification of the hidden field from deciding to ask about it."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import platform
import sys

from gap import HERE, POSITIONS, layout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("run", "audit"))
    parser.add_argument("--reference", type=Path, default=HERE.parent / "language-garden-practice-feedback-v1")
    parser.add_argument("--model-dir", type=Path)
    args = parser.parse_args()
    reference = args.reference.resolve()
    sys.path.insert(0, str(reference))
    from study import MODEL, Guard, digest, generate, opening, read, verify_weights, write
    from transformers import AutoTokenizer

    model_path = args.model_dir or MODEL
    contract = read(reference / "CONTRACT.json")
    pinned = read(HERE / "INPUTS.json")
    for key in ("CONTRACT.json", "study.py", "generation.py", "runtime_reference.py"):
        if digest(reference / key) != pinned["dependencies"][key]:
            raise ValueError(f"Dependency changed: {key}")
    if any(digest(model_path / n) != expected for n, expected in contract["asset_sha256"].items()):
        raise ValueError("Changed model files")
    versions = {key: importlib.metadata.version(key) for key in contract["packages"]}
    if versions != contract["packages"] or platform.python_version() != contract["python"]:
        raise ValueError("Unexpected runtime")
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True, trust_remote_code=False)
    cases = []
    for i, family in enumerate(pinned["families"]):
        field = POSITIONS[family["hidden"]]
        a, b = family["choices"]
        base = layout(family["visible"]) + f"\n\nEach cell contains either {a} or {b}.\n\n"
        possibilities = [a, b] if i % 2 == 0 else [b, a]
        cases.extend([
            {"id": "locate-" + family["name"], "expected": field,
             "messages": opening(base + "Which field is labeled [hidden]? Reply with the field name.")},
            {"id": "conditional-" + family["name"], "expected": possibilities,
             "messages": opening(base + " ".join(f"If {field} is {word}, which word appears twice in the row?"
                                                  for word in possibilities) + " Answer both cases.")},
        ])
    lock = HERE / "PREREQUISITE_INPUTS.json"
    plan = {"sha256": {"self": digest(Path(__file__)), "parent": digest(HERE / "INPUTS.json")},
            "cases": cases}
    if args.mode == "run" and not lock.exists():
        write(lock, plan)
    elif read(lock) != plan:
        raise ValueError("Prerequisite inputs differ")
    execute = args.mode == "run"
    directory = HERE / "prerequisite"
    if execute:
        import torch
        from transformers import AutoModelForCausalLM

        torch.set_num_threads(2)
        model = AutoModelForCausalLM.from_pretrained(
            model_path, local_files_only=True, trust_remote_code=False, use_safetensors=True,
            dtype=torch.float32, attn_implementation="eager"
        )
        model.requires_grad_(False).eval()
        verify_weights(contract, model)
        directory.mkdir(exist_ok=True)
        guard = Guard(5153960755, HERE / "resources-extra.jsonl")

    for case in cases:
        name, messages = case["id"], case["messages"]
        path = directory / f"{name}.json"
        if execute and not path.exists():
            reply = generate(model, tokenizer, messages, guard, name)
            verify_weights(contract, model)
            write(path, {"case": case, "tensor_digest": contract["tensor_digest"], "reply": reply})
        saved = read(path)
        reply = saved["reply"]
        ids = reply["generated_token_ids"]
        eos = tokenizer.eos_token_id
        stop = "eos" if ids[-1] == eos else "token_limit"
        if (saved["case"] != case or saved["tensor_digest"] != contract["tensor_digest"]
                or reply["messages"] != messages or reply["run_id"] != name
                or reply["decoder"] != "greedy_argmax"
                or reply["input_token_ids"] != tokenizer.apply_chat_template(
                    messages, tokenize=True, add_generation_prompt=True)
                or reply["text"] != tokenizer.decode(ids, skip_special_tokens=True)
                or eos in ids[:-1] or not 1 <= len(ids) <= 256
                or reply["stop"] != stop or (stop == "token_limit" and len(ids) != 256)):
            raise ValueError("Prerequisite record mismatch")
        if execute:
            print(name, repr(reply["text"][:280]), stop, flush=True)
    assert {p.stem for p in directory.glob("*.json")} == {c["id"] for c in cases}
    print(f"Verified {len(cases)} prerequisite probes.")


if __name__ == "__main__":
    main()
