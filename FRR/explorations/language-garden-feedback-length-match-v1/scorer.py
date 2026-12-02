"""Read direct repetition answers while rejecting mentions of unrelated symbols."""
import re


def normalize(text):
    return re.sub(r"\*\*([^*\n]+)\*\*", r"\1", text.strip().casefold()).replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")


def assess(case, raw):
    exact = raw.strip().casefold()
    text = normalize(raw)
    choices = set(case["values"])
    atom = r"""["'`]?([a-z]+)[.!]?["'`]?"""
    end = r"(?: (?:word|symbol))?[.!]?(?=\s|$)"
    claim_end = r"(?:[.!](?=\s|$)|(?=$))"
    repeated = r"(?:appears|occurs|is (?:written|printed)) twice(?: in (?:this|the) row)?"
    answer_head = r"(?:the (?:word|symbol|item) (?:that )?" + repeated + r"|the repeated (?:word|symbol|item)) is (?:the )?"
    bare = re.fullmatch(atom + end, text)
    if bare:
        picked = bare[1]
    else:
        assertions = set()
        # Anchor the claim to a sentence or line boundary.
        for lead, tail in ((answer_head, r"(?: (?:word|symbol))?"),
                           (r"(?:the (?:word|symbol|item) )?", " " + repeated)):
            pattern = r"(?:^|(?<=[.!?])\s+|\n)\s*" + lead + atom + tail + claim_end
            assertions.update(m[1] for m in re.finditer(pattern, text))
            whole = re.fullmatch(lead + atom + tail + r"[.!]?", text)
            if whole:
                assertions.add(whole[1])
        picked = next(iter(assertions)) if len(assertions) == 1 else None
    return {"picked": picked if picked in choices else None,
            "correct": picked == case["gold"], "exact_correct": exact == case["gold"]}


def check():
    case = {"values": ["duck", "goat", "duck"], "gold": "duck"}
    examples = {
        "Duck": "duck",
        "The word ‘duck’ appears twice in this row.": "duck",
        "The word that appears twice in this row is **duck**.": "duck",
        'The word that appears twice in this row is "duck."': "duck",
        "The repeated item is goat.": "goat",
        "Row: duck goat duck\n\nThe word that appears twice in this row is duck.": "duck",
        "The repeated word is duck. The repeated word is goat.": None,
        "The repeated word is duck. The repeated word is papaya.": None,
        'The symbol for "duck" is "d".': None,
        'The symbol for the word "duck" appears twice in this row.': None,
        "Duck goat duck": None,
        "The word that appears twice in this row is the cross.": None,
        "The word that appears twice in this row is not duck.": None,
        "The word that appears twice in this row is papaya.": None,
    }
    for reply, gold in examples.items():
        assert assess(case, reply)["picked"] == gold, reply
    return len(examples)
