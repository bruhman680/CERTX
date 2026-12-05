"""Try two seeded alternatives from a specific repeated greedy reply."""
import argparse
import json
from pathlib import Path
import sys

from run import CAP, dialogue, digest, inventory, read, validate

HERE = Path(__file__).resolve().parent
SEEDS = (113, 217)
TEMPERATURE = 0.7
TOP_P = 0.9
REFERENCE = "fresh-base-touch.json"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("fork", "turn", "audit"))
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--visitor", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seed", type=int, choices=SEEDS)
    p.add_argument("--message", type=Path)
    args = p.parse_args()
    pins = inventory(args.archive, args.visitor)
    root = args.out
    assert read(root / "INPUTS.json") == pins
    baseline = read(root / REFERENCE)
    assert baseline["body"] == "base"
    config = {"source_sha256": digest(Path(__file__)), "reference": REFERENCE,
              "reference_sha256": digest(root / REFERENCE), "seeds": list(SEEDS), "temperature": TEMPERATURE,
              "top_p": TOP_P, "cap": CAP}
    sys.path.insert(0, str(args.archive.resolve()))
    from tune import load_base, tokenizer_for, write
    tok = tokenizer_for(args.model)
    validate(baseline["reply"], tok)

    if args.phase == "audit":
        assert read(root / "WANDER_INPUTS.json") == config
        receipts = {}
        for path in sorted(root.glob("wander-*.json")):
            data = read(path)
            validate(data["reply"], tok)
            seed = data["seed"]
            if data["previous"] is None:
                assert path.name == f"wander-{seed}.json"
                assert seed in SEEDS
                assert data["reply"]["messages"] == baseline["reply"]["messages"]
            else:
                assert data["previous"] == f"wander-{seed}.json"
                parent = read(root / data["previous"])["reply"]
                assert data["reply"]["messages"][:-1] == dialogue(parent)
                assert data["reply"]["messages"][-1]["role"] == "user"
            receipts[path.name] = {"seed": seed, "stop": data["reply"]["stop"]}
        print(json.dumps({"generations": len(receipts), "turns": receipts}, indent=2))
        return

    import torch
    from transformers import GenerationConfig
    torch.set_num_threads(2)
    model = load_base(args.model).eval()
    assert not any(parameter.requires_grad for parameter in model.parameters())

    def sample(name, messages, seed, previous):
        assert all(token not in part["content"] for token in tok.all_special_tokens for part in messages)
        tokens = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        assert len(tokens) <= 2048
        x = torch.tensor([tokens])
        torch.manual_seed(seed)
        with torch.inference_mode():
            generated = model.generate(
                x, attention_mask=torch.ones_like(x),
                generation_config=GenerationConfig(
                    do_sample=True, temperature=TEMPERATURE, top_p=TOP_P, top_k=0, max_new_tokens=CAP,
                    bos_token_id=tok.bos_token_id, eos_token_id=tok.eos_token_id,
                    pad_token_id=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id,
                    use_cache=True,
                )
            )[0, len(tokens):].tolist()
        reply = {"messages": messages, "text": tok.decode(generated, skip_special_tokens=True),
                 "input_token_ids": tokens, "output_token_ids": generated,
                 "stop": "eos" if generated[-1] == tok.eos_token_id else "token_limit"}
        validate(reply, tok)
        write(root / name, {"previous": previous, "seed": seed, "reply": reply})
        print(f"{name} [{reply['stop']}]\n{reply['text']}", flush=True)

    if args.phase == "fork":
        write(root / "WANDER_INPUTS.json", config)
        for seed in SEEDS:
            sample(f"wander-{seed}.json", baseline["reply"]["messages"], seed, None)
    else:
        assert read(root / "WANDER_INPUTS.json") == config
        if args.seed is None or args.message is None:
            p.error("turn requires --seed and --message")
        previous = f"wander-{args.seed}.json"
        history = dialogue(read(root / previous)["reply"])
        text = args.message.read_text().strip()
        assert text
        messages = history + [{"role": "user", "content": text}]
        sample(f"wander-{args.seed}-follow.json", messages, args.seed, previous)


if __name__ == "__main__":
    main()
