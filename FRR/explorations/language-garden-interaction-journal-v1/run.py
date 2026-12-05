"""Continue the archived visitor conversation with append-only guided branches."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
REPO_COMMIT = "6e7b49c70d23d262aed8e1837230f454edd7ec00"
CAP = 96
STEP40 = "cfe2c65f0f10e9c1330a1e14c8c483bccea6d969f1f066375d0c7528010f6b43"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def inventory(archive, visitor):
    model_pins = read(archive / "MANIFEST.json")["sha256"]
    for file in ("data.py", "tune.py", "eval_model.py", "BASE_CONTRACT.json",
                 "adapter/adapter_model.safetensors", "adapter/adapter_config.json"):
        assert digest(archive / file) == model_pins[file], file
    assert model_pins["adapter/adapter_model.safetensors"] == STEP40
    old_sha = digest(visitor / "LIVE_END.json")
    assert old_sha == read(visitor / "MANIFEST.json")["sha256"]["LIVE_END.json"]
    return {
        "prior_commit": REPO_COMMIT, "prior_hash": old_sha, "sha256": {
            name: digest(HERE / name) for name in ("run.py", "PROTOCOL.md", "FIRST.txt", "PAGE.txt")
        },
        "adapter_sha256": STEP40, "max_new_tokens": CAP,
    }


def dialogue(previous):
    return previous["messages"] + [{"role": "assistant", "content": previous["text"]}]


def validate(reply, tok):
    inputs = tok.apply_chat_template(reply["messages"], tokenize=True, add_generation_prompt=True)
    assert inputs == reply["input_token_ids"] and len(inputs) <= 2048
    tokens = reply["output_token_ids"]
    assert 0 < len(tokens) <= CAP and tok.eos_token_id not in tokens[:-1]
    assert tok.decode(tokens, skip_special_tokens=True) == reply["text"]
    assert reply["stop"] == ("eos" if tokens[-1] == tok.eos_token_id else "token_limit")
    if reply["stop"] == "token_limit":
        assert len(tokens) == CAP


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("prepare", "turn", "audit"))
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--archive", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    p.add_argument("--visitor", type=Path, default=HERE.parent / "language-garden-open-visitor-v1")
    p.add_argument("--name")
    p.add_argument("--previous")
    p.add_argument("--message", type=Path)
    p.add_argument("--body", choices=("step40", "base"), default="step40")
    args = p.parse_args()
    pin = inventory(args.archive, args.visitor)
    initial = read(args.visitor / "LIVE_END.json")
    sys.path.insert(0, str(args.archive.resolve()))
    from tune import load_base, tokenizer_for, write
    if args.phase == "prepare":
        args.out.mkdir(parents=True, exist_ok=True)
        write(args.out / "INPUTS.json", pin)
        return
    assert read(args.out / "INPUTS.json") == pin
    tok = tokenizer_for(args.model)

    if args.phase == "audit":
        results = {}
        for path in sorted(args.out.glob("turn-*.json")):
            record = read(path)
            assert path.name == "turn-" + record["name"] + ".json"
            previous = record["previous"]
            prior = initial if previous is None else read(args.out / f"turn-{previous}.json")["reply"]
            if previous is not None:
                assert read(args.out / f"turn-{previous}.json")["body"] == record["body"]
            messages = dialogue(prior) + [{"role": "user", "content": record["contact"]}]
            assert messages == record["reply"]["messages"]
            validate(record["reply"], tok)
            results[record["name"]] = {"body": record["body"], "input_tokens": len(record["reply"]["input_token_ids"]),
                                       "output_tokens": len(record["reply"]["output_token_ids"]),
                                       "stop": record["reply"]["stop"]}
        print(json.dumps({"generations": len(results), "turns": results}, indent=2))
        return

    if not args.name or not re.fullmatch(r"[a-z0-9-]+", args.name) or args.message is None:
        p.error("turn requires a valid --name and --message")
    if args.previous is not None and not re.fullmatch(r"[a-z0-9-]+", args.previous):
        p.error("--previous must identify a local turn")
    destination = args.out / f"turn-{args.name}.json"
    if destination.exists():
        raise FileExistsError(destination)
    prior = initial
    if args.previous is not None:
        prev = read(args.out / f"turn-{args.previous}.json")
        assert prev["body"] == args.body
        prior = prev["reply"]
    user_text = args.message.read_text().strip()
    assert user_text and all(token not in user_text for token in tok.all_special_tokens)
    messages = dialogue(prior) + [{"role": "user", "content": user_text}]
    assert len(tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)) <= 2048
    import torch
    from peft import PeftModel
    from eval_model import generate_batch
    torch.set_num_threads(2)
    model = load_base(args.model)
    if args.body == "step40":
        model = PeftModel.from_pretrained(model, args.archive / "adapter", is_trainable=False)
    model.eval()
    assert not any(p.requires_grad for p in model.parameters())
    reply, = generate_batch(model, tok, [messages], 1, CAP)
    validate(reply, tok)
    assert digest(args.archive / "adapter/adapter_model.safetensors") == STEP40
    write(destination, {"name": args.name, "body": args.body, "previous": args.previous,
                        "contact": user_text, "reply": reply})
    print(f"{args.name} [{reply['stop']}]\n{reply['text']}", flush=True)


if __name__ == "__main__":
    main()
