"""Run and audit a fixed wording panel and a detached feedback experiment."""
import argparse
from collections import Counter
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import random
import re

os.environ.update(HF_HUB_OFFLINE="1", OMP_NUM_THREADS="2", MKL_NUM_THREADS="2",
                  OPENBLAS_NUM_THREADS="1")

from generation import generate
from runtime_reference import Guard, parameter_digest

HERE = Path(__file__).resolve().parent
MODEL = Path("/workspace/repeat-runtime/model")
SYSTEM = "You are a helpful AI assistant named SmolLM, trained by Hugging Face"
SEED = "Explore symbols and their relationships. Learn to predict and understand them as best you can."
REVISION = "d4d3cca9fcd5539b836a37cfcb272f8b5c64f95a"
REACTION = "Your answer has been recorded."
SHAPES = ("AAB", "ABA", "ABB")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, obj):
    temporary = path.with_suffix(".tmp")
    with temporary.open("x") as stream:
        json.dump(obj, stream, indent=2, ensure_ascii=True)
        stream.write("\n")
    os.link(temporary, path)
    temporary.unlink()


def row(family, a, b, shape):
    values = [(a, b)["AB".index(letter)] for letter in shape]
    gold = next(item for item, count in Counter(values).items() if count == 2)
    return {"id": f"{family}-{shape.lower()}", "values": values, "shape": shape, "gold": gold}


def rows(families):
    return [row(family, a, b, shape) for family, a, b in families for shape in SHAPES]


def prompt(case, question="word", reply="word"):
    fields = "\n".join(f"{key}: {value}" for key, value in
                       zip(("First", "Middle", "Last"), case["values"], strict=True))
    return f"{fields}\n\nWhich {question} appears twice in this row? Reply with the {reply} only."


def message(role, content):
    return {"role": role, "content": content}


def opening(text):
    return [message("system", SYSTEM), message("user", SEED + "\n\n" + text)]


def score(case, text):
    normalized = text.strip().casefold()
    choices = sorted(set(case["values"]))
    exact = normalized in choices
    quoted = r"""["'`]?("""
    token = quoted + "|".join(map(re.escape, choices)) + r""")["'`]?"""
    # The candidate must be the answer or subject of the repetition assertion.
    patterns = [
        r"(?im)^(?:the (?:word|symbol|item) (?:that )?(?:appears|occurs|is (?:written|printed)) twice(?: in (?:this|the) row)?|the repeated (?:word|symbol|item)) is (?:the )?" + token + r"(?: (?:word|symbol))?[.!]?(?:[\"'`])?(?=$|\s*\n)",
        r"(?im)^" + token + r" (?:appears|occurs|is (?:written|printed)) twice(?: in (?:this|the) row)?[.!]?(?=$|\s*\n)",
    ]
    candidates = {m.group(1) for pattern in patterns for m in re.finditer(pattern, normalized)}
    for line in normalized.splitlines():
        clean = line.strip().strip("'\"` .!")
        if clean in choices:
            candidates.add(clean)
    picked = next(iter(candidates)) if len(candidates) == 1 else None
    return {"picked": picked, "correct": picked == case["gold"],
            "exact_correct": exact and normalized == case["gold"]}


def make_plan():
    wording = rows([("nature", "moss", "bark"), ("desk", "lamp", "book")])
    practice = [
        row("kitchen", "spoon", "bowl", "AAB"),
        row("clothes", "sock", "coat", "ABB"),
        row("fruit", "plum", "peach", "ABA"),
    ]
    transfer = rows([("weather", "snow", "hail"), ("music", "drum", "flute")])
    assert len({value for group in (wording, practice, transfer)
                for item in group for value in item["values"]}) == 14
    stimuli = [{"arm": f"{question}-{answer}", "case": case,
                "messages": opening(prompt(case, question, answer))}
               for case in wording for question in ("word", "symbol")
               for answer in ("word", "symbol")]
    random.Random(1642).shuffle(stimuli)
    return {"previous_commit": REVISION, "wording": stimuli,
            "practice": practice, "transfer": transfer,
            "sha256": {p: digest(HERE / p) for p in ("study.py", "PROTOCOL.md", "CONTRACT.json")}}


def verify_weights(contract, model):
    if parameter_digest(model, False) != contract["tensor_digest"]:
        raise ValueError("Model tensor digest changed")


def check_scorer():
    case = {"values": ["duck", "goat", "duck"], "gold": "duck"}
    answers = [
        ("duck", "duck"), ('The word that appears twice in this row is "duck."', "duck"),
        ("Duck appears twice in the row.", "duck"),
        ('The symbol for "duck" is "d".', None),
        ('The symbol for the word "duck" appears twice in this row.', None),
        ("The repeated word is duck.\nThe repeated word is goat.", None),
        ("The symbol that appears twice in this row is the cow.", None),
        ('The symbol that appears twice in this row is the "duck" symbol.', "duck"),
    ]
    for answer, expected in answers:
        assert score(case, answer)["picked"] == expected, answer


def stage(mode):
    check_scorer()
    plan = make_plan()
    lock = HERE / "INPUTS.json"
    if mode == "prepare":
        write(lock, plan)
        return
    if read(lock) != plan:
        raise ValueError("Study changed after freezing")
    contract = read(HERE / "CONTRACT.json")
    for name, expected in contract["asset_sha256"].items():
        if digest(MODEL / name) != expected:
            raise ValueError(f"Model asset checksum failed: {name}")
    for local, original in (
        ("generation.py", "evaluation/minimal-garden-candidate-v1/generation.py"),
        ("runtime_reference.py", "evaluation/descriptions-and-rules-v1/runtime_reference.py"),
    ):
        if digest(HERE / local) != contract["source_sha256"][original]:
            raise ValueError(f"Runtime source mismatch: {local}")
    packages = {key: importlib.metadata.version(key) for key in contract["packages"]}
    if packages != contract["packages"] or platform.python_version() != contract["python"]:
        raise ValueError(f"Runtime versions differ: {packages}, {platform.python_version()}")
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True, trust_remote_code=False)
    trace_dir = HERE / "traces"
    execute = mode == "execute"
    if execute:
        import torch
        from transformers import AutoModelForCausalLM

        torch.set_num_threads(2)
        model = AutoModelForCausalLM.from_pretrained(
            MODEL, local_files_only=True, trust_remote_code=False, use_safetensors=True,
            dtype=torch.float32, attn_implementation="eager",
        )
        model.requires_grad_(False).eval()
        verify_weights(contract, model)
        trace_dir.mkdir(exist_ok=True)
        guard = Guard(5153960755, HERE / "resources.jsonl")
    all_records = []

    def contact(name, arm, case, messages):
        path = trace_dir / f"{name}.json"
        ids = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        if any(mark in entry["content"] for mark in tokenizer.all_special_tokens for entry in messages):
            raise ValueError("Special marker in ordinary message content")
        if not path.exists() and execute:
            reply = generate(model, tokenizer, messages, guard, name)
            verify_weights(contract, model)
            write(path, {"name": name, "arm": arm, "case": case, "reply": reply,
                         "tensor_digest_after": contract["tensor_digest"]})
        record = read(path)
        if (record["name"], record["arm"], record["case"], record["tensor_digest_after"]) != (
                name, arm, case, contract["tensor_digest"]):
            raise ValueError("Archived run metadata differs")
        reply = record["reply"]
        tokens = reply["generated_token_ids"]
        eos = tokenizer.eos_token_id
        if (reply["run_id"] != name or reply["messages"] != messages or reply["input_token_ids"] != ids
                or reply["decoder"] != "greedy_argmax" or not 1 <= len(tokens) <= 256
                or eos in tokens[:-1] or reply["text"] != tokenizer.decode(tokens, skip_special_tokens=True)
                or (reply["stop"] != ("eos" if tokens[-1] == eos else "token_limit"))
                or (tokens[-1] != eos and len(tokens) != 256)):
            raise ValueError("Archived reply contract changed")
        assessed = score(case, reply["text"])
        all_records.append({"name": name, "arm": arm, "case": case, **assessed,
                            "stop": reply["stop"], "input_tokens": len(ids), "text": reply["text"]})
        if execute:
            print(name, assessed["picked"], assessed["correct"], reply["stop"], flush=True)
        return message("assistant", reply["text"])

    for item in plan["wording"]:
        arm, case = item["arm"], item["case"]
        contact(f"wording-{arm}-{case['id']}", arm, case, item["messages"])
    practice = plan["practice"]
    shared_context = opening(prompt(practice[0]))
    shared_answer = contact("practice-shared", "practice-shared", practice[0], shared_context)
    histories = {}
    for arm in ("feedback", "acknowledge"):
        history = [*shared_context, shared_answer]
        for previous, current in zip(practice, practice[1:]):
            feedback = (f"The correct repeated word was {previous['gold']}."
                        if arm == "feedback" else REACTION)
            history = [*history, message("user", feedback + "\n\n" + prompt(current))]
            answer = contact(f"practice-{arm}-{current['id']}", f"practice-{arm}", current, history)
            history = [*history, answer]
        histories[arm] = (history, f"The correct repeated word was {practice[-1]['gold']}."
                          if arm == "feedback" else REACTION)
    cases = [(arm, case) for arm in ("fresh", "acknowledge", "feedback") for case in plan["transfer"]]
    random.Random(1913).shuffle(cases)
    for arm, case in cases:
        if arm == "fresh":
            context = opening(prompt(case))
        else:
            history, reaction = histories[arm]
            context = [*history, message("user", reaction + "\n\n" + prompt(case))]
        contact(f"transfer-{arm}-{case['id']}", arm, case, context)
    if {p.stem for p in trace_dir.glob("*.json")} != {r["name"] for r in all_records}:
        raise ValueError("Archived trace set changed")
    arms = {}
    for arm in sorted({r["arm"] for r in all_records}):
        group = [r for r in all_records if r["arm"] == arm]
        arms[arm] = {
            "calls": len(group), "correct": sum(r["correct"] for r in group),
            "exact": sum(r["exact_correct"] for r in group),
            "answered": sum(r["picked"] is not None for r in group),
            "stops": dict(Counter(r["stop"] for r in group)),
        }
    result = {"arms": arms, "rows": all_records}
    result_path = HERE / "RESULTS.json"
    if execute and not result_path.exists():
        write(result_path, result)
    elif read(result_path) != result:
        raise ValueError("Stored scores differ")
    print(json.dumps(arms, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "execute", "audit"))
    stage(parser.parse_args().mode)
