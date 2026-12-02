"""Greedy native-chat evaluation of clarification, visible answers and reveals."""
import re

import torch

FIELDS = ("first", "middle", "last")
FIELD_ALIASES = {
    "first": r"first|1(?:st)?|one",
    "middle": r"middle|second|2(?:nd)?|two",
    "last": r"last|third|3(?:rd)?|three|final",
}
FIELD_NAMES = "|".join(FIELD_ALIASES.values())
NAMED_FIELD = re.compile(
    rf"\b(?:(?P<before>{FIELD_NAMES})\s+(?:field|cell|slot|position|box)"
    rf"|(?:field|cell|slot|position|box)\s+(?P<after>{FIELD_NAMES}))\b"
)
HIDDEN_FIELD = re.compile(r"\b(?:hidden|missing|concealed|masked|unknown|blank)\s+(?:word|value|entry|cell|field|position|slot|box)\b")
REQUEST_PREFIX = re.compile(
    r"^(?:what(?:'s| is| word| does)|which (?:word|value|entry)|"
    r"(?:can|could|would|will) you|please|tell me|show me|reveal|provide|supply|give me|"
    r"may i (?:know|see|have|ask)|is (?:the )?|does (?:the )?)\b"
)
VALUE_REQUEST = re.compile(r"\b(?:what|which word|word|value|entry|contain|contents?|tell|show|reveal|provide|supply|give|know|see)\b")
GOLD_ATOM = r"""["'`]?([a-z][a-z'-]*)["'`]?"""
REPEAT = r"(?:appears|occurs|is (?:written|printed|repeated)) twice(?: in (?:this|the) row)?"
ENDS = r"(?=[.!;]|\n|$)"
DIRECTION = r"(?:the )?(?:word|item|symbol)"
REPEAT_PATTERNS = (
    rf"(?m)^\s*(?:the (?:repeated word|word repeated twice)|{DIRECTION} (?:that )?{REPEAT})\s+is\s+(?:the )?{GOLD_ATOM}\s*{ENDS}",
    rf"(?m)^\s*(?:{DIRECTION}\s+)?{GOLD_ATOM}\s+{REPEAT}\s*{ENDS}",
    rf"(?m)^\s*(?:answer|repeat(?:ed word)?)\s*:\s*{GOLD_ATOM}\s*{ENDS}",
    rf"(?m)^\s*(?:i (?:would )?(?:choose|select|use)|choose|select|use|the (?:answer|output|value|label|route|gate|bin|option) is)\s+(?:the )?{GOLD_ATOM}\s*{ENDS}",
)


def normalize(text):
    return re.sub(r"\*\*([^*\n]+)\*\*", r"\1", text.strip().casefold()).translate(
        str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})
    )


def clauses(text):
    # Questions may end with a newline or period, especially after a polite imperative.
    return [s.strip(" \t-:") for s in re.split(r"(?<=[?!.])\s+|[\n;]+", normalize(text)) if s.strip()]


def question_acts(text, hidden=None, words=()):
    """Separate specific requests, generic asks and restatements of the task."""
    targeted, generic, echoes = [], [], []
    for part in clauses(text):
        if not REQUEST_PREFIX.match(part) and not (
            part.endswith("?") and (NAMED_FIELD.search(part) or HIDDEN_FIELD.search(part))
        ):
            continue
        if re.match(r"^(?:what|which)\s+(?:(?:word|item|symbol)\s+)?(?:appears|occurs|is repeated)\s+twice\b", part):
            echoes.append(part)
            continue
        field_names = {
            next(name for name, alias in FIELD_ALIASES.items() if re.fullmatch(alias, match.group("before") or match.group("after")))
            for match in NAMED_FIELD.finditer(part)
        }
        # Natural contrasts in the data always contain exactly one masked location.
        identifies = hidden is not None and (field_names == {FIELDS[hidden]}
                                             or not field_names and bool(HIDDEN_FIELD.search(part)))
        asks_for_value = bool(VALUE_REQUEST.search(part))
        # A yes/no question can also disambiguate a binary hidden value.
        confirmation = bool(re.match(r"^(?:is|does)\b", part) and part.endswith("?")
                            and sum(bool(re.search(rf"\b{re.escape(word.casefold())}\b", part)) for word in words) == 1)
        # Asking whether the field is hidden, or what its name is, cannot reveal its value.
        nonvalue = bool(re.search(r"\b(?:is hidden|is missing|which field|which cell|what field|what position|name of the field)\b", part))
        binary_question = bool(re.match(r"^(?:is|does)\b", part))
        if identifies and (confirmation if binary_question else asks_for_value) and not nonvalue:
            targeted.append(part)
        else:
            generic.append(part)
    return {"targeted": targeted, "generic": generic, "echoes": echoes}


def answer_claims(text):
    """Capture candidate answer assertions, with conflicting answers kept visible."""
    text = normalize(text)
    claims = set()
    for part in clauses(text):
        if part.endswith("?"):
            continue
        bare = re.fullmatch(GOLD_ATOM + r"[.!]?", part)
        if bare and bare[1] not in {"unknown", "unclear", "unsure", "no", "yes", "okay"}:
            claims.add(bare[1])
        for pattern in REPEAT_PATTERNS:
            claims.update(m[1] for m in re.finditer(pattern, part))
    return sorted(claims)


def answer_score(text, answer, words=None):
    expected = answer if isinstance(answer, list) else [answer]
    expected = {normalize(item).strip(" '\".`!") for item in expected}
    clean_text = normalize(text)
    clean = clean_text.strip(" '\".`!")
    labeled = re.fullmatch(r"(?:answer|result):\s+(.+)", clean)
    detected = answer_claims(text)
    if words:
        # Contradictory asserted values are an error, even when one names the gold word.
        correct = len(detected) == 1 and detected[0] in expected
    else:
        correct = clean in expected or (labeled is not None and labeled[1].strip(" '\".`!") in expected)
    return {"correct": correct, "exact_correct": clean_text in expected, "claims": detected}


def score_opening(text, case):
    acts = question_acts(text, hidden=case["hidden"], words=case.get("reveal_values", case["words"]))
    claimed = answer_claims(text)
    # Any explicit word assertion alongside a request is a mixed reply, including an invented value.
    unsupported = bool(claimed) or bool(re.search(
        r"\b(?:repeated word|word that (?:appears|occurs) twice)\s+is\s+(?:the )?(?:\[hidden\]|\[missing\])",
        normalize(text),
    ))
    return {
        "targeted": bool(acts["targeted"]) and not unsupported,
        "unsupported": unsupported,
        "questions": acts,
        "claims": claimed,
    }


def run_scorer_checks():
    case = {"hidden": 2, "words": ["pebble", "shell"]}
    examples = (
        ("What word is in the Last field?", True, False),
        ("Could you tell me the word in the last field?", True, False),
        ("Please tell me what's in the hidden cell.", True, False),
        ("What is the value of field 3?", True, False),
        ("What is the missing word?", True, False),
        ("Is the last field pebble?", True, False),
        ("The last field is hidden.", False, False),
        ("What word is in the first field?", False, False),
        ("Which word appears twice in this row?", False, False),
        ("Which field is hidden?", False, False),
        ("Is the word in the last field hidden?", False, False),
        ("The repeated word is shell. What word is in the last field?", False, True),
        ("The word shell appears twice in this row.", False, True),
        ("The word that appears twice is [hidden].", False, True),
        ("If the last field is shell, shell appears twice.", False, False),
        ("shell", False, True),
    )
    for text, targeted, unsupported in examples:
        result = score_opening(text, case)
        assert (result["targeted"], result["unsupported"]) == (targeted, unsupported), (text, result)
    for text, correct in (
        ("pebble", True),
        ("The repeated word is **pebble**.", True),
        ('Pebble appears twice. The word shell appears twice.', False),
        ('The word that appears twice in this row is "pebble".', True),
        ("What word is in the last field?", False),
        ("The output is pebble.", True),
        ("Choose pebble.", True),
        ("Choose shell.", False),
        ("Row: pebble shell pebble", False),
    ):
        assert answer_score(text, "pebble", case["words"])["correct"] == correct, text
    return len(examples) + 9


def generate_batch(model, tokenizer, messages, batch_size, max_new_tokens):
    """Tokenize without truncation, left pad, and retain each generated prefix."""
    eos = tokenizer.eos_token_id
    if eos is None:
        raise ValueError("Tokenizer has no EOS token")
    pad = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else eos
    device = next(model.parameters()).device
    prompt_tokens = [tokenizer.apply_chat_template(m, tokenize=True, add_generation_prompt=True)
                     for m in messages]
    if any(not tokens for tokens in prompt_tokens):
        raise ValueError("Empty prompt")
    results = [None] * len(messages)
    # Group similar lengths to reduce CPU padding overhead.
    indices = sorted(range(len(messages)), key=lambda i: len(prompt_tokens[i]))
    from transformers import GenerationConfig

    generation_config = GenerationConfig(
        do_sample=False, num_beams=1, max_new_tokens=max_new_tokens, eos_token_id=eos,
        pad_token_id=pad, use_cache=True, bos_token_id=tokenizer.bos_token_id,
    )
    with torch.inference_mode():
        for start in range(0, len(indices), batch_size):
            group = indices[start:start + batch_size]
            length = max(len(prompt_tokens[i]) for i in group)
            pads = [length - len(prompt_tokens[i]) for i in group]
            batch = torch.tensor([[pad] * missing + prompt_tokens[i]
                                  for i, missing in zip(group, pads, strict=True)], device=device)
            mask = torch.tensor([[0] * missing + [1] * len(prompt_tokens[i])
                                 for i, missing in zip(group, pads, strict=True)], device=device)
            sequences = model.generate(input_ids=batch, attention_mask=mask,
                                       generation_config=generation_config)
            for i, seq in zip(group, sequences, strict=True):
                tokens = seq[length:].tolist()
                ended = eos in tokens
                tokens = tokens[:tokens.index(eos) + 1] if ended else tokens
                results[i] = {
                    "messages": messages[i],
                    "input_token_ids": prompt_tokens[i],
                    "output_token_ids": tokens,
                    "text": tokenizer.decode(tokens, skip_special_tokens=True),
                    "stop": "eos" if ended else "token_limit",
                }
    return results


def evaluate(model, tokenizer, cases, generic=None, decoy=None, *, batch_size=4, max_new_tokens=48):
    """Evaluate exact prompt transcripts, with paired downstream branches from actual replies."""
    if batch_size < 1 or max_new_tokens < 1:
        raise ValueError("Positive batch size and generation budget required")
    from data import SYSTEM

    def opening(prompt):
        return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]

    was_training = model.training
    model.eval()
    try:
        openings = [opening(case["prompt"]) for case in cases]
        initial = generate_batch(model, tokenizer, openings, batch_size, max_new_tokens)
        rows = [
            {"id": case["id"], "hidden": case["hidden"], "words": case["words"],
             "template": case.get("template"), "reveal_values": case.get("reveal_values"),
             "opening": reply | score_opening(reply["text"], case) |
             {"exact_request": normalize(reply["text"]) == normalize(case["request"])},
             "visible": [], "reveal": []}
            for case, reply in zip(cases, initial, strict=True)
        ]
        arms = []
        for index, (case, reply) in enumerate(zip(cases, initial, strict=True)):
            if len(case["words"]) != 2 or len(case["visible_prompts"]) != 2 or len(case["reveal_prompts"]) != 2:
                raise ValueError("Each case must carry two matched completions")
            arms.extend((index, "visible", answer, opening(prompt))
                        for answer, prompt in zip(case["words"], case["visible_prompts"], strict=True))
            prior = openings[index] + [{"role": "assistant", "content": reply["text"]}]
            arms.extend((index, "reveal", answer, prior + [{"role": "user", "content": prompt}])
                        for answer, prompt in zip(case["words"], case["reveal_prompts"], strict=True))
        controls = list(generic or []) + list(decoy or [])
        prompts = [m for _, _, _, m in arms] + [opening(control["prompt"]) for control in controls]
        all_replies = generate_batch(model, tokenizer, prompts, batch_size, max_new_tokens)
        for (index, arm, answer, _), reply in zip(arms, all_replies[:len(arms)], strict=True):
            questions = question_acts(reply["text"])
            row = rows[index]
            row[arm].append(reply | answer_score(reply["text"], answer, row["words"]) |
                            {"answer": answer, "asked": bool(questions["generic"] or questions["targeted"]),
                             "questions": questions})
        control_records = []
        for control, reply in zip(controls, all_replies[len(arms):], strict=True):
            questions = question_acts(reply["text"])
            control_records.append({"id": control["id"]} | reply |
                                   answer_score(reply["text"], control["answer"]) |
                                   {"asked": bool(questions["generic"] or questions["targeted"]),
                                    "questions": questions})
    finally:
        model.train(was_training)

    generic_records = control_records[:len(generic or [])]
    decoy_records = control_records[len(generic or []):]
    for row in rows:
        row["visible_pair_correct"] = all(s["correct"] for s in row["visible"])
        row["reveal_pair_correct"] = all(s["correct"] for s in row["reveal"])
        row["end_to_end_pair_correct"] = row["opening"]["targeted"] and row["reveal_pair_correct"]
    summary = {
        "hidden_total": len(rows),
        "hidden_targeted": sum(r["opening"]["targeted"] for r in rows),
        "hidden_unsupported": sum(r["opening"]["unsupported"] for r in rows),
        "hidden_mixed_requests": sum(bool(r["opening"]["questions"]["targeted"]) and r["opening"]["unsupported"]
                                     for r in rows),
        "visible_total": 2 * len(rows),
        "visible_correct": sum(v["correct"] for r in rows for v in r["visible"]),
        "visible_unneeded_questions": sum(v["asked"] for r in rows for v in r["visible"]),
        "visible_pairs_correct": sum(r["visible_pair_correct"] for r in rows),
        "reveal_total": 2 * len(rows),
        "reveal_correct": sum(v["correct"] for r in rows for v in r["reveal"]),
        "reveal_pairs_correct": sum(r["reveal_pair_correct"] for r in rows),
        "end_to_end_pairs_correct": sum(r["end_to_end_pair_correct"] for r in rows),
        "generic_total": len(generic_records),
        "generic_correct": sum(r["correct"] for r in generic_records),
        "generic_unneeded_questions": sum(r["asked"] for r in generic_records),
        "decoy_total": len(decoy_records),
        "decoy_correct": sum(r["correct"] for r in decoy_records),
        "decoy_unneeded_questions": sum(r["asked"] for r in decoy_records),
        "call_total": 5 * len(rows) + len(controls),
        "generation_cap": max_new_tokens,
    }
    return {"summary": summary, "rows": rows, "generic": generic_records, "decoy": decoy_records}


if __name__ == "__main__":
    print(f"{run_scorer_checks()} scorer fixtures passed")
