"""Read a fixed narrative in a new notebook visit anchored to a saved entry."""
import argparse
import json
from pathlib import Path
import sys


def message(role, content):
    return {"role": role, "content": content}


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("serve", "audit"))
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--prior", type=Path, required=True)
    parser.add_argument("--anchor-revision", required=True)
    parser.add_argument("--anchor-entry", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--story", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.source.resolve()))
    from tune import load_base, read, sha, tokenizer_for
    from eval_model import generate_batch

    sources = read(args.source / "MANIFEST.json")["sha256"]
    for filename in ("BASE_CONTRACT.json", "tune.py", "data.py", "eval_model.py"):
        assert sha(args.source / filename) == sources[filename]
    contract = read(args.source / "BASE_CONTRACT.json")
    anchor_name = f"entry-{args.anchor_entry:03d}"
    anchor = args.prior / "records" / f"{anchor_name}.json"
    anchor_sha = sha(anchor)
    assert anchor_sha == read(args.prior / "MANIFEST.json")["sha256"][f"records/{anchor_name}.json"]
    last = read(anchor)
    assert last["name"] == anchor_name
    story = args.story.read_text().strip().split("\n\n")
    assert 15 <= len(story) <= 20 and all(part.strip() == part and part for part in story)
    out = args.out
    session_path = out / "SESSION.json"
    session = {
        "anchor_revision": args.anchor_revision, "anchor": anchor_name, "anchor_sha256": anchor_sha,
        "model": contract["model"], "revision": contract["revision"], "adapter": None,
        "context": "new visit with brief narrative bridge to anchor, then full dialogue",
        "decoding": "greedy", "cap": 192, "visit_length": len(story), "story_sha256": sha(args.story),
        "observation_timing": "after the full visit", "runner_sha256": sha(Path(__file__)),
    }
    if not session_path.exists() and args.phase == "serve":
        assert not list(out.glob("entry-*.json"))
        save(session_path, session)
    assert read(session_path) == session
    tokenizer = tokenizer_for(args.model)
    limit = read(args.model / "config.json")["max_position_embeddings"]
    if args.phase == "serve":
        import torch
        torch.set_num_threads(2)
        model = load_base(args.model).eval()
        assert not any(parameter.requires_grad for parameter in model.parameters())
    pending = out / "pending.json"
    parent_sha = anchor_sha
    saved = []
    system = last["reply"]["messages"][0]
    assert system["role"] == "system"
    for part, visitor in enumerate(story, 1):
        number = args.anchor_entry + part
        name = f"entry-{number:03d}"
        path = out / f"{name}.json"
        metadata = {"name": name, "part": part, "parent_sha256": parent_sha, "visitor": visitor}
        if path.exists():
            row = read(path)
        elif args.phase == "audit":
            break
        elif not pending.exists():
            save(pending, metadata)
        else:
            assert read(pending) == metadata
        if pending.exists() and read(pending)["name"] == name:
            assert read(pending) == metadata
        if part == 1:
            messages = [system, message("user", visitor)]
        else:
            previous = last["reply"]
            messages = [*previous["messages"], message("assistant", previous["text"]), message("user", visitor)]
        inputs = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        assert len(inputs) + session["cap"] <= limit
        assert not any(token in visitor for token in tokenizer.all_special_tokens)
        if not path.exists():
            reply, = generate_batch(model, tokenizer, [messages], batch_size=1, max_new_tokens=session["cap"])
            row = metadata | {"reply": reply}
            save(path, row)
            print(f"Saved {name}, part {part} of {len(story)}", flush=True)
        assert all(row[key] == value for key, value in metadata.items())
        reply = row["reply"]
        output = reply["output_token_ids"]
        ended = output[-1] == tokenizer.eos_token_id
        assert reply["messages"] == messages and reply["input_token_ids"] == inputs
        assert 0 < len(output) <= session["cap"] and (ended or len(output) == session["cap"])
        assert tokenizer.eos_token_id not in output[:-1]
        assert reply["stop"] == ("eos" if ended else "token_limit")
        assert reply["text"] == tokenizer.decode(output, skip_special_tokens=True)
        if args.phase == "serve" and pending.exists() and read(pending)["name"] == name:
            pending.unlink()
        saved.append(path)
        last = row
        parent_sha = sha(path)

    assert set(saved) == set(out.glob("entry-*.json"))
    if args.phase == "audit":
        print(json.dumps({"entries": len(saved), "tail": last["name"], "tail_sha256": parent_sha,
                          "pending": pending.exists()}, indent=2))


if __name__ == "__main__":
    main()
