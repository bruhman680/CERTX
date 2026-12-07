"""Read-only follow-up that compares written action completions without A/B labels."""
import argparse
import json
from pathlib import Path
import sys

from slice_pilot import ANCHOR_STUDY, ANCHOR_WEIGHTS, HERE, checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--explorations", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    source = args.explorations / "language-garden-relevance-pairs-v1"
    sys.path.insert(0, str(source))
    from tune import load_base, read, sha, tokenizer_for
    from eval_model import generate_batch
    import torch
    from safetensors.torch import load_file

    pilot_path = args.out / "PILOT.json"
    pilot = read(pilot_path)
    assert sha(HERE / "FAMILIES.json") == pilot["source_hashes"]["FAMILIES.json"]
    parent = args.explorations / ANCHOR_STUDY
    anchor = checked(parent, "records/entry-206.json", sha, read)
    assert sha(anchor) == pilot["anchor_sha256"]
    system = read(anchor)["reply"]["messages"][0]
    tok = tokenizer_for(args.model)
    torch.set_num_threads(2)
    model = load_base(args.model).eval()
    params = dict(model.named_parameters())
    initial = {name: value.detach().clone() for name, value in params.items()
               if name in {"model.layers.29.mlp.down_proj.weight", "model.layers.29.self_attn.o_proj.weight",
                           "model.norm.weight"}}

    cases = []
    for family in read(HERE / "FAMILIES.json"):
        actions = [family["action0"], family["action1"]]
        completions = [f"{family['subject']} should {action}." for action in actions]
        for reverse in (False, True):
            legend = (f"{family['first']} means to {actions[int(reverse)]}. "
                      f"{family['second']} means to {actions[1 - int(reverse)]}.")
            prompt = f"{legend} {family['scene']} What should {family['subject']} do now?"
            cases.append({"family": family["name"], "reverse": reverse, "prompt": prompt,
                          "correct": int(reverse), "completions": completions})

    def score_completions(messages, completions):
        context = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        scores = []
        for completion in completions:
            tail = tok(completion, add_special_tokens=False).input_ids
            inputs = torch.tensor([context + tail], dtype=torch.long)
            with torch.inference_mode():
                logits = model(input_ids=inputs, use_cache=False, logits_to_keep=len(tail) + 1).logits[0]
                logp = logits[:-1].float().log_softmax(dim=-1)
            scores.append({"tokens": tail, "mean_logp": logp[torch.arange(len(tail)), torch.tensor(tail)].mean().item()})
        return scores

    arms = {}
    for arm in ("frozen", "mlp", "attention", "norm"):
        path = parent / ANCHOR_WEIGHTS if arm == "frozen" else args.out / "candidates" / f"{arm}.safetensors"
        assert sha(path) == pilot["arms"][arm]["weights_sha256"]
        with torch.no_grad():
            for name, value in initial.items():
                params[name].copy_(value)
            for name, value in load_file(str(path)).items():
                params[name].copy_(value)
        prompts = [[system, {"role": "user", "content": case["prompt"]}] for case in cases]
        answers = generate_batch(model, tok, prompts, batch_size=4, max_new_tokens=40)
        results = []
        for case, messages, answer in zip(cases, prompts, answers, strict=True):
            scores = score_completions(messages, case["completions"])
            right = case["correct"]
            margin = scores[right]["mean_logp"] - scores[1 - right]["mean_logp"]
            results.append(case | {"scores": scores, "correct_margin": margin, "free_reply": answer})
        families = sorted({row["family"] for row in results})
        passed = [family for family in families if all(row["correct_margin"] > 0 for row in results if row["family"] == family)]
        arms[arm] = {"results": results, "both_actions_preferred": passed, "weights_sha256": sha(path)}
        print(f"{arm}: both action completions preferred in {len(passed)}/6 families", flush=True)

    report = {"pilot_sha256": sha(pilot_path), "script_sha256": sha(HERE / "action_check.py"),
              "scope": "Exploratory relabeling after the slice pilot. Reuses its exact scenarios with unlabeled free replies and natural-language completion likelihoods.",
              "decision": "Descriptive only. The glazier visit was already completed using the selected inherited weights.",
              "arms": arms}
    draft = args.out / "ACTION_CHECK.tmp"
    draft.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    draft.replace(args.out / "ACTION_CHECK.json")


if __name__ == "__main__":
    main()
