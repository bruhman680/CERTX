"""A detached SFT and evaluation run for small-garden accompaniment."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "language-garden-relevance-pairs-v1"
MODES = ("semantic", "symbolic", "linguistic")
CHECKPOINTS = (24, 48)
CAP = 192
SEED = 7919
LR = 0.0005


def training_rows(tune, system, files):
    rows = []
    for path in files:
        new = tune.read(path)
        assert isinstance(new, list) and new
        for row in new:
            msgs = row["messages"]
            assert msgs and len(msgs) % 2 == 1
            assert all(t["role"] == ("assistant" if i % 2 else "user") and t["content"].strip()
                       for i, t in enumerate(msgs))
            assert row["mode"] in MODES and row["answer"].strip()
            rows.append(row | {"messages": [{"role": "system", "content": system}, *msgs]})
    assert len({row["id"] for row in rows}) == len(rows)
    return rows


def token_pair(tok, row):
    msgs = row["messages"]
    start = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True)
    full = tok.apply_chat_template(
        [*msgs, {"role": "assistant", "content": row["answer"]}],
        tokenize=True, add_generation_prompt=False,
    )
    if full[:len(start)] != start or tok.eos_token_id not in full[len(start):]:
        raise ValueError(f"Target does not align to native turn boundary: {row['id']}")
    until = full.index(tok.eos_token_id, len(start)) + 1
    if until > 512:
        raise ValueError(f"Training dialogue exceeds 512 tokens: {row['id']}")
    return full[:until], len(start)


def balanced_batches(rows):
    rng = random.Random(SEED)
    pools = {mode: [i for i, row in enumerate(rows) if row["mode"] == mode] for mode in MODES}
    remaining = {mode: [] for mode in MODES}
    for _ in range(CHECKPOINTS[-1]):
        batch = []
        for mode, pool in pools.items():
            if len(remaining[mode]) < 2:
                remaining[mode] = pool.copy()
                rng.shuffle(remaining[mode])
            batch.extend([remaining[mode].pop(), remaining[mode].pop()])
        rng.shuffle(batch)
        yield batch


def train(out, model_path, rows, tok, tune, revision):
    import torch
    from peft import LoraConfig, TaskType, get_peft_model

    torch.manual_seed(SEED)
    native = tune.load_base(model_path)
    native.config.use_cache = False
    count = native.config.num_hidden_layers
    model = get_peft_model(native, LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=0.0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "down_proj"],
        layers_to_transform=list(range(count - 16, count)), revision=revision,
    )).train()
    base_before = tune.fingerprints(model)
    params = [p for name, p in model.named_parameters() if "lora_" in name and p.requires_grad]
    assert params and len(params) == sum(p.requires_grad for p in model.parameters())
    optimizer = torch.optim.AdamW(params, lr=LR, weight_decay=0)
    corpus = [token_pair(tok, row) for row in rows]
    log = []
    start = perf_counter()
    for step, indices in enumerate(balanced_batches(rows), start=1):
        x, mask, labels = tune.pack([corpus[i] for i in indices], tok.eos_token_id, "cpu")
        optimizer.zero_grad(set_to_none=True)
        hidden = native.model(input_ids=x, attention_mask=mask, use_cache=False).last_hidden_state
        target = labels[:, 1:] != -100
        logits = native.lm_head(hidden[:, :-1][target]).float()
        token_losses = torch.nn.functional.cross_entropy(logits, labels[:, 1:][target], reduction="none")
        episodes = target.nonzero(as_tuple=True)[0]
        losses = torch.zeros(len(indices), dtype=token_losses.dtype).scatter_add(0, episodes, token_losses)
        loss = (losses / target.sum(dim=1)).mean()
        if not torch.isfinite(loss):
            raise ValueError(f"Nonfinite loss at {step}")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        optimizer.step()
        log.append({"step": step, "examples": [rows[i]["id"] for i in indices],
                    "loss": float(loss.detach()), "seconds": perf_counter() - start})
        if step == 1 or step % 8 == 0:
            print(step, log[-1]["loss"], flush=True)
        if step in CHECKPOINTS:
            assert tune.fingerprints(model) == base_before
            destination = out / f"dialogue-step{step}"
            destination.mkdir(exist_ok=False)
            model.peft_config["default"].base_model_name_or_path = tune.read(SOURCE / "BASE_CONTRACT.json")["model"]
            model.save_pretrained(destination, safe_serialization=True)
            tune.write(destination / "TRAINING.json", {
                "sha256": tune.sha(destination / "adapter_model.safetensors"),
                "base_weight_digest": base_before, "seed": SEED, "lr": LR,
                "trainable": sum(p.numel() for p in params), "step": step, "log": log,
            })


def transcript_metrics(reply, tok):
    answer = reply["text"].strip()
    complete = [t["content"].strip() for t in reply["messages"] if t["role"] == "assistant"]
    return {"eos": reply["stop"] == "eos", "words": len(answer.split()),
            "exact_assistant_echo": bool(answer) and answer in complete,
            "generated_tokens": len(reply["output_token_ids"]),
            "prompt_tokens": len(tok.apply_chat_template(
                reply["messages"], tokenize=True, add_generation_prompt=True
            ))}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("prepare", "train", "dev", "select", "reserve", "visit"))
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--model", type=Path, required=True)
    cli.add_argument("--scores", type=Path)
    cli.add_argument("--messages", type=Path)
    cli.add_argument("--name")
    cli.add_argument("--visit-body", choices=("base", "selected"), default="selected")
    args = cli.parse_args()
    out = args.out
    sys.path.insert(0, str(SOURCE))
    import torch
    from peft import PeftModel
    from data import SYSTEM
    import eval_model as scorer
    import tune

    torch.set_num_threads(2)
    manifest = tune.read(SOURCE / "MANIFEST.json")["sha256"]
    for name in ("BASE_CONTRACT.json", "tune.py", "data.py", "eval_model.py"):
        assert tune.sha(SOURCE / name) == manifest[name], name
    base_pin = tune.read(SOURCE / "BASE_CONTRACT.json")
    tok = tune.tokenizer_for(args.model)
    files = [*(HERE / "data" / f"{mode}.json" for mode in MODES), HERE / "data" / "journal.json"]
    eval_path = HERE / "EVALUATION.json"
    fingerprints = {p.relative_to(HERE).as_posix(): tune.sha(p)
                    for p in [*files, eval_path, HERE / "run.py", HERE / "PROTOCOL.md"]}
    rows = training_rows(tune, SYSTEM, files)
    fixtures = tune.read(eval_path)
    if args.phase == "prepare":
        if out.exists() and any(out.iterdir()):
            raise FileExistsError(out)
        out.mkdir(parents=True, exist_ok=True)
        seen = {t["content"] for row in rows for t in row["messages"] if t["role"] == "user"}
        dev = {row["messages"][-1]["content"] for row in fixtures["dev"]}
        final = {row["messages"][-1]["content"] for row in fixtures["final"]}
        assert not (seen & (dev | final)) and not (dev & final)
        corpus = [token_pair(tok, row) for row in rows]
        tune.write(out / "INPUTS.json", {
            "source_hashes": fingerprints, "counts": dict(Counter(r["mode"] for r in rows)),
            "max_training_tokens": max(len(ids) for ids, _ in corpus),
            "revision": base_pin["revision"], "generation_cap": CAP, "checkpoints": CHECKPOINTS,
        })
        return
    assert tune.read(out / "INPUTS.json")["source_hashes"] == fingerprints
    if args.phase == "train":
        train(out, args.model, rows, tok, tune, base_pin["revision"])
        return

    def adapted(step):
        model = tune.load_base(args.model)
        digest = None
        if step:
            directory = out / f"dialogue-step{step}"
            digest = tune.sha(directory / "adapter_model.safetensors")
            assert digest == tune.read(directory / "TRAINING.json")["sha256"]
            model = PeftModel.from_pretrained(model, directory, is_trainable=False)
        return model.eval(), digest

    def measure(rows, step):
        prompts = [[{"role": "system", "content": SYSTEM}, *row["messages"]] for row in rows]
        model, digest = adapted(step)
        replies = scorer.generate_batch(model, tok, prompts, 4, CAP)
        return {"step": step, "adapter_sha256": digest,
                "records": [{"id": spec["id"], "family": spec.get("family", spec["id"]),
                             "mode": spec["mode"]} | reply | transcript_metrics(reply, tok)
                            for spec, reply in zip(rows, replies, strict=True)]}

    if args.phase == "dev":
        for step in (0, *CHECKPOINTS):
            tune.write(out / f"DEV_{step}.json", measure(fixtures["dev"], step))
        return
    if args.phase == "select":
        if args.scores is None:
            cli.error("select needs --scores")
        ratings = tune.read(args.scores)
        targets = {row["id"] for row in fixtures["dev"]}
        assert {str(s) for s in (0, *CHECKPOINTS)} == set(ratings)
        scalars = {}
        for step in (0, *CHECKPOINTS):
            answers = ratings[str(step)]
            assert set(answers) == targets
            assert all(type(r.get(k)) is bool for r in answers.values() for k in ("grounded", "move"))
            recorded = tune.read(out / f"DEV_{step}.json")
            stats = (sum(r["grounded"] and r["move"] for r in answers.values()),
                     sum(r["grounded"] for r in answers.values()),
                     -sum(r["exact_assistant_echo"] for r in recorded["records"]),
                     -sum(not r["eos"] for r in recorded["records"]))
            scalars[step] = stats
        selected = max(CHECKPOINTS, key=lambda step: (*scalars[step], -step))
        tune.write(out / "SELECTION.json", {
            "selected_step": selected, "scores_sha256": tune.sha(args.scores),
            "adapter_sha256": tune.read(out / f"DEV_{selected}.json")["adapter_sha256"],
            "rank": scalars, "development_gain": scalars[selected] > scalars[0],
        })
        return

    before_training_visit = args.phase == "visit" and args.visit_body == "base"
    selection = None if before_training_visit else tune.read(out / "SELECTION.json")
    step = 0 if before_training_visit else selection["selected_step"]
    if step:
        assert tune.sha(out / f"dialogue-step{step}" / "adapter_model.safetensors") == selection["adapter_sha256"]
    if args.phase == "reserve":
        for candidate in (0, step):
            tune.write(out / f"FINAL_{candidate}.json", measure(fixtures["final"], candidate))
        return
    if args.messages is None or not args.name or not args.name.replace("-", "").isalnum():
        cli.error("visit needs --messages and a simple --name")
    messages = tune.read(args.messages)
    assert messages and len(messages) % 2 == 1
    assert all(t["role"] == ("assistant" if i % 2 else "user") and t["content"].strip()
               for i, t in enumerate(messages))
    assert all(token not in t["content"] for t in messages for token in tok.all_special_tokens)
    turn = measure([{"id": args.name, "mode": "visit", "messages": messages}], step)
    tune.write(out / f"VISIT-{args.name}.json", turn)
    print(turn["records"][0]["text"])


if __name__ == "__main__":
    main()
