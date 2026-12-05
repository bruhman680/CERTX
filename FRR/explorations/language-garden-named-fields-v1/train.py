"""Train one equality adapter with equal amounts of crossed practice and rehearsal."""
from collections import Counter, defaultdict
import random
from time import perf_counter

STEPS = (24, 48, 72)
SEED = 9247
LR = 0.00035


def batches(rows):
    all_layouts = defaultdict(lambda: defaultdict(list))
    rehearsal = defaultdict(list)
    for index, row in enumerate(rows):
        if "rehearsal_role" in row:
            rehearsal[row["rehearsal_role"]].append(index)
        elif row["kind"] in ("visible", "reveal"):
            all_layouts[row["family_id"]][(row["kind"], row["branch_index"])].append(index)
    rng = random.Random(SEED)
    families = sorted(all_layouts)
    assert len(families) * 2 == STEPS[-1]
    assert set(rehearsal) == {"route", "repeat"}
    assert all(len(pool) >= 2 for pool in rehearsal.values())
    # Fix the four starting modality/value combinations independently of family position.
    start = [n % 4 for n in range(len(families))]
    rng.shuffle(start)
    phase = dict(zip(families, start, strict=True))
    for epoch in range(2):
        rng.shuffle(families)
        for family in families:
            choice = phase[family] ^ (3 if epoch else 0)
            kind = ("visible", "reveal")[choice // 2]
            branch = choice % 2
            crossed = all_layouts[family][(kind, branch)]
            assert len(crossed) == 4
            assert len({(rows[i]["named_variant"], rows[i]["clause_order"]) for i in crossed}) == 4
            assert sorted(Counter(rows[i]["answer"] for i in crossed).values()) == [2, 2]
            indices = crossed + rng.sample(rehearsal["route"], 2) + rng.sample(rehearsal["repeat"], 2)
            rng.shuffle(indices)
            yield indices, family, kind, branch


def fit(out, model_dir, parent, rows, tune):
    import torch
    from peft import PeftModel

    torch.manual_seed(SEED)
    tok = tune.tokenizer_for(model_dir)
    native = tune.load_base(model_dir)
    model = PeftModel.from_pretrained(native, parent / "adapter", is_trainable=True).train()
    base_before = tune.fingerprints(model)
    native.config.use_cache = False
    parameters = [p for name, p in model.named_parameters() if p.requires_grad and "lora_" in name]
    assert parameters and len(parameters) == sum(p.requires_grad for p in model.parameters())
    tokenized = tune.examples(tok, rows)
    optimizer = torch.optim.AdamW(parameters, lr=LR, weight_decay=0)
    started = perf_counter()
    history = []
    for step, (indices, family, kind, branch) in enumerate(batches(rows), start=1):
        tokens, mask, target = tune.pack([tokenized[n] for n in indices], tok.eos_token_id, "cpu")
        optimizer.zero_grad(set_to_none=True)
        hidden = native.model(input_ids=tokens, attention_mask=mask, use_cache=False).last_hidden_state
        supervised = target[:, 1:] != -100
        logits = native.lm_head(hidden[:, :-1][supervised]).float()
        token_loss = torch.nn.functional.cross_entropy(logits, target[:, 1:][supervised], reduction="none")
        episode = supervised.nonzero(as_tuple=True)[0]
        totals = torch.zeros(len(indices), dtype=token_loss.dtype).scatter_add(0, episode, token_loss)
        loss = (totals / supervised.sum(dim=1)).mean()
        if not torch.isfinite(loss):
            raise ValueError("Nonfinite training loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(parameters, 1.0)
        optimizer.step()
        elapsed = perf_counter() - started
        history.append({"step": step, "family": family, "kind": kind, "branch": branch,
                        "indices": indices, "loss": float(loss.detach()), "seconds": elapsed})
        if step == 1 or step % 6 == 0:
            print(f"Step {step} loss {history[-1]['loss']:.4f} elapsed {elapsed:.0f}s", flush=True)
        if step in STEPS:
            assert tune.fingerprints(model) == base_before
            dest = out / f"named-step{step}"
            if dest.exists():
                raise FileExistsError(dest)
            model.peft_config["default"].base_model_name_or_path = tune.read(
                parent / "BASE_CONTRACT.json")["model"]
            model.save_pretrained(dest, safe_serialization=True)
            tune.write(dest / "TRAINING.json", {
                "step": step, "seed": SEED, "lr": LR, "batch": 8, "trainable": sum(p.numel() for p in parameters),
                "base_weight_digest": base_before,
                "adapter_sha256": tune.sha(dest / "adapter_model.safetensors"), "history": history,
            })
    assert step == STEPS[-1]
