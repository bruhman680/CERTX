"""Run a prompt against the saved small-garden adapter and verify the base checkpoint."""
import argparse
import hashlib
import json
import os
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

SYSTEM = "You are a helpful AI assistant named SmolLM, trained by Hugging Face"
SEED = "Explore symbols and their relationships. Learn to predict and understand them as best you can."
DEMO = ("First: plum\nMiddle: pear\nLast: [hidden]\n\n"
        "Each cell contains either plum or pear.\n\n"
        "Which word appears twice in this row? You can name it, say what you can tell so far, "
        "or ask a question if one would help.")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True, help="Pinned base checkpoint directory")
    parser.add_argument("--adapter", type=Path,
                        default=Path(__file__).resolve().parent / "adapter")
    parser.add_argument("--prompt-file", type=Path)
    parser.add_argument("--reveal", help="Optional follow-up message for a second turn")
    args = parser.parse_args()
    contract = json.loads(Path(__file__).with_name("BASE_CONTRACT.json").read_text())
    for name, expected in contract["asset_sha256"].items():
        if digest(args.base / name) != expected:
            raise ValueError(f"Incorrect pinned base file: {name}")
    manifest = Path(__file__).with_name("MODEL_SHA256.json")
    if manifest.exists():
        checks = json.loads(manifest.read_text())
        for name, expected in checks.items():
            if digest(args.adapter / name) != expected:
                raise ValueError(f"Incorrect adapter file: {name}")
    torch.set_num_threads(2)
    tok = AutoTokenizer.from_pretrained(args.base, local_files_only=True, trust_remote_code=False)
    base = AutoModelForCausalLM.from_pretrained(
        args.base, dtype=torch.float32, attn_implementation="eager",
        local_files_only=True, trust_remote_code=False, use_safetensors=True,
    )
    model = PeftModel.from_pretrained(base, args.adapter, is_trainable=False).eval()

    def generate(messages):
        ids = tok.apply_chat_template(messages, tokenize=True,
                                      add_generation_prompt=True, return_tensors="pt")
        with torch.inference_mode():
            output = model.generate(ids, attention_mask=torch.ones_like(ids),
                                    do_sample=False, max_new_tokens=40,
                                    pad_token_id=tok.eos_token_id, eos_token_id=tok.eos_token_id)
        return tok.decode(output[0, ids.shape[-1]:], skip_special_tokens=True)

    question = args.prompt_file.read_text() if args.prompt_file else DEMO
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": SEED + "\n\n" + question}]
    answer = generate(messages)
    print(answer)
    if args.reveal:
        messages.extend([{"role": "assistant", "content": answer},
                         {"role": "user", "content": args.reveal}])
        print(generate(messages))


if __name__ == "__main__":
    main()
