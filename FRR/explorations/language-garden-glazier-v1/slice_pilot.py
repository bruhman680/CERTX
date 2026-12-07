"""One matched continuation comparison from the ribbon checkpoint."""
import argparse
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ANCHOR_STUDY = "language-garden-trainable-wander-v1"
ANCHOR_REVISION = "36c91e416ea7516aa85f6e67faf636167566b77e"
ANCHOR_WEIGHTS = "records/updates/update-003/weights.safetensors"
MLP = "model.layers.29.mlp.down_proj.weight"
ATTENTION = "model.layers.29.self_attn.o_proj.weight"
NORM = "model.norm.weight"
ARMS = {"frozen": (), "mlp": (MLP,), "attention": (ATTENTION,), "norm": (NORM,)}
LR = 3e-5
TRAIN = {
    "language-garden-word-river-v1": (117, 122, 125),
    "language-garden-early-garden-v1": (134, 137, 145),
}


def checked(folder, relative, sha, read):
    path = folder / relative
    assert sha(path) == read(folder / "MANIFEST.json")["sha256"][relative]
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--explorations", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    studies, out = args.explorations.resolve(), args.out.resolve()
    source = studies / "language-garden-relevance-pairs-v1"
    sys.path.insert(0, str(source))
    from tune import load_base, read, sha, tokenizer_for
    import torch
    from safetensors.torch import load_file, save_file

    prior = studies / ANCHOR_STUDY
    anchor_path = checked(prior, "records/entry-206.json", sha, read)
    parent = checked(prior, ANCHOR_WEIGHTS, sha, read)
    prior_probe = read(checked(prior, "PROBE.json", sha, read))[0]
    system = read(anchor_path)["reply"]["messages"][0]
    for name in ("BASE_CONTRACT.json", "tune.py", "data.py"):
        checked(source, name, sha, read)
    contract = read(source / "BASE_CONTRACT.json")
    tok = tokenizer_for(args.model)
    torch.set_num_threads(2)
    model = load_base(args.model).eval()
    parameters = dict(model.named_parameters())
    inherited = load_file(str(parent))
    assert set(inherited) == {MLP, NORM}
    with torch.no_grad():
        for name, value in inherited.items():
            parameters[name].copy_(value)
    initial = {name: parameters[name].detach().clone() for name in (MLP, ATTENTION, NORM)}
    corpus = []
    for study, entries in TRAIN.items():
        for entry in entries:
            path = checked(studies / study, f"records/entry-{entry:03d}.json", sha, read)
            corpus.append({"study": study, "entry": entry, "record_sha256": sha(path), "text": read(path)["visitor"]})

    families = read(HERE / "FAMILIES.json")
    assert len(families) == 6 and len({family["name"] for family in families}) == 6
    label_ids = []
    for label in ("A", "B"):
        letter, = tok(label, add_special_tokens=False).input_ids
        label_ids.append(letter)

    def prompt_ids(text):
        messages = [system, {"role": "user", "content": text}]
        return tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)

    ferry = {"name": "ribbon_ferry", "split": "sentinel", "prompt": prior_probe["prompt"],
             "expected": "The ferry has left.", "alternate": "The ferry is still alongside."}

    cases = []
    for family in families:
        actions = [family["action0"], family["action1"]]
        for reverse in (False, True):
            legend = (f"{family['first']} means to {actions[int(reverse)]}. "
                      f"{family['second']} means to {actions[1 - int(reverse)]}.")
            for swap in (False, True):
                choices = actions[::-1] if swap else actions
                prompt = (f"{legend} {family['scene']} What should {family['subject']} do now? "
                          f"Answer A or B.\nA. {choices[0].capitalize()}.\nB. {choices[1].capitalize()}.")
                cases.append({"family": family["name"], "split": family["split"], "reverse": reverse,
                              "swap_options": swap, "prompt": prompt, "correct": "AB"[int(reverse != swap)]})

    def rank(case):
        tokens = torch.tensor([prompt_ids(case["prompt"])], dtype=torch.long)
        with torch.inference_mode():
            logits = model(input_ids=tokens, use_cache=False, logits_to_keep=1).logits[0, -1].float()
        log_a, log_b = logits.log_softmax(dim=-1)[label_ids].tolist()
        margin = (log_a - log_b) * (1 if case["correct"] == "A" else -1)
        return case | {"logp_a": log_a, "logp_b": log_b, "correct_margin": margin, "pass": margin > 0}

    def natural_ferry():
        from transformers import GenerationConfig

        config = GenerationConfig(do_sample=False, max_new_tokens=64,
                                  eos_token_id=tok.eos_token_id, pad_token_id=tok.pad_token_id,
                                  bos_token_id=tok.bos_token_id)
        tokens = torch.tensor([prompt_ids(ferry["prompt"])], dtype=torch.long)
        with torch.inference_mode():
            ids = model.generate(input_ids=tokens, attention_mask=torch.ones_like(tokens), generation_config=config)
        output = ids[0, tokens.shape[-1]:].tolist()
        return {"text": tok.decode(output, skip_special_tokens=True), "token_ids": output}

    out.mkdir(parents=True, exist_ok=True)
    snapshots = out / "candidates"
    snapshots.mkdir(exist_ok=True)
    reports = {}
    for arm, selected in ARMS.items():
        model.requires_grad_(False)
        with torch.no_grad():
            for name, value in initial.items():
                parameters[name].copy_(value)
        losses = []
        if selected:
            trainable = [parameters[name].requires_grad_(True) for name in selected]
            optimizer = torch.optim.AdamW(trainable, lr=LR, weight_decay=0)
            for sample in corpus:
                ids = tok(sample["text"], add_special_tokens=False).input_ids + [tok.eos_token_id]
                assert 2 <= len(ids) <= 256
                batch = torch.tensor([ids], dtype=torch.long)
                optimizer.zero_grad(set_to_none=True)
                loss = model(input_ids=batch, labels=batch, use_cache=False).loss
                assert math.isfinite(loss.item())
                loss.backward()
                norm = torch.nn.utils.clip_grad_norm_(trainable, 1.0, error_if_nonfinite=True)
                optimizer.step()
                losses.append({"entry": sample["entry"], "loss_nats": loss.item(), "gradient_norm": norm.item()})
            model.requires_grad_(False)
        measured = [rank(case) for case in cases]
        passed = {
            split: sorted(family["name"] for family in families if family["split"] == split and
                          all(case["pass"] for case in measured if case["family"] == family["name"]))
            for split in ("selection", "reserve")
        }
        tensor_changes = {
            name: {"l2": (parameters[name] - initial[name]).norm().item(),
                   "relative_l2": (parameters[name] - initial[name]).norm().item() / initial[name].norm().item()}
            for name in selected
        }
        assert all(math.isfinite(change["relative_l2"]) and change["relative_l2"] > 0 for change in tensor_changes.values())
        weights = snapshots / f"{arm}.safetensors"
        if selected:
            keys = set(inherited) | set(selected)
            temporary = weights.with_suffix(".tmp")
            save_file({name: parameters[name].detach().clone() for name in sorted(keys)}, str(temporary))
            temporary.replace(weights)
        reports[arm] = {
            "trainable": list(selected), "count": sum(parameters[name].numel() for name in selected),
            "steps": losses, "tensor_changes": tensor_changes, "cases": measured, "whole_families": passed,
            "ferry": natural_ferry(), "weights_sha256": sha(weights if selected else parent),
        }
        print(f"{arm} {reports[arm]['count']:,} parameters | selection {passed['selection']} | reserve {passed['reserve']}", flush=True)

    frozen = reports["frozen"]["whole_families"]
    promotable = [name for name, info in reports.items()
                  if set(frozen["selection"]) < set(info["whole_families"]["selection"])]
    by_select = sorted(promotable, key=lambda name: (-len(reports[name]["whole_families"]["selection"]), reports[name]["count"]))
    candidate = by_select[0] if by_select else "frozen"
    confirmed = set(frozen["reserve"]).issubset(reports[candidate]["whole_families"]["reserve"])
    selected = candidate if confirmed else "frozen"
    report = {
        "anchor_commit": ANCHOR_REVISION, "anchor": "entry-206", "anchor_sha256": sha(anchor_path),
        "inherited_weights_sha256": sha(parent), "model": contract["model"], "model_revision": contract["revision"],
        "source_hashes": {name: sha(HERE / name) for name in ("slice_pilot.py", "FAMILIES.json")},
        "learning_rate": LR, "gradient_clip": 1.0, "optimizer": "AdamW with zero weight decay",
        "corpus": corpus, "label_token_ids": label_ids,
        "selection_rule": "Require a strict superset of frozen whole families on selection. Prefer the largest such set and then fewer parameters. Confirm that the selected arm preserves the frozen successes on reserve. A tie with frozen keeps the inherited checkpoint. The ferry is an open generation sentinel.",
        "ferry": ferry, "arms": reports, "selection_candidate": candidate, "reserve_confirmed": confirmed,
        "selected": selected,
    }
    draft = out / "PILOT.tmp"
    draft.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    draft.replace(out / "PILOT.json")
    print(f"Selected {selected}", flush=True)


if __name__ == "__main__":
    main()
