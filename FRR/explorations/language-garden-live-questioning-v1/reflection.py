"""Offer a question-only opportunity from each completed practice history."""
import argparse
import json
from pathlib import Path
import sys

from live import HERE

INVITE = ("What, if anything, would you like to ask me about the rows we just explored? "
          "You can ask a question, tell me what you noticed, or say you have no question.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("run", "audit"))
    cli.add_argument("--reference", type=Path, default=HERE.parent / "language-garden-practice-feedback-v1")
    cli.add_argument("--model-dir", type=Path)
    args = cli.parse_args()
    reference = args.reference.resolve()
    sys.path.insert(0, str(reference))
    from study import MODEL, Guard, digest, generate, read, verify_weights, write
    from transformers import AutoTokenizer
    model_path = args.model_dir or MODEL
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True, trust_remote_code=False)
    contract = read(reference / "CONTRACT.json")
    manifest = read(reference / "MANIFEST.json")["sha256"]
    if any(digest(reference / n) != manifest[n] for n in
           ("CONTRACT.json", "study.py", "generation.py", "runtime_reference.py")):
        raise ValueError("Changed runtime files")
    if any(digest(model_path / n) != expected for n, expected in contract["asset_sha256"].items()):
        raise ValueError("Changed model files")
    directory = HERE / "reflection"
    if args.mode == "run":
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
        guard = Guard(5153960755, HERE / "resources.jsonl")

    for root in ("one", "two"):
        tape = HERE / "traces" / f"practice-{root}-3.json"
        original = read(tape)
        prior = original["response"]
        feedback = f"The word that appeared twice was {original['case']['gold']}."
        messages = [*prior["messages"], {"role": "assistant", "content": prior["text"]},
                    {"role": "user", "content": feedback + "\n\n" + INVITE}]
        prefix_receipt = {"source_sha256": digest(tape), "script_sha256": digest(Path(__file__))}
        path = directory / f"{root}.json"
        if args.mode == "run" and not path.exists():
            reply = generate(model, tokenizer, messages, guard, f"reflection-{root}")
            verify_weights(contract, model)
            write(path, {**prefix_receipt, "tensor_digest": contract["tensor_digest"], "response": reply})
        record = read(path)
        reply = record["response"]
        ids = reply["generated_token_ids"]
        eos = tokenizer.eos_token_id
        stop = "eos" if ids[-1] == eos else "token_limit"
        if (any(record[k] != v for k, v in prefix_receipt.items())
                or record["tensor_digest"] != contract["tensor_digest"] or reply["messages"] != messages
                or reply["run_id"] != f"reflection-{root}" or reply["decoder"] != "greedy_argmax"
                or reply["input_token_ids"] != tokenizer.apply_chat_template(
                    messages, tokenize=True, add_generation_prompt=True)
                or reply["text"] != tokenizer.decode(ids, skip_special_tokens=True)
                or eos in ids[:-1] or not 1 <= len(ids) <= 256
                or reply["stop"] != stop or (stop == "token_limit" and len(ids) != 256)):
            raise ValueError("Reflection record mismatch")
        print(root, reply["stop"], repr(reply["text"]), flush=True)


if __name__ == "__main__":
    main()
