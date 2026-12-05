"""Run or audit a detached, append-only open notebook conversation."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
INTRO = ("There’s an open notebook here. You can use the page however you like or leave it. "
         "I’m here if you’d like to exchange something.")
QUIET = "The notebook is still open."
ENDING = "The next page is open."
ARMS = ("live", "quiet")
LIMIT = 96
CONTACTS = 3
PARENT_SHA = "cfe2c65f0f10e9c1330a1e14c8c483bccea6d969f1f066375d0c7528010f6b43"
SOURCE_COMMIT = "72767519ac6d0d88620c2813b188ced6a28b114f"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def turn(role, content):
    return {"role": role, "content": content}


def extend(history, record):
    return [*history, turn("assistant", record["text"])]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("prepare", "opening", "contact", "end", "fresh", "audit"))
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--model", type=Path, required=True)
    cli.add_argument("--parent", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    cli.add_argument("--arm", choices=ARMS)
    cli.add_argument("--contact", type=Path)
    args = cli.parse_args()
    parent = args.parent.resolve()
    sys.path.insert(0, str(parent))
    from data import SYSTEM
    from tune import load_base, read, sha, tokenizer_for, write

    root = args.out
    manifest = read(parent / "MANIFEST.json")["sha256"]
    for file in ("data.py", "eval_model.py", "tune.py", "BASE_CONTRACT.json",
                 "adapter/adapter_model.safetensors", "adapter/adapter_config.json"):
        assert sha(parent / file) == manifest[file], file
    assert manifest["adapter/adapter_model.safetensors"] == PARENT_SHA
    setup = {
        "source_commit": SOURCE_COMMIT, "adapter_sha256": PARENT_SHA,
        "files": {n: digest(HERE / n) for n in ("session.py", "PROTOCOL.md")},
        "intro": INTRO, "quiet": QUIET, "ending": ENDING,
        "cap": LIMIT, "max_input_tokens": 2048, "contact_limit": CONTACTS,
    }
    if args.phase == "prepare":
        root.mkdir(parents=True, exist_ok=True)
        write(root / "INPUTS.json", setup)
        return
    assert setup == read(root / "INPUTS.json")
    tokenizer = tokenizer_for(args.model)

    def verify(rec, messages):
        assert rec["messages"] == messages
        ids = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        assert rec["input_token_ids"] == ids and len(ids) <= setup["max_input_tokens"]
        emitted = rec["output_token_ids"]
        assert 0 < len(emitted) <= LIMIT
        assert tokenizer.decode(emitted, skip_special_tokens=True) == rec["text"]
        assert tokenizer.eos_token_id not in emitted[:-1]
        assert rec["stop"] == ("eos" if emitted[-1] == tokenizer.eos_token_id else "token_limit")
        if rec["stop"] == "token_limit":
            assert len(emitted) == LIMIT

    prefix = [turn("system", SYSTEM), turn("user", INTRO)]
    start_file = root / "OPENING.json"
    if args.phase != "opening":
        shared = read(start_file)
        verify(shared, prefix)

    def history(arm):
        messages = extend(prefix, shared)
        contacts = sorted(root.glob(f"{arm.upper()}_CONTACT_[0-9][0-9].json"))
        assert len(contacts) <= CONTACTS
        for i, f in enumerate(contacts, 1):
            assert f.name == f"{arm.upper()}_CONTACT_{i:02d}.json"
            rec = read(f)
            new = rec["messages"][-1]
            assert new["role"] == "user"
            if arm == "quiet":
                assert new["content"] == QUIET
            verify(rec, messages + [new])
            messages = extend(rec["messages"], rec)
        return messages, len(contacts)

    fresh = [turn("system", SYSTEM), turn("user", INTRO + "\n\n" + ENDING)]
    if args.phase == "audit":
        counts = {"opening": 1}
        fresh_file = root / "FRESH.json"
        if fresh_file.exists():
            verify(read(fresh_file), fresh)
            counts["fresh"] = 1
        for arm in ARMS:
            messages, n = history(arm)
            counts[arm] = n
            path = root / f"{arm.upper()}_END.json"
            if path.exists():
                verify(read(path), messages + [turn("user", ENDING)])
                counts[arm] += 1
        print(json.dumps({"adapter_sha256": PARENT_SHA, "checked": sum(counts.values()),
                          "generations": counts}, indent=2))
        return

    if args.phase == "opening":
        path, messages = start_file, prefix
    elif args.phase == "fresh":
        path, messages = root / "FRESH.json", fresh
    elif args.phase in ("contact", "end"):
        if args.arm is None:
            cli.error("--arm is required for contact and end")
        messages, n = history(args.arm)
        end = root / f"{args.arm.upper()}_END.json"
        if end.exists():
            raise FileExistsError(end)
        if args.phase == "end":
            path, user_text = end, ENDING
        else:
            assert n < CONTACTS
            path = root / f"{args.arm.upper()}_CONTACT_{n + 1:02d}.json"
            if args.arm == "live":
                if args.contact is None:
                    cli.error("--contact is required for a live reply")
                user_text = args.contact.read_text().strip()
            else:
                user_text = QUIET
        assert user_text and all(word not in user_text for word in tokenizer.all_special_tokens)
        messages += [turn("user", user_text)]

    if path.exists():
        raise FileExistsError(path)
    assert len(tokenizer.apply_chat_template(messages, tokenize=True,
                                              add_generation_prompt=True)) <= setup["max_input_tokens"]
    if any(token in t["content"] for token in tokenizer.all_special_tokens for t in messages):
        raise ValueError("Special token text in an ordinary conversation")
    import torch
    from peft import PeftModel
    from eval_model import generate_batch
    torch.set_num_threads(2)
    model = PeftModel.from_pretrained(load_base(args.model), parent / "adapter", is_trainable=False).eval()
    assert not any(p.requires_grad for p in model.parameters())
    record, = generate_batch(model, tokenizer, [messages], 1, LIMIT)
    verify(record, messages)
    assert sha(parent / "adapter/adapter_model.safetensors") == PARENT_SHA
    write(path, record)
    print(f"{path.name} [{record['stop']}]\n{record['text']}", flush=True)


if __name__ == "__main__":
    main()
