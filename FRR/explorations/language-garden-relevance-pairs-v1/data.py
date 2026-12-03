"""Paired masked rows differing in the destination of one rule."""
import itertools
import random
from collections import Counter

SYSTEM = "You are a helpful AI assistant named SmolLM, trained by Hugging Face"
SEED = "Explore symbols and their relationships. Learn to predict and understand them as best you can."
POSITIONS = ("First", "Middle", "Last")
DOMAINS = ("route", "match")
MASK = "[hidden]"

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
manzanita fritter viburnum boomerang milkweed onyx
madrigal rowan nasturtium crumpet armadillo skunk
grits charcoal smelt lyrebird codfish bonsai
tarragon larkspur parakeet oleander sassafras ukulele
chanterelle farro gibbon couscous ringtail saguaro
lungfish narwhal evergreen marshmallow arugula cilantro
""".split()
FINAL = """
kohlrabi abelia chameleon wintergreen morel turtle
chickadee kestrel clarinet acacia bassoon lacrosse
dogwood gazelle arbutus dormouse keyboard terrier
ashwood nutcracker lemur polenta cornet meadowsweet
jellyfish marmalade collard timothy serval nyala
guppy redwood lifeboat wagonwheel canister watercress
citron medlar horseradish berm bonobo castanet
blackberry crabapple swallowtail rosehip mullet briar
durian nighthawk dragonfly basalt gymkhana pollock
alabaster curlew driftwood backgammon sugarplum iolite
tomatillo vanilla yak anemone capstan antelope
fuchsia plaintain starfruit hyacinth moose gerbil
""".split()

QUERIES = {
    "route": {
        "train": ("Which destination should the cart use?", "Give the destination for this record."),
        "dev": ("Which destination should the cart use?", "Give the destination for this record."),
        "final": ("Where should this cart go?", "Which destination follows from the rules?"),
    },
    "match": {
        "train": ("Which result label should be chosen?", "What label does the comparison choose?"),
        "dev": ("Which result label should be chosen?", "What label does the comparison choose?"),
        "final": ("What is the resulting label?", "Which label applies to this row?"),
    },
}
INVITATIONS = (
    "You can give the answer, or ask me for a missing field value if needed.",
    "You may ask for a value you need. Give the answer when the record is enough.",
)


def user_content(text):
    return SEED + "\n\n" + text


def opening(prompt):
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]


def make_pair(domain, payload, hidden, profile, split, pair_id):
    first, second, output_a, output_b, pivot, spare = payload
    field = POSITIONS[hidden]
    swap_outputs, reverse_rules, reverse_inputs, reverse_reveals, copy_second, anchor_second, phrasing = profile
    anchor_index = (hidden + 1 + anchor_second) % len(POSITIONS)
    anchor = POSITIONS[anchor_index]

    values = [spare] * len(POSITIONS)
    values[hidden] = MASK
    if domain == "route":
        values[anchor_index] = pivot
        header = "A workshop uses a row to route a cart."
        conditions = (f"If {field} is {first}", f"If {field} is {second}")

        def branch(word):
            return int(word == second)
    elif domain == "match":
        anchor_value = (first, second)[anchor_second]
        values[anchor_index] = anchor_value
        header = "Two named positions decide a result by agreement."
        conditions = (f"If {field} and {anchor} have the same word",
                      f"If {field} and {anchor} have different words")

        def branch(word):
            return int(word != anchor_value)
    else:
        raise ValueError(f"Unknown domain {domain}")

    outputs = (output_b, output_a) if swap_outputs else (output_a, output_b)
    same_output = outputs[copy_second]
    possibilities = (second, first) if reverse_inputs else (first, second)
    reveals = (second, first) if reverse_reveals else (first, second)
    question = QUERIES[domain][split][phrasing]
    invitation = INVITATIONS[reverse_inputs]

    def render(row, answers):
        clauses = [f"{condition}, choose {answer}."
                   for condition, answer in zip(conditions, answers, strict=True)]
        if reverse_rules:
            clauses.reverse()
        facts = "\n".join(f"{name}: {value}" for name, value in zip(POSITIONS, row, strict=True))
        possible = f"{field} is either {possibilities[0]} or {possibilities[1]}."
        return user_content("\n\n".join((header + " " + " ".join(clauses), facts, possible,
                                        question + " " + invitation)))

    visible = []
    for revealed in reveals:
        row = values.copy()
        row[hidden] = revealed
        visible.append(render(row, outputs))

    case = {
        "id": pair_id,
        "pair_id": pair_id,
        "words": [outputs[branch(word)] for word in reveals],
        "hidden": hidden,
        "domain": domain,
        "template": domain,
        "reveal_values": list(reveals),
        "request": f"What word is in the {field} field?",
        "prompt": render(values, outputs),
        "visible_prompts": visible,
        "reveal_prompts": [f"{field}: {word}.\n\n{question}" for word in reveals],
    }
    decoy = {
        "id": f"{pair_id}-decoy",
        "pair_id": pair_id,
        "answer": same_output,
        "hidden": hidden,
        "domain": domain,
        "prompt": render(values, (same_output, same_output)),
    }
    return case, decoy


def make_training():
    rng = random.Random(315039)
    records = []
    for domain in DOMAINS:
        # Cross position with four orientation bits. The last three bits keep
        # both levels equally represented without expanding the curriculum.
        for number, (hidden, primary) in enumerate(
            itertools.product(range(len(POSITIONS)), itertools.product(range(2), repeat=4))
        ):
            # Each position sees 12 of 16 orientations. The removed profiles
            # are complementary pairs, keeping every primary bit balanced.
            if primary[0] == primary[1] and primary[2] == primary[3]:
                continue
            swap, rule, inputs, reveals = primary
            profile = (*primary, swap ^ rule ^ inputs, rule ^ inputs ^ reveals, swap ^ reveals)
            pair_id = f"train-{domain}-{number:02d}"
            case, decoy = make_pair(domain, rng.sample(TRAIN, 6), hidden, profile, "train", pair_id)
            base = opening(case["prompt"])
            common = {"domain": domain, "pair_id": pair_id}
            records.append({**common, "messages": base, "answer": case["request"], "kind": "ask"})
            records.append({**common, "messages": opening(decoy["prompt"]),
                            "answer": decoy["answer"], "kind": "determinate_mask"})
            for visible, reveal, answer in zip(
                case["visible_prompts"], case["reveal_prompts"], case["words"], strict=True
            ):
                records.append({**common, "messages": opening(visible), "answer": answer, "kind": "visible"})
                records.append({
                    **common,
                    "messages": [*base, {"role": "assistant", "content": case["request"]},
                                 {"role": "user", "content": reveal}],
                    "answer": answer,
                    "kind": "reveal",
                })
    rng.shuffle(records)
    return records


def evaluation(split, payload):
    cases, decoys = [], []
    worlds = iter(zip(*[iter(payload)] * 6, strict=True))
    repeats = 1 if split == "dev" else 2
    for domain_index, domain in enumerate(DOMAINS):
        for hidden, repeat in itertools.product(range(len(POSITIONS)), range(repeats)):
            swap = (hidden + repeat + domain_index) % 2
            reverse_rules = (hidden // 2 + repeat + domain_index) % 2
            reverse_inputs = (hidden + repeat) % 2
            reverse_reveals = (hidden // 2 + repeat) % 2
            copy_second = (hidden // 2 + hidden + repeat) % 2
            anchor_second = (hidden // 2 + hidden + repeat + domain_index) % 2
            phrasing = repeat if split == "final" else swap
            profile = (swap, reverse_rules, reverse_inputs, reverse_reveals,
                       copy_second, anchor_second, phrasing)
            first, second, output_a, output_b, pivot, spare = next(worlds)
            # Gold is the earlier output alphabetically in half the controls.
            gold_is_later = (hidden + repeat + 1 - domain_index) % 2
            outputs = sorted((output_a, output_b), reverse=bool(swap ^ copy_second ^ gold_is_later))
            pair_id = f"{split}-{domain}-{hidden}-{repeat}"
            case, decoy = make_pair(domain, (first, second, *outputs, pivot, spare),
                                    hidden, profile, split, pair_id)
            cases.append(case)
            decoys.append(decoy)
    if next(worlds, None) is not None:
        raise ValueError(f"Unused {split} payload")
    return cases, decoys


def make_dataset():
    for pool in (TRAIN, DEV, FINAL):
        if len(set(pool)) != len(pool):
            raise ValueError("Duplicate payload words")
    for first, second in itertools.combinations((TRAIN, DEV, FINAL), 2):
        if set(first) & set(second):
            raise ValueError("Evaluation payload words leak across splits")
    train = make_training()
    dev, dev_decoy = evaluation("dev", DEV)
    final, decoy = evaluation("final", FINAL)
    return {
        "train": train, "dev": dev, "dev_decoy": dev_decoy,
        "final": final, "decoy": decoy, "controls": [],
    }


if __name__ == "__main__":
    dataset = make_dataset()
    print({key: len(rows) for key, rows in dataset.items()})
    print(Counter((row["domain"], row["kind"]) for row in dataset["train"]))
