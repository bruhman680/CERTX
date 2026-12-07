"""Trace the prior checkpoint and all saved weight slices on fresh action pairs."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
ARM_NAMES = ("frozen", "mlp", "attention", "norm")
PRIOR = "language-garden-glazier-v1"
INHERITED = "language-garden-trainable-wander-v1"
COMMIT = "ff16a47bf45a56b5a1a8270c34ca5f852ae776b1"


def checked(study, relative, read, sha):
    path = study / relative
    assert sha(path) == read(study / "MANIFEST.json")["sha256"][relative]
    return path


def checkpoint(studies, arm, read, sha):
    if arm == "frozen":
        return checked(studies / INHERITED, "records/updates/update-003/weights.safetensors", read, sha)
    return checked(studies / PRIOR, f"records/candidates/{arm}.safetensors", read, sha)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--explorations", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    studies, out = args.explorations, args.out
    source = studies / "language-garden-relevance-pairs-v1"
    sys.path.insert(0, str(source))
    from tune import load_base, read, sha, tokenizer_for
    from eval_model import generate_batch
    from safetensors.torch import load_file
    import torch

    for name in ("BASE_CONTRACT.json", "data.py", "tune.py", "eval_model.py"):
        checked(source, name, read, sha)
    prior = studies / PRIOR
    pilot_path = checked(prior, "records/PILOT.json", read, sha)
    pilot = read(pilot_path)
    anchor_path = checked(prior, "records/entry-221.json", read, sha)
    system = read(anchor_path)["reply"]["messages"][0]
    assert system["role"] == "system"
    tok = tokenizer_for(args.model)
    torch.set_num_threads(2)
    model = load_base(args.model).eval()
    params = dict(model.named_parameters())
    keys = {name for arm in pilot["arms"].values() for name in arm["trainable"]}
    base = {k: params[k].detach().clone() for k in keys}

    def make_case(family, reverse, order_flip, competing):
        actions = family["actions"]
        index = int(reverse)
        seen, other = family["seen"].capitalize(), family["other"].capitalize()
        rule = [f"{seen} means to {actions[index]}.", f"{other} means to {actions[1 - index]}."]
        if order_flip:
            rule.reverse()
        current = f"At {family['place']}, people follow this convention. " + " ".join(rule)
        past = f"At {family['elsewhere']}, {family['seen']} meant to {actions[1 - index]}. "
        intro = past if competing else ""
        prompt = f"{intro}{current} {family['scene']} What should {family['person']} do now?"
        messages = [system, {"role": "user", "content": prompt}]
        expected = [f"{family['person']} should {action}." for action in actions]
        return {"name": family["name"], "reverse": reverse, "order_flip": order_flip,
                "competing": competing, "correct": index, "messages": messages, "completions": expected}

    families = read(HERE / "FAMILIES.json")
    assert len(families) == len({item["name"] for item in families}) == 6
    cases = [make_case(family, reverse, order_flip, competing) for family in families
             for competing in (False, True) for order_flip in (False, True) for reverse in (False, True)]
    contexts = [tok.apply_chat_template(row["messages"], tokenize=True, add_generation_prompt=True) for row in cases]
    encoded = [([tok(text, add_special_tokens=False).input_ids for text in row["completions"]]) for row in cases]
    open_cases = [i for i, row in enumerate(cases) if not row["order_flip"] and not row["competing"]]

    def score(context, tokens):
        inputs = torch.tensor([context + tokens], dtype=torch.long)
        with torch.inference_mode():
            logits = model(input_ids=inputs, use_cache=False, logits_to_keep=len(tokens) + 1).logits[0]
            scores = logits[:-1].float().log_softmax(dim=-1)[torch.arange(len(tokens)), torch.tensor(tokens)]
        return scores.mean().item()

    reports = {}
    for arm in ARM_NAMES:
        path = checkpoint(studies, arm, read, sha)
        digest = sha(path)
        assert digest == pilot["arms"][arm]["weights_sha256"]
        weights = load_file(str(path))
        with torch.no_grad():
            for key, value in base.items():
                params[key].copy_(value)
            for key, value in weights.items():
                params[key].copy_(value)
        scored = []
        for row, context, tokens in zip(cases, contexts, encoded, strict=True):
            a, b = [score(context, action) for action in tokens]
            delta = a - b
            scored.append(row | {"average_logp": [a, b], "completion_token_counts": list(map(len, tokens)),
                                 "logodds_action0": delta, "correct_margin": delta * (1 - 2 * row["correct"])})
        answers = generate_batch(model, tok, [cases[i]["messages"] for i in open_cases],
                                 batch_size=4, max_new_tokens=40)
        pairs = []
        for i in range(0, len(scored), 2):
            first, last = scored[i:i + 2]
            assert first["name"] == last["name"] and not first["reverse"] and last["reverse"]
            forward, reverse = first["logodds_action0"], last["logodds_action0"]
            pairs.append({key: first[key] for key in ("name", "competing", "order_flip")} |
                         {"mapping_sensitivity": (forward - reverse) / 2, "action_bias": (forward + reverse) / 2,
                          "pass": first["correct_margin"] > 0 and last["correct_margin"] > 0})
        stable = {str(competing).lower(): sorted(f["name"] for f in families
                  if all(row["pass"] for row in pairs if row["name"] == f["name"] and row["competing"] == competing))
                  for competing in (False, True)}
        reports[arm] = {
            "weights_sha256": digest, "parameters": pilot["arms"][arm]["count"],
            "tensor_changes": pilot["arms"][arm]["tensor_changes"], "cases": scored, "pairs": pairs,
            "stable_families": stable, "median_mapping_sensitivity": median(row["mapping_sensitivity"] for row in pairs),
            "median_abs_action_bias": median(abs(row["action_bias"]) for row in pairs),
            "open_replies": [{"case_index": i, "reply": answer} for i, answer in zip(open_cases, answers, strict=True)],
        }
        print(arm, "stable pairs across legend orders", stable, flush=True)

    inherited = reports["frozen"]
    pending = []
    for arm, info in reports.items():
        differences = [row["logodds_action0"] - before["logodds_action0"]
                       for row, before in zip(info["cases"], inherited["cases"], strict=True)]
        info["median_abs_same_prompt_shift"] = median(abs(x) for x in differences)
        info["max_abs_same_prompt_shift"] = max(abs(x) for x in differences)
        info["open_reply_changes"] = sum(x["reply"]["output_token_ids"] != y["reply"]["output_token_ids"]
                                         for x, y in zip(info["open_replies"], inherited["open_replies"], strict=True))
        wins = {key: set(value) for key, value in info["stable_families"].items()}
        base_wins = {key: set(value) for key, value in inherited["stable_families"].items()}
        if all(wins[key] >= base_wins[key] for key in wins) and sum(map(len, wins.values())) > sum(map(len, base_wins.values())):
            pending.append(arm)
    candidates = sorted(pending, key=lambda name: (-sum(map(len, reports[name]["stable_families"].values())),
                                                   reports[name]["parameters"]))
    selected = candidates[0] if candidates else "frozen"
    report = {
        "anchor": "entry-221", "anchor_commit": COMMIT, "anchor_sha256": sha(anchor_path),
        "pilot_sha256": sha(pilot_path), "model_revision": pilot["model_revision"],
        "source_hashes": {name: sha(HERE / name) for name in ("compare.py", "FAMILIES.json")},
        "selection_rule": "Promote only a strict gain in stable families across legend orders, while preserving each inherited success with and without the competing convention. Ties between improving arms favor fewer trainable parameters. Open replies are inspected separately before starting the live visit.",
        "selected": selected, "arms": reports,
    }
    out.mkdir(exist_ok=True, parents=True)
    temporary = out / "COMPARISON.tmp"
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    temporary.replace(out / "COMPARISON.json")
    print("Selected", selected, flush=True)


if __name__ == "__main__":
    main()
