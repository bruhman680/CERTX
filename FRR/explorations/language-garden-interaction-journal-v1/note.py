"""Test a short notebook rendering of the model's own earlier idea."""
import argparse
import json
from pathlib import Path
import sys

from run import CAP, dialogue, digest, inventory, read, validate

SOURCE = "fresh-base-touch.json"
NOTE = "Notebook summary of the earlier reply. Maybe the stones seem different partly because of how a person perceives them."


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("view", "turn", "audit"))
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--visitor", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--message", type=Path)
    args = p.parse_args()
    pins = inventory(args.archive, args.visitor)
    root = args.out
    assert read(root / "INPUTS.json") == pins
    baseline = read(root / SOURCE)["reply"]
    messages = [dict(m) for m in baseline["messages"]]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    messages[2]["content"] = NOTE
    setup = {"source_sha256": digest(Path(__file__)), "raw_record_sha256": digest(root / SOURCE),
             "edited_message_index": 2, "messages": messages, "cap": CAP,
             "reason": "Replace repeated prose in the rendered history with a concise host summary."}
    sys.path.insert(0, str(args.archive.resolve()))
    from tune import load_base, tokenizer_for, write
    tok = tokenizer_for(args.model)
    view_path = root / "note-view.json"
    turn_path = root / "note-follow.json"
    if args.phase == "audit":
        assert read(root / "NOTE_INPUTS.json") == setup
        view = read(view_path)
        assert view["messages"] == messages
        validate(view, tok)
        count = 1
        if turn_path.exists():
            follow = read(turn_path)
            assert follow["messages"][:-1] == dialogue(view)
            validate(follow, tok)
            count += 1
        print(json.dumps({"generations": count, "source": SOURCE}, indent=2))
        return
    if args.phase == "view":
        write(root / "NOTE_INPUTS.json", setup)
        path = view_path
    else:
        assert read(root / "NOTE_INPUTS.json") == setup
        if args.message is None:
            p.error("turn requires --message")
        messages = dialogue(read(view_path)) + [{"role": "user", "content": args.message.read_text().strip()}]
        path = turn_path
    assert all(part["content"] and all(token not in part["content"] for token in tok.all_special_tokens)
               for part in messages)
    assert len(tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)) <= 2048
    if path.exists():
        raise FileExistsError(path)
    import torch
    from eval_model import generate_batch
    torch.set_num_threads(2)
    model = load_base(args.model).eval()
    reply, = generate_batch(model, tok, [messages], 1, CAP)
    validate(reply, tok)
    write(path, reply)
    print(f"{path.name} [{reply['stop']}]\n{reply['text']}", flush=True)


if __name__ == "__main__":
    main()
