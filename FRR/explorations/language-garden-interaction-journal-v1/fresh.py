"""Compare the same visitor invitation without the inherited turn history."""
from pathlib import Path
import argparse
import json
import re
import sys

from run import CAP, STEP40, dialogue, digest, inventory, read, validate

HERE = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("compare", "turn", "audit"))
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--visitor", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--name")
    p.add_argument("--message", type=Path)
    p.add_argument("--previous")
    args = p.parse_args()
    pins = inventory(args.archive, args.visitor)
    root = args.out
    assert read(root / "INPUTS.json") == pins
    sys.path.insert(0, str(args.archive.resolve()))
    from data import SYSTEM
    from tune import load_base, tokenizer_for, write
    tok = tokenizer_for(args.model)
    first = [{"role": "system", "content": SYSTEM},
             {"role": "user", "content": (HERE / "FIRST.txt").read_text().strip()}]
    if args.phase == "audit":
        audit = {}
        for path in sorted(root.glob("fresh-*.json")):
            rec = read(path)
            previous = rec["previous"]
            if previous:
                prev = read(root / f"fresh-{previous}.json")
                assert prev["body"] == rec["body"]
                expected = dialogue(prev["reply"]) + [{"role": "user", "content": rec["contact"]}]
                assert expected == rec["reply"]["messages"]
            else:
                assert rec["contact"] == first[-1]["content"]
                assert first == rec["reply"]["messages"]
                fork = read(root / f"turn-invitation-{'adapted' if rec['body']=='step40' else 'base'}.json")
                assert fork["contact"] == rec["contact"]
            validate(rec["reply"], tok)
            audit[path.name] = {"body": rec["body"], "stop": rec["reply"]["stop"]}
        print(json.dumps({"generations": len(audit), "turns": audit}, indent=2))
        return

    import torch
    from peft import PeftModel
    from eval_model import generate_batch
    torch.set_num_threads(2)

    def generate(name, body, previous, messages):
        path = root / f"fresh-{name}.json"
        if path.exists():
            raise FileExistsError(path)
        assert all(token not in turn["content"] for token in tok.all_special_tokens for turn in messages)
        assert len(tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)) <= 2048
        model = load_base(args.model)
        if body == "step40":
            model = PeftModel.from_pretrained(model, args.archive / "adapter", is_trainable=False)
        model.eval()
        assert not any(p.requires_grad for p in model.parameters())
        reply, = generate_batch(model, tok, [messages], 1, CAP)
        validate(reply, tok)
        assert digest(args.archive / "adapter/adapter_model.safetensors") == STEP40
        write(path, {"body": body, "previous": previous, "contact": messages[-1]["content"], "reply": reply})
        print(f"{name} [{reply['stop']}]\n{reply['text']}", flush=True)

    if args.phase == "compare":
        write(root / "FRESH_INPUTS.json", {"source_sha256": digest(Path(__file__)), "messages": first,
                                         "reason": "Compare inherited and fresh views after both guided replies repeated."})
        for body in ("step40", "base"):
            generate(body, body, None, first)
    else:
        assert read(root / "FRESH_INPUTS.json")["source_sha256"] == digest(Path(__file__))
        if not args.name or not re.fullmatch(r"[a-z0-9-]+", args.name) or args.message is None:
            p.error("turn requires --name, --previous and --message")
        if not args.previous or not re.fullmatch(r"[a-z0-9-]+", args.previous):
            p.error("--previous must identify a local fresh turn")
        prior = read(root / f"fresh-{args.previous}.json")
        messages = dialogue(prior["reply"]) + [{"role": "user", "content": args.message.read_text().strip()}]
        assert messages[-1]["content"]
        generate(args.name, prior["body"], args.previous, messages)


if __name__ == "__main__":
    main()
