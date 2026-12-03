"""Train a separate PEFT adapter with answer-only supervision and pinned CPU inference."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
from time import perf_counter

os.environ.update(HF_HUB_OFFLINE="1", OMP_NUM_THREADS="2", MKL_NUM_THREADS="2",
                  OPENBLAS_NUM_THREADS="1")

import torch
from peft import LoraConfig, PeftModel, TaskType, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer
from data import make_dataset

HERE = Path(__file__).resolve().parent
MODEL = Path("/workspace/repeat-runtime/model")
ROOT = Path("/workspace/relevance-learning")
DEV_CAP = FINAL_CAP = 24
PRIOR_CAP = 40


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def tokenizer_for(model_path):
    pins = read(HERE / "BASE_CONTRACT.json")
    for name, expected in pins["asset_sha256"].items():
        if sha(model_path / name) != expected:
            raise ValueError(f"Wrong model artifact: {name}")
    return AutoTokenizer.from_pretrained(model_path, local_files_only=True, trust_remote_code=False)


def load_base(model_path, dtype=torch.float32):
    model = AutoModelForCausalLM.from_pretrained(
        model_path, dtype=dtype, attn_implementation="eager",
        local_files_only=True, trust_remote_code=False, use_safetensors=True,
    )
    model.requires_grad_(False)
    return model


def examples(tok, dataset):
    records = []
    for item in dataset:
        messages = item["messages"]
        answer = item["answer"]
        if messages[-1]["role"] != "user" or not answer.strip():
            raise ValueError("Malformed answer-only example")
        start = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        completed = tok.apply_chat_template(
            [*messages, {"role": "assistant", "content": answer}], tokenize=True,
            add_generation_prompt=False,
        )
        if completed[:len(start)] != start or tok.eos_token_id not in completed[len(start):]:
            raise ValueError("Answer boundary does not align to the native template")
        end = completed.index(tok.eos_token_id, len(start)) + 1
        records.append((completed[:end], len(start)))
    if max(len(ids) for ids, _ in records) > 256:
        raise ValueError("Training example exceeds the intended token budget")
    return records


def pack(dataset, pad, device):
    size = max(len(ids) for ids, _ in dataset)
    padded = [ids + [pad] * (size - len(ids)) for ids, _ in dataset]
    masks = [[1] * len(ids) + [0] * (size - len(ids)) for ids, _ in dataset]
    label = [[-100] * start + ids[start:] + [-100] * (size - len(ids))
             for ids, start in dataset]
    return tuple(torch.tensor(t, device=device, dtype=torch.long) for t in (padded, masks, label))


def fingerprints(model):
    h = hashlib.sha256()
    for name, p in sorted(model.named_parameters()):
        if "lora_" in name:
            continue
        raw = p.detach().contiguous().view(torch.uint8).numpy()
        h.update(name.encode())
        h.update(raw)
    return h.hexdigest()


def prepare(out, model_path):
    datasets = make_dataset()
    original = read(HERE / "REHEARSAL.json")
    datasets["train"] = [*datasets["train"], *original["train"]]
    datasets["prior"] = original["checks"]
    datasets["prior_decoy"] = original["decoy"]
    tok = tokenizer_for(model_path)
    seq = examples(tok, datasets["train"])
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(out)
    out.mkdir(parents=True, exist_ok=True)
    write(out / "DATASET.json", datasets)
    files = ("tune.py", "data.py", "REHEARSAL.json", "select.py", "eval_model.py", "PROTOCOL.md", "BASE_CONTRACT.json")
    write(out / "INPUTS.json", {
        "sha256": {name: sha(HERE / name) for name in files},
        "dataset_sha256": sha(out / "DATASET.json"),
        "counts": {key: len(val) for key, val in datasets.items() if isinstance(val, list)},
        "train_tokens": {"min": min(len(ids) for ids, _ in seq),
                         "max": max(len(ids) for ids, _ in seq)},
        "caps": {"development": DEV_CAP, "final": FINAL_CAP, "prior": PRIOR_CAP},
    })
    print(read(out / "INPUTS.json"), flush=True)


def ensure_frozen(out):
    frozen = read(out / "INPUTS.json")
    assert sha(out / "DATASET.json") == frozen["dataset_sha256"]
    assert all(sha(HERE / n) == dig for n, dig in frozen["sha256"].items())
    return read(out / "DATASET.json")


def train(args):
    out = args.out
    dataset = ensure_frozen(out)
    tok = tokenizer_for(args.model_dir)
    torch.manual_seed(args.seed)
    frozen_dtype = torch.bfloat16 if args.dtype == "bf16" else torch.float32
    model = load_base(args.model_dir, frozen_dtype)
    native = model
    if args.resume:
        model = PeftModel.from_pretrained(model, args.resume, is_trainable=True)
    else:
        count = native.config.num_hidden_layers
        model = get_peft_model(model, LoraConfig(
            task_type=TaskType.CAUSAL_LM, r=16, lora_alpha=32, lora_dropout=0,
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "down_proj"],
            layers_to_transform=list(range(count - args.layers, count)), init_lora_weights=True,
            base_model_name_or_path=read(HERE / "BASE_CONTRACT.json")["model"],
            revision=read(HERE / "BASE_CONTRACT.json")["revision"],
        ))
    base_hash = fingerprints(model)
    trainable = [p for _, p in model.named_parameters() if p.requires_grad]
    assert trainable and all("lora_" in k for k, p in model.named_parameters() if p.requires_grad)
    print("trainable parameters", sum(p.numel() for p in trainable), "base", base_hash, flush=True)
    model.train()
    native.config.use_cache = False
    corpus = examples(tok, dataset["train"])
    optimizer = torch.optim.AdamW(trainable, lr=args.lr, weight_decay=0)
    rng = random.Random(args.seed)
    pairs = {}
    pools = {"visible": [], "reveal": [], "rehearsal": []}
    for i, item in enumerate(dataset["train"]):
        kind = "rehearsal" if item.get("rehearsal") else item["kind"]
        if kind in ("ask", "determinate_mask"):
            pair = pairs.setdefault(item["pair_id"], {})
            if kind in pair:
                raise ValueError("Repeated side of a matched training pair")
            pair[kind] = i
        else:
            pools[kind].append(i)
    if args.batch != 8 or not pairs or not all(pools.values()):
        raise ValueError("Expected two complete pairs, answers to both controls, and two rehearsal rows")
    assert all(set(pair) == {"ask", "determinate_mask"} for pair in pairs.values())
    pairs_to_draw = [list(pair.values()) for pair in pairs.values()]
    groups = [(pairs_to_draw, 2), (pools["visible"], 1), (pools["reveal"], 1),
              (pools["rehearsal"], 2)]
    for values, _ in groups:
        rng.shuffle(values)
    cursors = [0] * len(groups)
    logs = []
    start_time = perf_counter()
    for step in range(1, args.steps + 1):
        indices_for_step = []
        for i, (values, count) in enumerate(groups):
            if cursors[i] + count > len(values):
                rng.shuffle(values)
                cursors[i] = 0
            for value in values[cursors[i]:cursors[i] + count]:
                indices_for_step.extend(value if isinstance(value, list) else [value])
            cursors[i] += count
        rng.shuffle(indices_for_step)
        batch = [corpus[i] for i in indices_for_step]
        x, mask, labels = pack(batch, tok.eos_token_id, "cpu")
        optimizer.zero_grad(set_to_none=True)
        hidden = native.model(input_ids=x, attention_mask=mask, use_cache=False).last_hidden_state
        selected = labels[:, 1:] != -100
        logits = native.lm_head(hidden[:, :-1][selected]).float()
        token_losses = torch.nn.functional.cross_entropy(
            logits, labels[:, 1:][selected], reduction="none")
        episode_ids = selected.nonzero(as_tuple=True)[0]
        episode_losses = torch.zeros(len(batch), dtype=token_losses.dtype).scatter_add(
            0, episode_ids, token_losses)
        loss = (episode_losses / selected.sum(dim=1)).mean()
        if not torch.isfinite(loss):
            raise ValueError("Nonfinite training loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(trainable, 1.0)
        optimizer.step()
        elapsed = perf_counter() - start_time
        logs.append({"step": step, "loss": float(loss.detach()), "seconds": elapsed,
                     "input_tokens": int(mask.sum()), "supervised_tokens": int(selected.sum())})
        if step == 1 or step % 5 == 0 or step == args.steps:
            print(f"step {step}, loss {logs[-1]['loss']:.3f}, elapsed {elapsed:.1f}s", flush=True)
        if step in args.save_at or step == args.steps:
            path = out / f"{args.tag}-step{step}"
            if path.exists():
                raise FileExistsError(path)
            assert fingerprints(model) == base_hash
            model.peft_config["default"].base_model_name_or_path = read(HERE / "BASE_CONTRACT.json")["model"]
            model.save_pretrained(path, safe_serialization=True)
            write(path / "TRAINING.json", {
                "step": step, "base_weight_digest": base_hash, "dtype": args.dtype,
                "trainable": sum(p.numel() for p in trainable), "logs": logs,
                "seed": args.seed, "batch": args.batch, "lr": args.lr, "resume": str(args.resume or ""),
                "adapter_sha256": sha(path / "adapter_model.safetensors"),
            })
            print("saved", path, flush=True)


def evaluation(args):
    from eval_model import evaluate

    dataset = ensure_frozen(args.out)
    tok = tokenizer_for(args.model_dir)
    base = load_base(args.model_dir)
    model = PeftModel.from_pretrained(base, args.adapter, is_trainable=False) if args.adapter else base
    model.eval()
    split = args.split
    if split in ("final", "prior"):
        selection = read(args.out / "SELECTION.json")
        if args.adapter and sha(args.adapter / "adapter_model.safetensors") not in (
                selection["adapter_sha256"], selection["parent_adapter_sha256"]):
            raise ValueError("Final run does not match selected checkpoint")
    kwargs = {"max_new_tokens": {"dev": DEV_CAP, "final": FINAL_CAP, "prior": PRIOR_CAP}[split]}
    if split == "dev":
        generic = dataset.get("dev_controls")
        decoy = dataset.get("dev_decoy")
    elif split == "prior":
        generic = None
        decoy = dataset.get("prior_decoy")
    else:
        generic = dataset.get("controls")
        decoy = dataset.get("decoy")
    if decoy is not None:
        kwargs["decoy"] = decoy
    data = evaluate(model, tok, dataset[split], generic, **kwargs)
    data["checkpoint"] = str(args.adapter or args.model_dir)
    data["split"] = split
    write(args.out / args.name, data)
    print(json.dumps(data["summary"], indent=2), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("prepare", "train", "eval"))
    p.add_argument("--out", type=Path, default=ROOT)
    p.add_argument("--model-dir", type=Path, default=MODEL)
    p.add_argument("--steps", type=int, default=45)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--layers", type=int, default=18)
    p.add_argument("--lr", type=float, default=0.0012)
    p.add_argument("--dtype", choices=("bf16", "f32"), default="bf16")
    p.add_argument("--seed", type=int, default=417)
    p.add_argument("--tag", default="v1")
    p.add_argument("--save-at", type=int, nargs="*", default=[20])
    p.add_argument("--resume", type=Path)
    p.add_argument("--adapter", type=Path)
    p.add_argument("--split", choices=("dev", "final", "prior"), default="dev")
    p.add_argument("--name")
    args = p.parse_args()
    torch.set_num_threads(2)
    if args.mode == "prepare":
        prepare(args.out, args.model_dir)
    elif args.mode == "train":
        train(args)
    else:
        if not args.name:
            p.error("--name required for evaluation")
        evaluation(args)
