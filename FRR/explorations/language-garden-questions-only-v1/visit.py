"""Carry a garden conversation using two saved views of the same page."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ANCHOR = "records/entry-035.json"
ANCHOR_COMMIT = "90223f1d016ac605184811edeaef45051212196e"
CAP = 192
INPUT_MAX = 4096
FIRST = 36
LAST = 38


def turn(role, content):
    return {"role": role, "content": content}


def saved_history(reply):
    return [*reply["messages"], turn("assistant", reply["text"])]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("prepare", "serve", "audit"))
    p.add_argument("--model", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--source", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    p.add_argument("--journal", type=Path, default=HERE.parent / "language-garden-notebook-three-cycles-v1")
    args = p.parse_args()
    source, journal, out = args.source.resolve(), args.journal.resolve(), args.out
    sys.path.insert(0, str(source))
    from tune import load_base, read, sha, tokenizer_for, write

    manifest = read(source / "MANIFEST.json")["sha256"]
    for file in ("BASE_CONTRACT.json", "tune.py", "data.py", "eval_model.py"):
        assert sha(source / file) == manifest[file], file
    anchor_path = journal / ANCHOR
    anchor_sha = sha(anchor_path)
    assert anchor_sha == read(journal / "MANIFEST.json")["sha256"][ANCHOR]
    anchor = read(anchor_path)
    prior = anchor["reply"]
    assert anchor["name"] == f"entry-{FIRST - 1:03d}" and prior["messages"][0]["role"] == "system"
    note = (HERE / "NOTE.txt").read_text().strip()
    opening = (HERE / "WONDER.txt").read_text().strip()
    note_sources = {}
    for cycle in range(1, 4):
        filename = f"records/cycle-{cycle:02d}.json"
        path = journal / filename
        assert sha(path) == read(journal / "MANIFEST.json")["sha256"][filename]
        assert read(path)["visitor"] in note.splitlines()
        note_sources[filename] = sha(path)
    base = read(source / "BASE_CONTRACT.json")
    setup = {
        "anchor_commit": ANCHOR_COMMIT, "anchor": ANCHOR, "anchor_sha256": anchor_sha,
        "model": base["model"], "revision": base["revision"], "adapter": None,
        "first_entry": FIRST, "last_entry_limit": LAST, "cap": CAP, "input_limit": INPUT_MAX,
        "decoder": "greedy", "shared_wondering": opening, "note_author": "visitor",
        "note_sources": note_sources,
        "sources": {name: sha(HERE / name) for name in ("visit.py", "PROTOCOL.md", "NOTE.txt", "WONDER.txt")},
    }
    if args.phase == "prepare":
        out.mkdir(parents=True, exist_ok=True)
        write(out / "SESSION.json", setup)
        return
    assert read(out / "SESSION.json") == setup
    tok = tokenizer_for(args.model)
    views = {
        "reference": saved_history(prior) + [turn("user", opening)],
        "notebook": [prior["messages"][0], turn("user", note + "\n\n" + opening)],
    }

    def tokens(messages):
        assert all(token not in m["content"] for m in messages for token in tok.all_special_tokens)
        return tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)

    def verify(record, name, parent, visitor, expected, view):
        assert record["name"] == name and record["view"] == view
        assert record["parent_sha256"] == parent and record["visitor"] == visitor
        reply = record["reply"]
        assert reply["messages"] == expected and reply["input_token_ids"] == tokens(expected)
        assert len(reply["input_token_ids"]) <= INPUT_MAX
        ids = reply["output_token_ids"]
        assert 0 < len(ids) <= CAP and tok.eos_token_id not in ids[:-1]
        assert reply["text"] == tok.decode(ids, skip_special_tokens=True)
        ended = ids[-1] == tok.eos_token_id
        assert reply["stop"] == ("eos" if ended else "token_limit")
        assert ended or len(ids) == CAP

    def name_for(view):
        return f"reference-{FIRST:03d}" if view == "reference" else f"entry-{FIRST:03d}"

    def path_for(name):
        return out / f"{name}.json"

    def initial_record(view):
        name = name_for(view)
        rec = read(path_for(name))
        verify(rec, name, anchor_sha, opening, views[view], view)
        return rec

    if args.phase == "serve":
        import torch
        from eval_model import generate_batch
        torch.set_num_threads(2)
        model = load_base(args.model).eval()
        assert not any(parameter.requires_grad for parameter in model.parameters())

    def generate(name, expected, visitor, parent, view):
        assert len(tokens(expected)) <= INPUT_MAX
        reply, = generate_batch(model, tok, [expected], 1, CAP)
        record = {"name": name, "view": view, "parent_sha256": parent,
                  "visitor": visitor, "reply": reply}
        verify(record, name, parent, visitor, expected, view)
        write(path_for(name), record)
        print(f"{name} [{reply['stop']}, {len(reply['input_token_ids'])} input tokens]", flush=True)
        print(reply["text"], flush=True)

    for view, expected in views.items():
        name = name_for(view)
        if args.phase == "serve" and not path_for(name).exists():
            generate(name, expected, opening, anchor_sha, view)
        initial_record(view)

    last = initial_record("notebook")
    parent_sha = sha(path_for(last["name"]))
    next_entry = FIRST + 1
    for path in sorted(out.glob("entry-*.json"))[1:]:
        name = f"entry-{next_entry:03d}"
        assert path == path_for(name)
        rec = read(path)
        expected = saved_history(last["reply"]) + [turn("user", rec["visitor"])]
        verify(rec, name, parent_sha, rec["visitor"], expected, "notebook")
        parent_sha = sha(path)
        last, next_entry = rec, next_entry + 1
    pending = out / "pending.json"
    if args.phase == "audit":
        reference = initial_record("reference")["reply"]
        notebook = initial_record("notebook")["reply"]
        print(json.dumps({
            "anchor_sha256": anchor_sha, "entry_count": next_entry - FIRST, "last_entry": next_entry - 1,
            "last_sha256": parent_sha, "reference_calls": 1, "pending": pending.exists(),
            "shared_wondering_comparison": {
                "reference_input_tokens": len(reference["input_token_ids"]),
                "notebook_input_tokens": len(notebook["input_token_ids"]),
                "same_reply": reference["output_token_ids"] == notebook["output_token_ids"],
            },
        }, indent=2))
        return

    def carry(draft):
        nonlocal last, parent_sha, next_entry
        name = f"entry-{next_entry:03d}"
        assert draft["name"] == name and draft["parent_sha256"] == parent_sha
        visitor = draft["visitor"]
        expected = saved_history(last["reply"]) + [turn("user", visitor)]
        generate(name, expected, visitor, parent_sha, "notebook")
        last = read(path_for(name))
        parent_sha = sha(path_for(name))
        next_entry += 1
        pending.unlink()

    if pending.exists():
        draft = read(pending)
        if draft["name"] == last["name"]:
            assert all(last[key] == value for key, value in draft.items())
            pending.unlink()
        else:
            carry(draft)
    while next_entry <= LAST:
        print(f"READY {next_entry:03d}", flush=True)
        line = sys.stdin.readline()
        if not line:
            break
        data = json.loads(line)
        if data.get("pause"):
            break
        visitor = data["visitor"].strip()
        assert visitor and len(tokens(saved_history(last["reply"]) + [turn("user", visitor)])) <= INPUT_MAX
        draft = {"name": f"entry-{next_entry:03d}", "parent_sha256": parent_sha, "visitor": visitor}
        write(pending, draft)
        carry(draft)


if __name__ == "__main__":
    main()
