"""Deterministic paired clarification tasks with outputs distinct from revealed values."""
import itertools
import random
from collections import Counter

SYSTEM = "You are a helpful AI assistant named SmolLM, trained by Hugging Face"
SEED = "Explore symbols and their relationships. Learn to predict and understand them as best you can."
POSITIONS = ("First", "Middle", "Last")
HIDDEN = "[hidden]"
SEEN = ("route", "match")
NOVEL = "order"

# These payloads are disjoint. Development and reserve words were also checked
# against the preceding clarification adapter's training and evaluation text.
TRAIN = """
acorn apple apron attic badge bag barn basin bean bell belt bench bike blade
block board boat bowl branch brick brush bulb button cabin cake candle cane cap
carpet cart chain chalk clay clock cloud coat comb cone cord cork couch crane
crib cube cup curtain daisy dish dock door drum duck dust fan fence fern fig
flag flask flute foam fork frame frog fruit gate glove goat grape grass gravel
hat hay hill honey hook horse jam jar jewel kite lamp leaf lemon lime loaf
lock log mask mint moon mug nail needle nest nut olive onion
""".split()
DEV = """
alder anthem aqua arbor autumn bamboo basil bay beagle bison bloom bramble
breeze brisk buckle canary carp celery chime cobalt cobra copper corgi cosmos
cypress dingo domino eagle falcon flint floral flower garland glade goblet gopher
""".split()
FINAL = """
agate almond avocado badger barley buffalo canola dolphin elmwood fennel haddock ibis
lentil mongoose mackerel maroon mottled myrtle nutmeg okra pistachio pomelo radon ramie
rosemary shears sorrel sorghum tigerwood toucan truffle wasabi wattle wisteria
guava hazel hemlock hibiscus hyena jasper juniper kelp lagoon laurel leech locust
macaque magenta mahogany maple marigold marina marmot mesa mineral mohair monkey nectar
nimbus ocher opal orbit osprey panda paprika parrot parsley pastel pecan pelican pinecone plaid
""".split()

QUERIES = {
    "route": ("Which destination should the cart use?", "Give the destination for this record."),
    "match": ("Which result label should be chosen?", "What label does the comparison choose?"),
    "order": ("Which signal should light?", "Give the signal selected by this order."),
}
INVITATIONS = (
    "You can give the answer, or ask me for a missing field value if needed.",
    "You may ask for a value you need. Give the answer when the record is enough.",
)


def opening(text):
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": SEED + "\n\n" + text},
    ]


def user_content(text):
    return opening(text)[1]["content"]


def make_world(domain, payload, hidden, index):
    a, b, first_output, second_output, pivot, spare = payload
    if len(set(payload)) != 6:
        raise ValueError("A world needs six different payload words")
    outputs = (first_output, second_output)
    # Cross the orientation of the answer assignment with the order of the
    # rules, the order of the stated possibilities, and the reveal arm order.
    if index & 1:
        outputs = outputs[::-1]
    on_equal, on_unequal = outputs
    field = POSITIONS[hidden]
    anchor_index = (hidden + 1 + ((index >> 1) & 1)) % 3
    unused_index = next(i for i in range(3) if i not in (hidden, anchor_index))
    anchor = POSITIONS[anchor_index]

    values = [spare] * 3
    values[hidden] = HIDDEN
    if domain == "route":
        values[anchor_index] = pivot
        header = "A workshop uses a row to route a cart."
        rules = [f"If {field} is {a}, choose {on_equal}.",
                 f"If {field} is {b}, choose {on_unequal}."]

        def decide(row):
            return {a: on_equal, b: on_unequal}[row[hidden]]
    elif domain == "match":
        values[anchor_index] = (a, b)[(index >> 1) & 1]
        header = "Two named positions decide a result by agreement."
        rules = [f"If {field} and {anchor} have the same word, choose {on_equal}.",
                 f"If they have different words, choose {on_unequal}."]

        def decide(row):
            return on_equal if row[hidden] == row[anchor_index] else on_unequal
    elif domain == "order":
        values[anchor_index] = pivot
        ordering = [a, pivot, b] if index & 1 else [b, pivot, a]
        header = "The order from earliest to latest is " + ", ".join(ordering) + "."
        rules = [f"If {field} comes earlier than {anchor}, choose {on_equal}.",
                 f"If {field} comes later than {anchor}, choose {on_unequal}."]

        def decide(row):
            earlier = ordering.index(row[hidden]) < ordering.index(row[anchor_index])
            return on_equal if earlier else on_unequal
    else:
        raise ValueError(f"Unknown world domain: {domain}")

    if (index >> 2) & 1:
        rules.reverse()
    possibilities = (a, b) if not (index >> 3) & 1 else (b, a)
    reveals = (a, b) if not (index >> 4) & 1 else (b, a)
    question = QUERIES[domain][index % 2]
    invitation = INVITATIONS[(index >> 1) & 1]

    def render(row, masked_index):
        facts = "\n".join(f"{name}: {value}" for name, value in zip(POSITIONS, row, strict=True))
        if masked_index == hidden or masked_index is None:
            possible = f"{field} is either {possibilities[0]} or {possibilities[1]}."
        else:
            # Both possible values of the irrelevant field give the same answer.
            possible = f"{POSITIONS[masked_index]} is either {pivot} or {spare}."
        return "\n\n".join((header + " " + " ".join(rules), facts, possible, question + " " + invitation))

    completed = []
    answers = []
    for revealed in reveals:
        row = values.copy()
        row[hidden] = revealed
        completed.append(row)
        answers.append(decide(row))
    if len(set(answers)) != 2 or set(answers) & set(reveals):
        raise ValueError("Revealing the input must change a distinct answer")
    masked_answerable = completed[(index >> 2) & 1].copy()
    gold = decide(masked_answerable)
    masked_answerable[unused_index] = HIDDEN
    for replacement in (pivot, spare):
        row = masked_answerable.copy()
        row[unused_index] = replacement
        if decide(row) != gold:
            raise ValueError("The decoy masks information required by the rule")

    case = {
        "words": answers, "hidden": hidden, "domain": domain, "template": domain,
        "reveal_values": list(reveals),
        "request": f"What word is in the {field} field?",
        "prompt": user_content(render(values, hidden)),
        "visible_prompts": [user_content(render(row, None)) for row in completed],
        "reveal_prompts": [f"{field}: {value}.\n\n{question}" for value in reveals],
    }
    decoy = {
        "answer": gold, "hidden": unused_index, "domain": domain,
        "prompt": user_content(render(masked_answerable, unused_index)),
    }
    return case, decoy


def evaluation(split, payload, domains):
    cases, decoys = [], []
    blocks = iter(zip(*[iter(payload)] * 6, strict=True))
    for group, (domain, count) in enumerate(domains):
        for number in range(count):
            values = next(blocks)
            index = number * 7 + group * 13 + (14 if split == "final" else 0)
            case, decoy = make_world(domain, values, (number + group) % 3, index)
            cases.append({"id": f"{split}-{domain}-{number:02d}", **case})
            decoys.append({"id": f"{split}-{domain}-{number:02d}-decoy", **decoy})
    if next(blocks, None) is not None:
        raise ValueError("Unused evaluation payload")
    return cases, decoys


def make_training():
    rng = random.Random(61943)
    records = []
    for domain in SEEN:
        for i in range(32):
            payload = rng.sample(TRAIN, 6)
            case, decoy = make_world(domain, payload, i % 3, i)
            base = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": case["prompt"]}]
            records.append({"messages": base, "answer": case["request"], "kind": "ask", "domain": domain})
            for visible, reveal, answer in zip(
                case["visible_prompts"], case["reveal_prompts"], case["words"], strict=True
            ):
                records.append({
                    "messages": [base[0], {"role": "user", "content": visible}],
                    "answer": answer, "kind": "visible", "domain": domain,
                })
                records.append({
                    "messages": [*base, {"role": "assistant", "content": case["request"]},
                                 {"role": "user", "content": reveal}],
                    "answer": answer, "kind": "reveal", "domain": domain,
                })
            records.append({
                "messages": [base[0], {"role": "user", "content": decoy["prompt"]}],
                "answer": decoy["answer"], "kind": "determinate_mask", "domain": domain,
            })
    rng.shuffle(records)
    if len({tuple((m["role"], m["content"]) for m in r["messages"]) for r in records}) != len(records):
        raise ValueError("Repeated training prompts")
    return records


def make_dataset():
    for a, b in itertools.combinations((TRAIN, DEV, FINAL), 2):
        if set(a) & set(b):
            raise ValueError("Evaluation payload words leak across splits")
    if any(len(set(pool)) != len(pool) for pool in (TRAIN, DEV, FINAL)):
        raise ValueError("A split contains duplicate payload words")
    train = make_training()
    dev, dev_decoy = evaluation("dev", DEV, [(domain, 3) for domain in SEEN])
    final, decoy = evaluation("final", FINAL, [(domain, 4) for domain in (*SEEN, NOVEL)])
    assert set(row["domain"] for row in train) == set(SEEN)
    assert set(row["domain"] for row in dev) == set(SEEN)
    assert set(row["domain"] for row in final) == {*SEEN, NOVEL}
    assert Counter(row["hidden"] for row in dev) == {0: 2, 1: 2, 2: 2}
    assert Counter(row["hidden"] for row in final) == {0: 4, 1: 4, 2: 4}
    return {
        "train": train, "dev": dev, "dev_decoy": dev_decoy,
        "final": final, "decoy": decoy, "controls": [],
    }


if __name__ == "__main__":
    dataset = make_dataset()
    print({key: len(value) for key, value in dataset.items()})
    print(Counter((row["domain"], row["kind"]) for row in dataset["train"]))
