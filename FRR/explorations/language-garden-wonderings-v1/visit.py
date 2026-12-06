"""Save a continuous small-garden visit, one actual exchange at a time."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PARENT_COMMIT = "c851ec7c88adbfb0892a25f3c21a0087ed4aa698"
ANCHOR = "records/entry-012.json"
CAP = 192
INPUT_MAX = 4096
FIRST = 13
LAST = 20


def add(messages, role, content):
    return [*messages, {"role": role, "content": content}]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("prepare", "serve", "audit"))
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--source", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    p.add_argument("--journal", type=Path, default=HERE.parent / "language-garden-accompaniment-v1")
    args = p.parse_args()
    source, journal, out = args.source.resolve(), args.journal.resolve(), args.out
    sys.path.insert(0, str(source))
    from tune import load_base, read, sha, tokenizer_for, write

    manifest = read(source / "MANIFEST.json")["sha256"]
    for file in ("BASE_CONTRACT.json", "tune.py", "data.py", "eval_model.py"):
        assert sha(source / file) == manifest[file], file
    anchor_path = journal / ANCHOR
    anchor_hash = sha(anchor_path)
    assert anchor_hash == read(journal / "MANIFEST.json")["sha256"][ANCHOR]
    anchor_record = read(anchor_path)
    assert anchor_record["entry"] == FIRST - 1
    original = anchor_record["reply"]
    base_pin = read(source / "BASE_CONTRACT.json")
    setup = {
        "anchor_commit": PARENT_COMMIT, "anchor": ANCHOR, "anchor_sha256": anchor_hash,
        "body": base_pin["model"], "revision": base_pin["revision"], "adapter": None,
        "input_limit": INPUT_MAX, "generation_cap": CAP, "decoder": "greedy", "first_entry": FIRST, "last_entry_limit": LAST,
        "protocol_sha256": sha(HERE / "PROTOCOL.md"), "runner_sha256": sha(HERE / "visit.py"),
    }
    if args.phase == "prepare":
        out.mkdir(parents=True, exist_ok=True)
        write(out / "SESSION.json", setup)
        return
    assert read(out / "SESSION.json") == setup
    tok = tokenizer_for(args.model)
    messages = add(original["messages"], "assistant", original["text"])
    previous = anchor_hash
    next_entry = FIRST
    stats = {"eos": 0, "token_limit": 0}

    def token_ids(turns):
        assert all(t not in m["content"] for m in turns for t in tok.all_special_tokens)
        return tok.apply_chat_template(turns, tokenize=True, add_generation_prompt=True)

    def check(reply, expected):
        assert reply["messages"] == expected
        ids = token_ids(expected)
        assert reply["input_token_ids"] == ids and len(ids) <= INPUT_MAX
        output = reply["output_token_ids"]
        assert 0 < len(output) <= CAP and tok.eos_token_id not in output[:-1]
        assert tok.decode(output, skip_special_tokens=True) == reply["text"]
        ended = output[-1] == tok.eos_token_id
        assert reply["stop"] == ("eos" if ended else "token_limit")
        assert ended or len(output) == CAP

    for path in sorted(out.glob("entry-*.json")):
        assert path.name == f"entry-{next_entry:03d}.json"
        record = read(path)
        assert record["entry"] == next_entry and record["parent_sha256"] == previous
        expected = add(messages, "user", record["visitor"])
        reply = record["reply"]
        check(reply, expected)
        messages = add(expected, "assistant", reply["text"])
        stats[reply["stop"]] += 1
        previous = sha(path)
        next_entry += 1
    pending = out / "pending.json"
    if args.phase == "audit":
        print(json.dumps({
            "entries": next_entry - FIRST, "last_entry": next_entry - 1, "stops": stats, "last_sha256": previous,
            "pending": pending.exists(), "anchor_sha256": anchor_hash,
        }, indent=2))
        return
    if next_entry > LAST:
        print("The block is complete.", flush=True)
        return
    import torch
    from eval_model import generate_batch
    torch.set_num_threads(2)
    model = load_base(args.model).eval()
    assert not any(p.requires_grad for p in model.parameters())

    def generate(draft):
        nonlocal messages, previous, next_entry
        assert draft["entry"] == next_entry and draft["parent_sha256"] == previous
        expected = add(messages, "user", draft["visitor"])
        assert len(token_ids(expected)) <= INPUT_MAX
        reply, = generate_batch(model, tok, [expected], batch_size=1, max_new_tokens=CAP)
        check(reply, expected)
        path = out / f"entry-{next_entry:03d}.json"
        write(path, draft | {"reply": reply})
        previous = sha(path)
        messages = add(expected, "assistant", reply["text"])
        print(f"ENTRY {next_entry:03d} [{reply['stop']}, {len(reply['input_token_ids'])} input tokens]", flush=True)
        print(reply["text"], flush=True)
        next_entry += 1
        pending.unlink()

    if pending.exists():
        draft = read(pending)
        if draft["entry"] == next_entry - 1:
            saved = read(out / f"entry-{draft['entry']:03d}.json")
            assert all(saved[key] == value for key, value in draft.items())
            pending.unlink()
        else:
            generate(draft)
    while next_entry <= LAST:
        print(f"READY {next_entry:03d}", flush=True)
        line = sys.stdin.readline()
        if not line:
            break
        data = json.loads(line)
        if data.get("pause"):
            break
        contact = data["visitor"].strip()
        assert contact
        draft = {"entry": next_entry, "parent_sha256": previous, "visitor": contact}
        assert len(token_ids(add(messages, "user", contact))) <= INPUT_MAX
        write(pending, draft)
        generate(draft)


if __name__ == "__main__":
    main()
