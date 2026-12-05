"""Practice paired equality updates on a detached adapter."""
from collections import defaultdict
from pathlib import Path
import random
from time import perf_counter

STEPS = (32, 64, 96)
SEED = 5831
LR = 0.0004


def make_batches(rows):
    contrast = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    route, replay = [], []
    for index, row in enumerate(rows):
        role = row.get("rehearsal_role")
        if role == "route":
            route.append(index)
        elif role == "older":
            replay.append(index)
        else:
            contrast[row["family_id"]][row["clause_order"]][row["kind"]].append(index)
    rng = random.Random(SEED)
    families = sorted(contrast)
    assert STEPS[-1] == 2 * len(families) and len(route) >= STEPS[-1] and len(replay) >= STEPS[-1]
    rng.shuffle(route)
    rng.shuffle(replay)
    phase = {family: i % 2 for i, family in enumerate(families)}
    ticks = 0
    for epoch in range(2):
        rng.shuffle(families)
        for family in families:
            modality = ("visible", "reveal")[phase[family] ^ epoch]
            orders = sorted(contrast[family])
            assert len(orders) == 2
            paired = []
            for order in orders:
                selected = contrast[family][order][modality]
                assert len(selected) == 2
                paired.extend(selected)
            ask_order = contrast[family][orders[phase[family] ^ epoch]]
            assert len(ask_order["ask"]) == len(ask_order["determinate_mask"]) == 1
            indices = paired + ask_order["ask"] + ask_order["determinate_mask"] + [route[ticks], replay[ticks]]
            assert len(indices) == len(set(indices)) == 8
            rng.shuffle(indices)
            ticks += 1
            yield indices, family, modality


def train(out, model_dir, parent, dataset, tune):
    import torch
    from peft import PeftModel

    torch.manual_seed(SEED)
    tok = tune.tokenizer_for(model_dir)
    native = tune.load_base(model_dir)
    model = PeftModel.from_pretrained(native, parent / "adapter", is_trainable=True)
    model.train()
    base_hash = tune.fingerprints(model)
    native.config.use_cache = False
    parameters = [p for name, p in model.named_parameters() if p.requires_grad and "lora_" in name]
    assert len(parameters) == sum(p.requires_grad for p in model.parameters())
    assert parameters
    corpus = tune.examples(tok, dataset["train"])
    optimiser = torch.optim.AdamW(parameters, lr=LR, weight_decay=0)
    started = perf_counter()
    log = []
    for step, (indices, family, modality) in enumerate(make_batches(dataset["train"]), start=1):
        tokens, mask, targets = tune.pack([corpus[i] for i in indices], tok.eos_token_id, "cpu")
        optimiser.zero_grad(set_to_none=True)
        hidden = native.model(input_ids=tokens, attention_mask=mask, use_cache=False).last_hidden_state
        selected = targets[:, 1:] != -100
        logits = native.lm_head(hidden[:, :-1][selected]).float()
        token_losses = torch.nn.functional.cross_entropy(
            logits, targets[:, 1:][selected], reduction="none"
        )
        episode_ids = selected.nonzero(as_tuple=True)[0]
        episode_losses = torch.zeros(len(indices), dtype=token_losses.dtype).scatter_add(
            0, episode_ids, token_losses
        )
        loss = (episode_losses / selected.sum(dim=1)).mean()
        if not torch.isfinite(loss):
            raise ValueError("Nonfinite training loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(parameters, 1.0)
        optimiser.step()
        log.append({"step": step, "indices": indices, "family": family, "modality": modality,
                    "loss": float(loss.detach()), "elapsed_seconds": perf_counter() - started})
        if step == 1 or step % 8 == 0:
            print(f"Step {step}: loss {log[-1]['loss']:.4f}, elapsed {log[-1]['elapsed_seconds']:.0f}s",
                  flush=True)
        if step in STEPS:
            path = out / f"equality-step{step}"
            if path.exists():
                raise FileExistsError(path)
            assert tune.fingerprints(model) == base_hash
            model.peft_config["default"].base_model_name_or_path = tune.read(
                parent / "BASE_CONTRACT.json")["model"]
            model.save_pretrained(path, safe_serialization=True)
            tune.write(path / "TRAINING.json", {
                "step": step, "trainable": sum(p.numel() for p in parameters),
                "adapter_sha256": tune.sha(path / "adapter_model.safetensors"),
                "base_weight_digest": base_hash, "batch": 8, "learning_rate": LR, "seed": SEED,
                "logs": log,
            })
    assert step == STEPS[-1]
