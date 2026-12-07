"""Co-narrate the glazier visit with the checkpoint selected by the slice pilot."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
FIRST = 207
COUNT = 15


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("serve", "audit"))
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--explorations", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    studies, out = args.explorations.resolve(), args.out.resolve()
    source = studies / "language-garden-relevance-pairs-v1"
    prior = studies / "language-garden-trainable-wander-v1"
    sys.path.insert(0, str(source))
    sys.path.insert(0, str(prior))
    from tune import load_base, read, sha, tokenizer_for
    from wander import CAP, BASE_SEED, SETTINGS, message, save
    from slice_pilot import ANCHOR_WEIGHTS, checked
    from safetensors.torch import load_file
    import torch
    from transformers import GenerationConfig

    for filename in ("tune.py", "BASE_CONTRACT.json", "data.py"):
        checked(source, filename, sha, read)
    checked(prior, "wander.py", sha, read)
    anchor_path = checked(prior, "records/entry-206.json", sha, read)
    parent_path = checked(prior, ANCHOR_WEIGHTS, sha, read)
    system = read(anchor_path)["reply"]["messages"][0]
    assert system["role"] == "system"
    pilot_path = out / "PILOT.json"
    pilot = read(pilot_path)
    assert pilot["anchor_sha256"] == sha(anchor_path) and pilot["inherited_weights_sha256"] == sha(parent_path)
    assert all(sha(HERE / name) == expected for name, expected in pilot["source_hashes"].items())
    picked = pilot["selected"]
    weights_path = parent_path if picked == "frozen" else out / "candidates" / f"{picked}.safetensors"
    weights_sha = sha(weights_path)
    assert weights_sha == pilot["arms"][picked]["weights_sha256"]
    session = {
        "title": "The glazier’s window", "anchor": "entry-206", "anchor_sha256": sha(anchor_path),
        "anchor_commit": pilot["anchor_commit"], "model_revision": pilot["model_revision"],
        "pilot_sha256": sha(pilot_path), "selected_arm": picked, "weights_sha256": weights_sha,
        "length": COUNT, "cap": CAP, "sampling": SETTINGS, "seed_base": BASE_SEED,
        "context": "fresh story opening and complete current visit dialogue", "runner_sha256": sha(Path(__file__)),
    }
    session_path = out / "SESSION.json"
    if args.phase == "serve" and not session_path.exists():
        assert not list(out.glob("entry-*.json"))
        save(session_path, session)
    assert read(session_path) == session
    tok = tokenizer_for(args.model)
    limit = read(args.model / "config.json")["max_position_embeddings"]
    if args.phase == "serve":
        torch.set_num_threads(2)
        model = load_base(args.model).eval()
        values = load_file(str(weights_path))
        parameters = dict(model.named_parameters())
        with torch.no_grad():
            for name, tensor in values.items():
                assert parameters[name].shape == tensor.shape and torch.isfinite(tensor).all()
                parameters[name].copy_(tensor)
        assert not any(p.requires_grad for p in parameters.values())
        generation = GenerationConfig(
            **SETTINGS, max_new_tokens=CAP, eos_token_id=tok.eos_token_id,
            pad_token_id=tok.pad_token_id, bos_token_id=tok.bos_token_id, use_cache=True,
        )
        print(f"Glazier visit using {picked} weights {weights_sha[:12]}", flush=True)

    messages = [system]
    pending = out / "pending.json"
    previous = session["anchor_sha256"]
    stops = Counter()
    saved = []
    for number in range(FIRST, FIRST + COUNT):
        name = f"entry-{number:03d}"
        target = out / f"{name}.json"
        if target.exists():
            row = read(target)
            visitor = row["visitor"]
        elif args.phase == "audit":
            break
        elif pending.exists():
            visitor = read(pending)["visitor"]
        else:
            print(f"READY {name}", flush=True)
            line = sys.stdin.readline()
            if not line:
                break
            visitor = json.loads(line)["visitor"].strip()
        assert visitor and not any(token in visitor for token in tok.all_special_tokens)
        metadata = {"name": name, "visitor": visitor, "parent_sha256": previous,
                    "weights_sha256": weights_sha, "seed": BASE_SEED + number}
        if pending.exists() and read(pending)["name"] == name:
            assert read(pending) == metadata
        messages = messages + [message("user", visitor)]
        ids = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        assert len(ids) + CAP <= limit
        if not target.exists():
            if not pending.exists():
                save(pending, metadata)
            torch.manual_seed(metadata["seed"])
            batch = torch.tensor([ids], dtype=torch.long)
            with torch.inference_mode():
                result = model.generate(input_ids=batch, attention_mask=torch.ones_like(batch),
                                        generation_config=generation)
            output = result[0, len(ids):].tolist()
            reply = {"messages": messages, "input_token_ids": ids, "output_token_ids": output,
                     "text": tok.decode(output, skip_special_tokens=True),
                     "stop": "eos" if output[-1] == tok.eos_token_id else "token_limit"}
            row = metadata | {"reply": reply}
            save(target, row)
            print(f"{name} [{reply['stop']}]\n{reply['text']}", flush=True)
        assert all(row[key] == value for key, value in metadata.items())
        reply = row["reply"]
        generated = reply["output_token_ids"]
        assert reply["input_token_ids"] == ids and reply["messages"] == messages
        assert 0 < len(generated) <= CAP and tok.eos_token_id not in generated[:-1]
        ended = generated[-1] == tok.eos_token_id
        assert ended or len(generated) == CAP
        assert reply["stop"] == ("eos" if ended else "token_limit")
        assert reply["text"] == tok.decode(generated, skip_special_tokens=True)
        if args.phase == "serve" and pending.exists() and read(pending)["name"] == name:
            pending.unlink()
        messages = messages + [message("assistant", reply["text"])]
        previous = sha(target)
        saved.append(target)
        stops[reply["stop"]] += 1
    assert set(saved) == set(out.glob("entry-*.json"))
    if args.phase == "audit":
        print(json.dumps({"entries": len(saved), "tail": saved[-1].stem if saved else "entry-206",
                          "tail_sha256": previous, "weights_sha256": weights_sha, "selected_arm": picked,
                          "pending": pending.exists(), "stopping_reasons": stops}, indent=2))


if __name__ == "__main__":
    main()
