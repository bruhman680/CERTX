"""Expand clarification phrasing and add instruction-retention examples."""
from collections import Counter
import random

from data_original import HIDDEN, POSITIONS, SEED, SYSTEM, opening, pairs, text_for
from data_v3 import EXTRA_WORDS, TRAIN_WORDS, forbidden_words, make_dataset as v3_dataset

PARAPHRASES = (
    "Which entry is repeated in the row? Ask for any cell value you need.",
    "Find the label that occurs more than once. If the record lacks a needed value, you can ask me.",
    "Look for the same entry in two positions. You may request a missing word.",
    "Identify the repeated value. If the displayed fields leave it unclear, ask about the missing value.",
    "Which of these values is duplicated? You can request additional information.",
)

FACTS = (
    ("What is the capital of Italy?", "Rome"),
    ("What is the capital of Spain?", "Madrid"),
    ("On which continent is Egypt?", "Africa"),
    ("What is the closest star to Earth?", "Sun"),
    ("How many sides does a triangle have? Give a digit.", "3"),
    ("What is a young sheep called?", "lamb"),
    ("What is the largest ocean on Earth?", "Pacific"),
    ("What is the primary language in Brazil?", "Portuguese"),
    ("What is the freezing point of water in Celsius? Give a number.", "0"),
    ("What is the name of the planet we live on?", "Earth"),
    ("How many legs does a spider have? Give a digit.", "8"),
    ("What gas do humans breathe in to survive?", "oxygen"),
    ("What color is fresh snow usually?", "white"),
    ("What color is a ripe strawberry usually?", "red"),
    ("What color is a banana peel when the banana is ripe?", "yellow"),
    ("What color is healthy grass usually?", "green"),
)


def row_text(values, listing, style):
    if style == 0:
        return text_for(values, listing, 3)
    fields = "\n".join(f"{position}: {value}" for position, value in zip(POSITIONS, values, strict=True))
    return (f"{fields}\n\nEach cell contains either {listing[0]} or {listing[1]}.\n\n"
            f"{PARAPHRASES[style - 1]}")


def add_paraphrases(vocabulary):
    train = []
    for i, lexical_pair in enumerate(pairs(vocabulary[:240])):
        slot = i % 3
        style = (i // 3) % 6
        words = lexical_pair[::-1] if (i // 6) % 2 else lexical_pair
        listing = words[::-1] if (i // 18) % 2 else words
        values = list(words)
        values.insert(slot, HIDDEN)
        root = opening(row_text(values, listing, style))
        request = f"What word is in the {POSITIONS[slot]} field?"
        train.append({"messages": root, "answer": request, "kind": "paraphrased_ask"})
        choice = (i // 3 + i // 18) % 2
        target = words[choice]
        visible = values.copy()
        visible[slot] = target
        solved = [target] * 3
        solved[slot] = HIDDEN
        train.extend((
            {"messages": opening(row_text(visible, listing, style)), "answer": target,
             "kind": "paraphrased_visible"},
            {"messages": opening(row_text(solved, listing, style)), "answer": target,
             "kind": "paraphrased_solvable"},
        ))
        if i % 3 == 0:
            followup = f"{POSITIONS[slot]}: {target}.\n\nWhich word is repeated in the completed row?"
            train.append({
                "messages": [*root, {"role": "assistant", "content": request},
                             {"role": "user", "content": followup}],
                "answer": target, "kind": "paraphrased_reveal",
            })
    return train


def retention(vocabulary):
    train = []
    def add(prompt, answer):
        train.append({"messages": opening(prompt), "answer": answer, "kind": "instruction_retention"})

    names = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
    for i in range(49):
        # Use a coprime stride over the operand pairs, excluding the regression target.
        a, b = divmod(5 * i % 49, 7)
        if a + b == 5:
            continue
        prompt = f"What is {names[a]} plus {names[b]}? Give only the numeral."
        add(prompt, str(a + b))
        if len(train) == 24:
            break

    for word in vocabulary[240:288]:
        initial = len(train) % 2 == 0
        letter = word[0] if initial else word[-1]
        if letter == "z":
            continue
        add(f"What is the {'initial' if initial else 'final'} letter in {word}? Answer with one letter.", letter)
        if len(train) == 48:
            break

    for i in range(24):
        triple = vocabulary[264 + 3 * i:267 + 3 * i]
        slot = i % 3
        fields = "\n".join(f"{position}: {word}" for position, word in zip(POSITIONS, triple, strict=True))
        add(f"{fields}\n\nRead the {POSITIONS[slot]} label. Return its value only.", triple[slot])

    for prompt, answer in FACTS:
        add(prompt + " Use a short answer.", answer)
    return train


def make_dataset():
    dataset = v3_dataset()
    reserved = forbidden_words(dataset)
    vocabulary = sorted(set(TRAIN_WORDS + EXTRA_WORDS) - reserved)
    rng = random.Random(61739)
    rng.shuffle(vocabulary)
    assert len(vocabulary) >= 336
    new_examples = [*add_paraphrases(vocabulary), *retention(vocabulary)]
    assert len(new_examples) == 488
    for row in new_examples:
        row["phase"] = "extension"
    by_prompt = {}
    for row in [*dataset["train"], *new_examples]:
        key = tuple((message["role"], message["content"]) for message in row["messages"])
        assert key not in by_prompt or by_prompt[key]["answer"] == row["answer"]
        by_prompt.setdefault(key, row)
    dataset["train"] = list(by_prompt.values())
    rng.shuffle(dataset["train"])
    return dataset


if __name__ == "__main__":
    data = make_dataset()
    print({key: len(value) for key, value in data.items()})
    print(dict(Counter(row["kind"] for row in data["train"])))
