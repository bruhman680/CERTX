"""Run three adaptive story visits with the pinned small garden."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys


STORIES = (
    ("The thread that crossed the wall", "The green thread has grown overnight and now leans toward the wall. Tavi finds one end in the pot and the other resting beside the open doorway, as if the plant has drawn a line between two kinds of light."),
    ("The cup that held a question", "Tavi brings the old bowl and the small cup to the garden table. The cup is empty, but when she turns it over, the word ‘beside’ appears beneath its rim. She asks what a vessel keeps after it has been emptied."),
    ("The path that returned", "After rain, the path beyond the door seems to curve back toward the wall. The bright stone is gone, and a new pale stone rests near the threshold. Tavi asks whether returning is a kind of arrival."),
)
FIRST = 375
PER_STORY = 15
CAP = 192
COMMIT = "1297fa9b2bcd7665d9ddf0fc5c316ab575eabdef"


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def sha(path):
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def message(role, content):
    return {"role": role, "content": content}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("serve", "audit"))
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--explorations", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    studies = args.explorations.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    source = studies / "language-garden-relevance-pairs-v1"
    prior = studies / "language-garden-three-stories-v1"
    runtime = studies / "language-garden-trainable-wander-v1"
    sys.path.insert(0, str(source))
    sys.path.insert(0, str(runtime))
    from tune import load_base, read as source_read, sha as source_sha, tokenizer_for
    from wander import BASE_SEED, SETTINGS, message as wander_message, save as wander_save
    from safetensors.torch import load_file
    import torch
    from transformers import GenerationConfig

    anchor_path = prior / "records/entry-374.json"
    anchor = source_read(anchor_path)
    weight_relative = "records/updates/update-003/weights.safetensors"
    weights_path = runtime / weight_relative
    weights_sha = source_sha(weights_path)
    session = {
        "title": "Three story visit",
        "anchor": "entry-374",
        "anchor_sha256": source_sha(anchor_path),
        "anchor_commit": COMMIT,
        "stories": [title for title, _ in STORIES],
        "first_entry": FIRST,
        "entries_per_story": PER_STORY,
        "total_entries": len(STORIES) * PER_STORY,
        "checkpoint": f"explorations/{runtime.name}/{weight_relative}",
        "weights_sha256": weights_sha,
        "cap": CAP,
        "sampling": SETTINGS,
        "seed_base": BASE_SEED,
        "context": "three fresh narrative arcs with adaptive visitor turns",
    }
    session_path = out / "SESSION.json"
    if args.phase == "serve" and not session_path.exists():
        if list(out.glob("entry-*.json")):
            raise RuntimeError("output contains entries without a session")
        wander_save(session_path, session)
    if source_read(session_path) != session:
        raise RuntimeError("session metadata does not match this runner")

    tok = tokenizer_for(args.model)
    limit = source_read(args.model / "config.json")["max_position_embeddings"]
    if args.phase == "serve":
        torch.set_num_threads(2)
        model = load_base(args.model).eval()
        values = load_file(str(weights_path))
        parameters = dict(model.named_parameters())
        with torch.no_grad():
            for name, tensor in values.items():
                if parameters[name].shape != tensor.shape or not torch.isfinite(tensor).all():
                    raise RuntimeError(f"invalid checkpoint tensor {name}")
                parameters[name].copy_(tensor)
        if any(p.requires_grad for p in parameters.values()):
            raise RuntimeError("serving model has trainable parameters")
        generation = GenerationConfig(
            **SETTINGS, max_new_tokens=CAP, eos_token_id=tok.eos_token_id,
            pad_token_id=tok.pad_token_id, bos_token_id=tok.bos_token_id, use_cache=True,
        )
        print(f"Three-story visit using weights {weights_sha[:12]}", flush=True)

    pending = out / "pending.json"
    previous = source_sha(anchor_path)
    stops = Counter()
    saved = []
    for story_index, (title, opening) in enumerate(STORIES):
        messages = [anchor["reply"]["messages"][0]]
        for offset in range(PER_STORY):
            number = FIRST + story_index * PER_STORY + offset
            name = f"entry-{number:03d}"
            target = out / f"{name}.json"
            if target.exists():
                row = source_read(target)
                visitor = row["visitor"]
            elif args.phase == "audit":
                raise RuntimeError(f"missing {name} during audit")
            elif pending.exists():
                metadata = source_read(pending)
                if metadata["name"] != name:
                    raise RuntimeError("pending entry does not match requested entry")
                visitor = metadata["visitor"]
            else:
                if offset == 0:
                    visitor = opening
                else:
                    print(f"READY {name} [{title}]", flush=True)
                    line = sys.stdin.readline()
                    if not line:
                        raise RuntimeError("input ended before the three stories finished")
                    visitor = json.loads(line)["visitor"].strip()
            if not visitor or any(token in visitor for token in tok.all_special_tokens):
                raise RuntimeError(f"invalid visitor text for {name}")
            metadata = {
                "name": name, "story_index": story_index + 1, "story_title": title,
                "visitor": visitor, "parent_sha256": previous,
                "weights_sha256": weights_sha, "seed": BASE_SEED + number,
            }
            if pending.exists():
                if source_read(pending) != metadata:
                    raise RuntimeError("pending metadata mismatch")
            messages = messages + [message("user", visitor)]
            ids = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
            if len(ids) + CAP > limit:
                raise RuntimeError(f"context limit reached at {name}")
            if not target.exists():
                if not pending.exists():
                    save(pending, metadata)
                torch.manual_seed(metadata["seed"])
                batch = torch.tensor([ids], dtype=torch.long)
                with torch.inference_mode():
                    result = model.generate(input_ids=batch, attention_mask=torch.ones_like(batch), generation_config=generation)
                output = result[0, len(ids):].tolist()
                ended = bool(output and output[-1] == tok.eos_token_id)
                reply = {
                    "messages": messages, "input_token_ids": ids, "output_token_ids": output,
                    "text": tok.decode(output, skip_special_tokens=True),
                    "stop": "eos" if ended else "token_limit",
                }
                row = metadata | {"reply": reply}
                save(target, row)
                print(f"{name} [{reply['stop']}]\n{reply['text']}", flush=True)
            if pending.exists() and source_read(pending).get("name") == name and target.exists():
                pending.unlink()
            row = source_read(target)
            if any(row.get(key) != value for key, value in metadata.items()):
                raise RuntimeError(f"metadata changed for {name}")
            reply = row["reply"]
            generated = reply["output_token_ids"]
            if not generated or len(generated) > CAP or reply["input_token_ids"] != ids or reply["messages"] != messages:
                raise RuntimeError(f"reply integrity failed for {name}")
            ended = generated[-1] == tok.eos_token_id
            if ended and reply["stop"] != "eos":
                raise RuntimeError(f"stop reason failed for {name}")
            if not ended and (len(generated) != CAP or reply["stop"] != "token_limit"):
                raise RuntimeError(f"output cap invariant failed for {name}")
            messages = messages + [message("assistant", reply["text"])]
            previous = source_sha(target)
            saved.append(target)
            stops[reply["stop"]] += 1
    audit = {
        "entries": len(saved), "tail": saved[-1].stem, "tail_sha256": previous,
        "weights_sha256": weights_sha, "pending": pending.exists(),
        "stopping_reasons": dict(stops), "stories": len(STORIES),
    }
    save(out / "AUDIT.json", audit)
    if args.phase == "audit":
        print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
