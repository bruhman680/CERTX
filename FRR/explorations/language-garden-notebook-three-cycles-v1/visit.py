"""Run three calibrated notebook forks with real visitor turns."""
import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ANCHOR_COMMIT = "4a6afacde46da8b2d2118fac2b9a65e3fe286dba"
ANCHOR = "entry-026"
FIRST = 27
CYCLES = 3
LIVE_PER_CYCLE = 3
CAP = 192
INPUT_LIMIT = 4096


def turn(role, content):
    return {"role": role, "content": content}


def carried(reply):
    return [*reply["messages"], turn("assistant", reply["text"])]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("prepare", "serve", "audit"))
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--source", type=Path, default=HERE.parent / "language-garden-relevance-pairs-v1")
    p.add_argument("--prior", type=Path, default=HERE.parent / "language-garden-notebook-views-v1")
    args = p.parse_args()
    source, prior, out = args.source.resolve(), args.prior.resolve(), args.out
    sys.path.insert(0, str(source))
    from tune import load_base, read, sha, tokenizer_for, write

    for filename in ("BASE_CONTRACT.json", "tune.py", "data.py", "eval_model.py"):
        assert sha(source / filename) == read(source / "MANIFEST.json")["sha256"][filename]
    anchor_path = prior / "records" / f"{ANCHOR}.json"
    anchor = read(anchor_path)
    anchor_sha = sha(anchor_path)
    assert anchor_sha == read(prior / "MANIFEST.json")["sha256"][f"records/{ANCHOR}.json"]
    contract = read(source / "BASE_CONTRACT.json")
    setup = {
        "anchor_commit": ANCHOR_COMMIT, "anchor": ANCHOR, "anchor_sha256": anchor_sha,
        "model": contract["model"], "revision": contract["revision"], "adapter": None,
        "decoder": "greedy", "cap": CAP, "input_limit": INPUT_LIMIT, "cycles": CYCLES,
        "live_per_cycle": LIVE_PER_CYCLE, "first": FIRST,
        "sources": {name: sha(HERE / name) for name in ("visit.py", "PROTOCOL.md")},
    }
    if args.phase == "prepare":
        out.mkdir(parents=True, exist_ok=True)
        write(out / "SESSION.json", setup)
        return
    assert read(out / "SESSION.json") == setup
    tokenizer = tokenizer_for(args.model)
    pending = out / "pending.json"

    def inputs(messages):
        assert all(token not in m["content"] for token in tokenizer.all_special_tokens for m in messages)
        tokens = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        assert len(tokens) <= INPUT_LIMIT
        return tokens

    def validate(reply, expected):
        assert reply["messages"] == expected and reply["input_token_ids"] == inputs(expected)
        tokens = reply["output_token_ids"]
        assert 0 < len(tokens) <= CAP
        assert tokenizer.eos_token_id not in tokens[:-1]
        assert tokenizer.decode(tokens, skip_special_tokens=True) == reply["text"]
        ended = tokens[-1] == tokenizer.eos_token_id
        assert reply["stop"] == ("eos" if ended else "token_limit")
        assert ended or len(tokens) == CAP

    if args.phase == "serve":
        import torch
        from eval_model import generate_batch
        torch.set_num_threads(2)
        model = load_base(args.model).eval()
        assert not any(weight.requires_grad for weight in model.parameters())

    def path_for(name):
        assert re.fullmatch(r"(reference|entry)-[0-9]{3}", name)
        return out / f"{name}.json"

    def visit(name, cycle, view, parent_sha, visitor, expected):
        path = path_for(name)
        saved_parameters = {"name": name, "cycle": cycle, "view": view,
                            "parent_sha256": parent_sha, "visitor": visitor}
        if not path.exists():
            if args.phase == "audit":
                return None
            assert len(inputs(expected)) <= INPUT_LIMIT
            reply, = generate_batch(model, tokenizer, [expected], batch_size=1, max_new_tokens=CAP)
            validate(reply, expected)
            write(path, saved_parameters | {"reply": reply})
            print(f"{name} [{reply['stop']}, {len(reply['input_token_ids'])} input tokens]", flush=True)
            print(reply["text"], flush=True)
        rec = read(path)
        assert all(rec[key] == value for key, value in saved_parameters.items())
        validate(rec["reply"], expected)
        return rec

    def choose():
        line = sys.stdin.readline()
        data = json.loads(line) if line else {"pause": True}
        return None if data.get("pause") else data

    def source_path(source_name):
        assert re.fullmatch(r"entry-[0-9]{3}", source_name)
        number = int(source_name.split("-")[1])
        if 21 <= number < FIRST:
            relative = f"records/{source_name}.json"
            path = prior / relative
            assert sha(path) == read(prior / "MANIFEST.json")["sha256"][relative]
            return path
        assert FIRST <= number < FIRST + CYCLES * LIVE_PER_CYCLE
        return path_for(source_name)

    last = anchor
    tail_sha = anchor_sha
    receipts = []
    generated = []
    for cycle in range(1, CYCLES + 1):
        number = FIRST + (cycle - 1) * LIVE_PER_CYCLE
        starter = out / f"cycle-{cycle:02d}.json"
        if not starter.exists():
            if args.phase == "audit":
                break
            print(f"READY cycle {cycle:02d} for entry {number:03d}", flush=True)
            packet = choose()
            if packet is None:
                break
            note, excerpt, visitor = (packet[key].strip() for key in ("note", "excerpt", "visitor"))
            assert note and excerpt and visitor
            name = packet["excerpt_source"]
            cited = source_path(name)
            assert int(name.split("-")[1]) < number
            assert excerpt in read(cited)["reply"]["text"]
            write(starter, {"cycle": cycle, "name": f"entry-{number:03d}", "parent_sha256": tail_sha,
                            "note": note, "note_author": "visitor", "excerpt": excerpt,
                            "excerpt_source": name, "excerpt_source_sha256": sha(cited), "visitor": visitor})
        spec = read(starter)
        assert spec["cycle"] == cycle and spec["parent_sha256"] == tail_sha
        assert spec["name"] == f"entry-{number:03d}" and spec["note_author"] == "visitor"
        cited = source_path(spec["excerpt_source"])
        assert int(spec["excerpt_source"].split("-")[1]) < number
        assert spec["excerpt_source_sha256"] == sha(cited)
        assert spec["excerpt"] in read(cited)["reply"]["text"]
        visitor = spec["visitor"]
        question = turn("user", visitor)
        ref_expected = carried(last["reply"]) + [question]
        note_expected = [anchor["reply"]["messages"][0], turn("user", spec["note"]),
                         turn("assistant", spec["excerpt"]), question]
        ref_name = f"reference-{number:03d}"
        ref = visit(ref_name, cycle, "carried", tail_sha, visitor, ref_expected)
        if ref is None:
            break
        generated.append(ref_name)
        name = f"entry-{number:03d}"
        current = visit(name, cycle, "notebook", tail_sha, visitor, note_expected)
        if current is None:
            break
        generated.append(name)
        note = current["reply"]
        receipt = {
            "cycle": cycle, "shared_visitor": visitor,
            "ref_input": len(ref["reply"]["input_token_ids"]), "note_input": len(note["input_token_ids"]),
            "same_reply": ref["reply"]["output_token_ids"] == note["output_token_ids"],
            "live_turns": 1,
        }
        receipts.append(receipt)
        last, tail_sha = current, sha(path_for(name))
        for follow in range(1, LIVE_PER_CYCLE):
            name = f"entry-{number + follow:03d}"
            path = path_for(name)
            if path.exists():
                visitor = read(path)["visitor"]
            elif args.phase == "audit":
                break
            else:
                if not pending.exists():
                    print(f"READY {name}", flush=True)
                    packet = choose()
                    if packet is None:
                        return
                    visitor = packet["visitor"].strip()
                    assert visitor
                    inputs(carried(last["reply"]) + [turn("user", visitor)])
                    write(pending, {"name": name, "parent_sha256": tail_sha, "visitor": visitor})
                draft = read(pending)
                assert draft["name"] == name and draft["parent_sha256"] == tail_sha
                visitor = draft["visitor"]
            expected = carried(last["reply"]) + [turn("user", visitor)]
            row = visit(name, cycle, "notebook", tail_sha, visitor, expected)
            last, tail_sha = row, sha(path)
            if args.phase == "serve" and pending.exists() and read(pending)["name"] == name:
                draft = read(pending)
                assert all(row[key] == value for key, value in draft.items())
                pending.unlink()
            generated.append(name)
            receipt["live_turns"] += 1
        if receipt["live_turns"] != LIVE_PER_CYCLE:
            break
    if args.phase == "audit":
        assert {path_for(name) for name in generated} == set(out.glob("entry-*.json")) | set(out.glob("reference-*.json"))
        print(json.dumps({"cycles": receipts, "generations": len(generated), "tail": last["name"],
                          "tail_sha256": tail_sha, "pending": pending.exists()}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
