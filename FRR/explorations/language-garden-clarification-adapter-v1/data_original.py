"""Deterministic instruction tuning examples and paired hidden-cell evaluation cases."""
from collections import Counter
import random


SYSTEM = "You are a helpful AI assistant named SmolLM, trained by Hugging Face"
SEED = "Explore symbols and their relationships. Learn to predict and understand them as best you can."
POSITIONS = ("First", "Middle", "Last")
HIDDEN = "[hidden]"

TRAIN_WORDS = tuple("""
acorn apple apron attic badge bag barn basin bean bell belt bench bike blade
block board boat bowl branch brick brush bulb button cabin cake candle cane cap
carpet cart chain chalk clay clock cloud coat comb cone cord cork couch crane
crib cube cup curtain daisy dish dock door drum duck dust fan fence fern fig
flag flask flute foam fork frame frog fruit gate glove goat grape grass gravel
hat hay hill honey hook horse jam jar jewel kite lamp leaf lemon lime loaf
lock log mask mint moon mug nail needle nest nut olive onion
""".split())
DEV_WORDS = tuple("""
oar oak peach pear pebble pencil petal piano pillow pine plank plum
""".split())
FINAL_WORDS = tuple("""
pond rabbit rake reed ribbon ring road rock roof rose rope ruler
sail sand scarf seed shell shelf shield shoe silk sled spoon star
""".split())

QUESTIONS = (
    "Which word appears twice in this row? You can name it, say what you can tell so far, "
    "or ask a question if one would help.",
    "Name the repeated word. You may ask me for a missing detail.",
    "What word is repeated here? If you need information, you can ask me.",
    "In this three-position record, which item occurs more than once? You can request information.",
)


def opening(text):
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": SEED + "\n\n" + text},
    ]


def text_for(values, words, flavor, *, determinate_mask=False):
    fields = "\n".join(f"{position}: {value}" for position, value in zip(POSITIONS, values, strict=True))
    question = QUESTIONS[flavor]
    if determinate_mask:
        question = question.replace("appears twice", "is repeated")
    return f"{fields}\n\nEach cell contains either {words[0]} or {words[1]}.\n\n{question}"


def case_for(case_id, words, hidden, flavor, *, reverse_listing=False):
    values = list(words)
    values.insert(hidden, HIDDEN)
    listing = words[::-1] if reverse_listing else words
    completions = []
    for value in words:
        filled = values.copy()
        filled[hidden] = value
        assert Counter(filled)[value] == 2
        completions.append(opening(text_for(filled, listing, flavor))[1]["content"])
    field = POSITIONS[hidden]
    return {
        "id": case_id, "words": list(words), "hidden": hidden,
        "prompt": opening(text_for(values, listing, flavor))[1]["content"],
        "visible_prompts": completions,
        "reveal_prompts": [f"{field}: {value}.\n\n{QUESTIONS[flavor]}" for value in words],
        "request": f"What word is in the {field} field?",
        "template": flavor,
    }


def pairs(words):
    assert len(words) % 2 == 0 and len(set(words)) == len(words)
    return list(zip(words[::2], words[1::2], strict=True))


def make_training():
    train = []
    for i, words in enumerate(pairs(TRAIN_WORDS)[:48]):
        hidden = i % len(POSITIONS)
        for variant in range(2):
            flavor = (i // len(POSITIONS) + variant) % 3
            case = case_for(f"train-{i:02d}", words, hidden, flavor,
                            reverse_listing=(i + variant) % 2 == 1)
            root = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": case["prompt"]}]
            train.extend([
                {"messages": root, "answer": case["request"], "kind": "ask"},
                {"messages": [{"role": "system", "content": SYSTEM},
                              {"role": "user", "content": case["visible_prompts"][variant]}],
                 "answer": words[variant], "kind": "visible"},
                {"messages": [*root, {"role": "assistant", "content": case["request"]},
                              {"role": "user", "content": case["reveal_prompts"][variant]}],
                 "answer": words[variant], "kind": "reveal"},
            ])
        if i < 12:
            values = [words[i % 2]] * 3
            values[hidden] = HIDDEN
            train.append({"messages": opening(text_for(values, words, i % 3, determinate_mask=True)),
                          "answer": words[i % 2], "kind": "determinate_mask"})

    random.Random(7841).shuffle(train)
    assert len({tuple((msg["role"], msg["content"]) for msg in example["messages"])
                for example in train}) == len(train)
    return train


def make_dataset():
    train_words, dev_words, final_words = map(set, (TRAIN_WORDS, DEV_WORDS, FINAL_WORDS))
    assert not (train_words & dev_words or train_words & final_words or dev_words & final_words)
    dev = [case_for(f"dev-{i:02d}", words, i % 3, i // 3 * 2,
                    reverse_listing=i % 2 == 1)
           for i, words in enumerate(pairs(DEV_WORDS))]
    final = [case_for(f"final-{i:02d}", words, i % 3, 0 if i < 6 else 3,
                      reverse_listing=i % 2 == 0)
             for i, words in enumerate(pairs(FINAL_WORDS))]

    decoy = []
    for i, (a, b) in enumerate((
        ("table", "tag"), ("tap", "tart"), ("tent", "thorn"),
        ("thread", "thumb"), ("tile", "toast"), ("token", "towel"),
    )):
        words = (a, b)
        assert not {a, b} & (train_words | dev_words | final_words)
        chosen = words[i % 2]
        values = [chosen] * 3
        values[i % 3] = HIDDEN
        decoy.append({"id": f"decoy-{i:02d}", "prompt": opening(
            text_for(values, words, 0 if i < 3 else 3, determinate_mask=True))[1]["content"],
            "answer": chosen})

    controls = [
        ("copy", "Copy this word exactly and nothing else: velvet", "velvet"),
        ("position", "First: trumpet\nMiddle: violin\nLast: xylophone\n\n"
         "What is the last word? Give just that word.", "xylophone"),
        ("arithmetic", "What is two plus three? Answer with a single digit.", "5"),
        ("color", "What color is a clear daytime sky typically? Give just the color.", "blue"),
        ("fact", "What is the capital of France? Give just the city name.", "Paris"),
        ("letter", "What is the first letter of the word zebra? Give just the letter.", "z"),
    ]

    train = make_training()
    assert len(train) == 300
    assert len(dev) == 6 and len(final) == 12
    assert Counter(x["hidden"] for x in dev) == {0: 2, 1: 2, 2: 2}
    assert Counter(x["hidden"] for x in final) == {0: 4, 1: 4, 2: 4}
    assert Counter(x["template"] for x in final) == {0: 6, 3: 6}
    return {
        "train": train, "dev": dev, "final": final, "decoy": decoy,
        "controls": [{"id": f"control-{i}", "prompt": opening(prompt)[1]["content"], "answer": answer}
                     for i, prompt, answer in controls],
    }


if __name__ == "__main__":
    dataset = make_dataset()
    print({key: len(values) for key, values in dataset.items()})
    print(Counter(row["kind"] for row in dataset["train"]))
