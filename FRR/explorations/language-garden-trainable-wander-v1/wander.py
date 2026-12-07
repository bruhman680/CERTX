"""Continue the notebook with sampled replies and small native weight updates."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
ANCHOR_COMMIT = "e79443842164134a4cd143d0b1d6a5a0a966981a"
FIRST = 192
VISIT_LENGTH = 15
CAP = 192
LEARNING_RATE = 3e-5
BASE_SEED = 157330
WEIGHTS = ("model.layers.29.mlp.down_proj.weight", "model.norm.weight")
SETTINGS = {"do_sample": True, "temperature": 0.75, "top_p": 0.9, "top_k": 0}
HISTORICAL_TRAIN_ENTRIES = (148, 151, 163, 164, 170, 182, 186, 189)


def save(path, data):
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    draft.replace(path)


def message(role, content):
    return {"role": role, "content": content}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("serve", "audit"))
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--explorations", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    studies, out = args.explorations.resolve(), args.out.resolve()
    source = studies / "language-garden-relevance-pairs-v1"
    sys.path.insert(0, str(source))
    from tune import load_base, read, sha, tokenizer_for
    from eval_model import generate_batch
    import torch
    from safetensors.torch import load_file, save_file
    from transformers import GenerationConfig

    pins = read(source / "MANIFEST.json")["sha256"]
    for filename in ("BASE_CONTRACT.json", "tune.py", "data.py", "eval_model.py"):
        if sha(source / filename) != pins[filename]:
            raise ValueError(f"Source record changed: {filename}")
    contract = read(source / "BASE_CONTRACT.json")
    anchor_folder = studies / "language-garden-two-dates-v1"
    anchor_path = anchor_folder / "records/entry-191.json"
    anchor_sha = sha(anchor_path)
    assert anchor_sha == read(anchor_folder / "MANIFEST.json")["sha256"]["records/entry-191.json"]
    anchor = read(anchor_path)
    system = anchor["reply"]["messages"][0]
    assert system["role"] == "system"
    out.mkdir(parents=True, exist_ok=True)
    updates = out / "updates"
    updates.mkdir(exist_ok=True)
    pending = out / "pending.json"

    historical = []
    for number in HISTORICAL_TRAIN_ENTRIES:
        name = f"entry-{number:03d}"
        study = ("language-garden-bridge-bell-v1" if number <= 161
                 else "language-garden-market-squares-v1" if number <= 176
                 else "language-garden-two-dates-v1")
        folder = studies / study
        relative = f"records/{name}.json"
        path = folder / relative
        digest = sha(path)
        assert digest == read(folder / "MANIFEST.json")["sha256"][relative]
        historical.append({"entry": name, "sha256": digest, "text": read(path)["visitor"]})

    specification = {
        "anchor": "entry-191", "anchor_commit": ANCHOR_COMMIT, "anchor_sha256": anchor_sha,
        "model": contract["model"], "revision": contract["revision"],
        "base_sha256": contract["asset_sha256"]["model.safetensors"],
        "context": "fresh opening after the saved anchor and unabridged dialogue in this visit",
        "live_settings": SETTINGS, "base_seed": BASE_SEED, "cap": CAP, "visit_length": VISIT_LENGTH,
        "updates_at_live_turns": [0, 5, 10, 15], "learning_rate": LEARNING_RATE,
        "trainable_parameters": list(WEIGHTS), "objective": "causal next token on visitor passages alone",
        "sources": {name: sha(ROOT / name) for name in ("wander.py", "QUEUE.json", "PROBE.json")},
    }
    session_path = out / "SESSION.json"
    if args.phase == "serve" and not session_path.exists():
        assert not any(out.glob("entry-*.json"))
        save(session_path, specification)
    assert read(session_path) == specification
    tok = tokenizer_for(args.model)
    if args.phase == "serve":
        torch.set_num_threads(2)
        model = load_base(args.model).eval()
        chosen = {name: param for name, param in model.named_parameters() if name in WEIGHTS}
        assert set(chosen) == set(WEIGHTS)
        for param in chosen.values():
            param.requires_grad_(True)
        trainable = sum(param.numel() for param in chosen.values())
        print(f"Trainable parameter slice {trainable:,} of {sum(p.numel() for p in model.parameters()):,}", flush=True)

    def sample(messages, number):
        ids = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        assert len(ids) + CAP <= read(args.model / "config.json")["max_position_embeddings"]
        batch = torch.tensor([ids], dtype=torch.long)
        torch.manual_seed(BASE_SEED + number)
        generation = GenerationConfig(
            **SETTINGS, max_new_tokens=CAP, eos_token_id=tok.eos_token_id,
            pad_token_id=tok.pad_token_id, bos_token_id=tok.bos_token_id, use_cache=True,
        )
        with torch.inference_mode():
            result = model.generate(input_ids=batch, attention_mask=torch.ones_like(batch),
                                    generation_config=generation)
        output = result[0, len(ids):].tolist()
        return {"messages": messages, "input_token_ids": ids, "output_token_ids": output,
                "text": tok.decode(output, skip_special_tokens=True),
                "stop": "eos" if output[-1] == tok.eos_token_id else "token_limit"}

    def update(index, corpus, previous_sha):
        commit = updates / f"update-{index:03d}"
        if not commit.exists():
            if args.phase == "audit":
                raise ValueError(f"Missing archive {commit.name}")
            scratch = updates / f".pending-{index:03d}"
            scratch.mkdir(exist_ok=True)
            before = {name: param.detach().clone() for name, param in chosen.items()}
            optimizer = torch.optim.AdamW(chosen.values(), lr=LEARNING_RATE, weight_decay=0)
            losses = []
            for item in corpus:
                ids = tok(item["text"], add_special_tokens=False).input_ids + [tok.eos_token_id]
                assert 2 <= len(ids) <= 256
                tokens = torch.tensor([ids], dtype=torch.long)
                optimizer.zero_grad(set_to_none=True)
                loss = model(input_ids=tokens, labels=tokens, use_cache=False).loss
                assert math.isfinite(loss.item())
                loss.backward()
                norm = torch.nn.utils.clip_grad_norm_(chosen.values(), 1.0, error_if_nonfinite=True)
                optimizer.step()
                losses.append({"entry": item["entry"], "loss_nats": loss.item(), "gradient_norm": norm.item()})
            weights = {name: param.detach().clone() for name, param in chosen.items()}
            changes = {name: (weights[name] - before[name]).norm().item() for name in weights}
            assert all(math.isfinite(delta) and delta > 0 for delta in changes.values())
            save_file(weights, str(scratch / "weights.safetensors"))
            change_record = {
                "update": index, "prior_checkpoint_sha256": previous_sha, "weights_sha256": sha(scratch / "weights.safetensors"),
                "trainable_parameters": trainable, "corpus": corpus, "steps": losses, "l2_change": changes,
            }
            save(scratch / "TRAINING.json", change_record)
            scratch.rename(commit)
            print(f"Saved {commit.name} after {len(corpus)} optimizer steps", flush=True)
        record = read(commit / "TRAINING.json")
        weight_file = commit / "weights.safetensors"
        digest = sha(weight_file)
        assert record["update"] == index and record["prior_checkpoint_sha256"] == previous_sha
        assert record["corpus"] == corpus and record["weights_sha256"] == digest
        values = load_file(str(weight_file))
        assert set(values) == set(WEIGHTS)
        assert all(torch.isfinite(tensor).all() for tensor in values.values())
        assert record["trainable_parameters"] == sum(tensor.numel() for tensor in values.values())
        if args.phase == "serve":
            with torch.no_grad():
                for name, value in values.items():
                    chosen[name].copy_(value)
        return digest

    checkpoint = update(0, historical, specification["base_sha256"])
    previous = anchor_sha
    messages = [system]
    saved_paths = []
    stops = Counter()
    active_corpus = []
    for number in range(FIRST, FIRST + VISIT_LENGTH):
        name = f"entry-{number:03d}"
        path = out / f"{name}.json"
        if path.exists():
            row = read(path)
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
            assert visitor
        metadata = {"name": name, "parent_sha256": previous, "visitor": visitor,
                    "weights_sha256": checkpoint, "seed": BASE_SEED + number}
        if pending.exists() and read(pending)["name"] == name:
            assert read(pending) == metadata
        messages = messages + [message("user", visitor)]
        assert not any(token in visitor for token in tok.all_special_tokens)
        if not path.exists():
            if not pending.exists():
                save(pending, metadata)
            reply = sample(messages, number)
            row = metadata | {"reply": reply}
            save(path, row)
            print(f"{name} [{reply['stop']}]\n{reply['text']}", flush=True)
        assert all(row[key] == value for key, value in metadata.items())
        reply = row["reply"]
        ids = reply["output_token_ids"]
        eos = tok.eos_token_id
        assert reply["messages"] == messages and 0 < len(ids) <= CAP and eos not in ids[:-1]
        assert tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True) == reply["input_token_ids"]
        assert tok.decode(ids, skip_special_tokens=True) == reply["text"]
        assert reply["stop"] == ("eos" if ids[-1] == eos else "token_limit")
        assert ids[-1] == eos or len(ids) == CAP
        if args.phase == "serve" and pending.exists() and read(pending)["name"] == name:
            pending.unlink()
        previous = sha(path)
        messages = messages + [message("assistant", reply["text"])]
        saved_paths.append(path)
        stops[reply["stop"]] += 1
        active_corpus.append({"entry": name, "sha256": previous, "text": visitor})
        if len(active_corpus) == 5:
            checkpoint = update(len(saved_paths) // 5, active_corpus, checkpoint)
            active_corpus = []

    assert set(saved_paths) == set(out.glob("entry-*.json"))
    if args.phase == "serve" and len(saved_paths) == VISIT_LENGTH and not (out / "PROBE.json").exists():
        def compare():
            prompts = read(ROOT / "PROBE.json")
            rendered = [[system, message("user", item["prompt"])] for item in prompts]
            answers = generate_batch(model, tok, rendered, batch_size=3, max_new_tokens=64)
            return [answer["text"] for answer in answers]

        tuned = compare()
        base = load_file(str(args.model / "model.safetensors"))
        with torch.no_grad():
            for name, param in chosen.items():
                param.copy_(base[name])
        original = compare()
        save(out / "PROBE.json", {"mode": "matched greedy spot checks", "checkpoint_sha256": checkpoint,
                                  "rows": [item | {"base": left, "tuned": right} for item, left, right in
                                           zip(read(ROOT / "PROBE.json"), original, tuned, strict=True)]})
        print("Saved three matched greedy spot checks", flush=True)
    if args.phase == "audit":
        if len(saved_paths) == VISIT_LENGTH:
            probe = read(out / "PROBE.json")
            assert probe["checkpoint_sha256"] == checkpoint
            assert [{"prompt": row["prompt"], "readout": row["readout"]} for row in probe["rows"]] == read(ROOT / "PROBE.json")
        print(json.dumps({"entries": len(saved_paths), "tail": saved_paths[-1].stem if saved_paths else "entry-191",
                          "tail_sha256": previous, "weights_sha256": checkpoint, "pending": pending.exists(),
                          "stopping_reasons": stops}, indent=2))


if __name__ == "__main__":
    main()
