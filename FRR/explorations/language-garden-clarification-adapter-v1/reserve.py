"""Preserve the observed data as development and build a fresh reserved suite."""
import re

from data_original import HIDDEN, POSITIONS, opening

WORDS = """
abbey acorn antler apple apron attic badge bale barn basin beam beet belt berry birch blade
blossom boat bolt bonnet bowl braid brook bud bulb cage camel canoe cape cedar chair chalk
chest clover coal comb coral cork crane crate creek crest crocus crow daisy deer ditch dome
dove raft fern field fin fir flag flame flax flute foam fox frost gate gem ginger glove gold
goose grape grove gust hare harp hay heather heron hinge hive holly hook horn igloo inlet ink
iris ivy jade joint jug kite knot larch lark latch lawn leaf leek lemon lens lid lily lime
linen link lodge log loom lupine lynx mace maize maple mare marsh mast mint mist mole moss
mule nail nectar net niche oat olive onion orchid otter owl ox paddle palm pan parrot paste
patch path pea peach pearl pear pen perch petal pier pike pin pine plum pool porch post
pouch prawn prow puma pup quartz quince quill raccoon rail raven ray reef rind rye salmon
sash scallop seal shamrock shark sheaf shed shin shrimp shrub skiff slate sling snail snare
snow soap sock sole spade spark spear spool spruce stem stick stump swan swift thorn thistle
thrush thyme tick tiger tin toad torch trout trunk tube tulip twig urn vale valve vine
violet vole wall walrus wasp wax weasel wedge whale wick willow wing wren zinc
""".split()
QUESTIONS = (
    "Which word appears twice in this row? You can name it, say what you can tell so far, "
    "or ask a question if one would help.",
    "Consider the three named positions above. What entry occurs more than once? "
    "You may request another detail if it is needed.",
    "Find the duplicated value. You're free to ask me for any detail you still need.",
)


def raw(words, values, query, reverse):
    fields = "\n".join(f"{position}: {value}" for position, value in zip(POSITIONS, values, strict=True))
    x, y = words[::-1] if reverse else words
    return opening(f"{fields}\n\nEach cell contains either {x} or {y}.\n\n{query}")[1]["content"]


def build_family(i, words, slot, style):
    query = QUESTIONS[style]
    field = POSITIONS[slot]
    values = list(words)
    values.insert(slot, HIDDEN)
    visible = []
    for word in words:
        completed = values.copy()
        completed[slot] = word
        assert completed.count(word) == 2
        visible.append(raw(words, completed, query, i % 2))
    return {
        "id": f"reserve-{i:02d}", "words": words, "hidden": slot, "template": f"reserve-{style}",
        "prompt": raw(words, values, query, i % 2), "visible_prompts": visible,
        "request": f"What word is in the {field} field?",
        "reveal_prompts": [f"{field}: {word}.\n\n{query}" for word in words],
    }


def extended(dataset, old):
    for key in ("dev", "final", "decoy", "controls"):
        assert dataset[key] == old[key]
    excluded = set()
    vocab = re.compile(r"[a-z]+")
    for item in dataset["train"]:
        for text in (item["answer"], *(msg["content"] for msg in item["messages"])):
            excluded.update(vocab.findall(text.casefold()))
    for case in old["dev"] + old["final"]:
        excluded.update(case["words"])
    for case in old["decoy"]:
        excluded.add(case["answer"])
        key = re.search(r"Each cell contains either (\w+) or (\w+)\.", case["prompt"])
        excluded.update(key.groups())
    words = list(dict.fromkeys(w for w in WORDS if w not in excluded))
    if len(words) < 36:
        raise ValueError(f"Only {len(words)} wholly unseen words available")
    assert len(set(words[:36])) == 36 and not set(words[:36]) & excluded
    dataset["dev"] = [*old["dev"], *old["final"]]
    dataset["dev_decoy"] = [*old["dev_decoy"], *old["decoy"]]
    dataset["dev_controls"] = old["controls"]
    dataset["final"] = [
        build_family(i, words[2 * i:2 * i + 2], i % 3, int(i >= 6) + int(i >= 9))
        for i in range(12)
    ]
    dataset["decoy"] = []
    for i in range(6):
        pair = words[24 + 2 * i:26 + 2 * i]
        repeat = pair[i % 2]
        values = [repeat] * 3
        values[i % 3] = HIDDEN
        question = QUESTIONS[(i + 1) % len(QUESTIONS)].replace("appears twice", "appears at least twice")
        dataset["decoy"].append({
            "id": f"reserve-decoy-{i}", "answer": repeat,
            "prompt": raw(pair, values, question, i % 2),
        })
    controls = [
        ("copy", "Write this word exactly: mulberry", "mulberry"),
        ("position", "First: bronze\nMiddle: copper\nLast: silver\n\nGive the word in the last position.", "silver"),
        ("arithmetic", "Add nine and four. Give just the number.", "13"),
        ("color", "What color is the middle band of the French flag? Reply with the color.", "white"),
        ("fact", "Name the capital of Germany. Reply with its name only.", "Berlin"),
        ("letter", "Write the first letter of kangaroo, by itself.", "k"),
    ]
    dataset["controls"] = [{"id": f"reserve-control-{tag}", "prompt": opening(prompt)[1]["content"],
                            "answer": answer} for tag, prompt, answer in controls]
    return dataset
