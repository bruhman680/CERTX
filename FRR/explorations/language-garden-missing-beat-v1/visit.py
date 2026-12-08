"""Run an adaptive notebook visit or a detached matched mini-visit."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
FIRST = 237
COMMIT = "0a074d9eb9e6beead64570989ec0adc20bf656ef"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("serve", "audit"))
    parser.add_argument("--branch", choices=("main", "inherited", "mlp"), required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--explorations", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    studies, out = args.explorations.resolve(), args.out.resolve()
    source = studies / "language-garden-relevance-pairs-v1"
    prior = studies / "language-garden-rain-jars-v1"
    runtime = studies / "language-garden-trainable-wander-v1"
    sys.path.insert(0, str(source))
    sys.path.insert(0, str(runtime))
    from tune import load_base, read, sha, tokenizer_for
    from wander import CAP, BASE_SEED, SETTINGS, message, save
    def checked(folder, relative, read, sha):
        path = folder / relative
        assert sha(path) == read(folder / "MANIFEST.json")["sha256"][relative]
        return path
    from safetensors.torch import load_file
    import torch
    from transformers import GenerationConfig

    for filename in ("tune.py", "BASE_CONTRACT.json", "data.py"):
        checked(source, filename, read, sha)
    checked(runtime, "wander.py", read, sha)
    anchor_path = checked(prior, "records/entry-236.json", read, sha)
    system = read(anchor_path)["reply"]["messages"][0]
    assert system["role"] == "system"
    branch = args.branch
    if branch == "mlp":
        weight_study = "language-garden-glazier-v1"
        weight_relative = "records/candidates/mlp.safetensors"
    else:
        weight_study = "language-garden-trainable-wander-v1"
        weight_relative = "records/updates/update-003/weights.safetensors"
    weights_path = checked(studies / weight_study, weight_relative, read, sha)
    weights_sha = sha(weights_path)
    story_file = HERE / "SIDE_STORY.txt"
    story = None if branch == "main" else story_file.read_text().strip().split("\n\n")
    assert story is None or (len(story) == 8 and all(part.strip() == part and part for part in story))
    count = len(story) if story else 18
    session = {
        "title": "The dance with a missing beat" if story is None else "The lantern between two bells",
        "branch": branch, "anchor": "entry-236", "anchor_sha256": sha(anchor_path),
        "anchor_commit": COMMIT, "model_revision": read(source / "BASE_CONTRACT.json")["revision"],
        "checkpoint": f"explorations/{weight_study}/{weight_relative}", "weights_sha256": weights_sha,
        "length": count, "cap": CAP, "sampling": SETTINGS, "seed_base": BASE_SEED,
        "context": "fresh story opening and complete current visit dialogue",
        "runner_sha256": sha(Path(__file__)), "story_sha256": None if story is None else sha(story_file),
    }
    session_path = out / "SESSION.json"
    if args.phase == "serve" and not session_path.exists():
        assert not list(out.glob("entry-*.json"))
        save(session_path, session)
    assert read(session_path) == session
    tok = tokenizer_for(args.model)
    limit = read(args.model / "config.json")["max_position_embeddings"]
    if args.phase == "serve":
        torch.set_num_threads(1)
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
        print(f"{branch} visit using weights {weights_sha[:12]}", flush=True)

    messages = [system]
    pending = out / "pending.json"
    previous = session["anchor_sha256"]
    stops = Counter()
    saved = []
    for number in range(FIRST, FIRST + count):
        name = f"entry-{number:03d}"
        target = out / f"{name}.json"
        if target.exists():
            row = read(target)
            visitor = row["visitor"]
        elif args.phase == "audit":
            break
        elif pending.exists():
            visitor = read(pending)["visitor"]
        elif story is not None:
            visitor = story[number - FIRST]
        else:
            print(f"READY {name}", flush=True)
            line = sys.stdin.readline()
            if not line:
                break
            visitor = json.loads(line)["visitor"].strip()
        assert visitor and not any(token in visitor for token in tok.all_special_tokens)
        if story is not None:
            assert visitor == story[number - FIRST]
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
            if story is None:
                print(f"{name} [{reply['stop']}]\n{reply['text']}", flush=True)
            else:
                print(f"{branch} saved turn {number - FIRST + 1} of {count}", flush=True)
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
        print(json.dumps({"entries": len(saved), "tail": saved[-1].stem if saved else "entry-236",
                          "tail_sha256": previous, "weights_sha256": weights_sha, "branch": branch,
                          "pending": pending.exists(), "stopping_reasons": stops}, indent=2))


if __name__ == "__main__":
    main()
