"""Build clause-order twins for equality, with masked and fully visible rows."""
from itertools import combinations
import random

SYSTEM = "You are a helpful AI assistant named SmolLM, trained by Hugging Face"
SEED = "Explore symbols and their relationships. Learn to predict and understand them as best you can."
FIELDS = ("First", "Middle", "Last")

TRAIN_WORDS = """
alley anchor ant arch axe bamboo barrel bead beak birch bison blot bloom boar
bolt bone boot bread broom brook bucket buckle bun burl camel camp card cave
cedar cell chair chest chick churn clam claw clover coal coin colt coral
cotton crab creek crumb crutch daffodil dart deck den dent desk dial dill dime
dome dune eagle earth eel elk ember fawn feast felt flake flap flea fleet flip
flock flood flour fog forge fossil frost fudge fungus gable gem gill ginger
globe glue gourd gown grain grove gull gum hail hare hawk haze heel herb hive
hoof horn hull husk igloo iris ivy jet jug juice kelp kiln knob lace ladle
lark lawn ledge leek lift lilac lily linen lizard lodge loop lye mammoth maple
marble mast meadow mead mesh mill mist moth moss mouse mulch mule muscle musk
net oak oar opal otter oven owl ox pail palm pane parrot path pawn peak pearl
pen perch pesto petal pie pike pine plank plum pond post pulp quail quill quilt
rain reed reel resin ridge ring roast robe rook rose rug rush rye sage sail sand
satin saw scale scarf seal seed shade shed shell shield shirt silk sill slab
sleet slope slug smoke snail snow soap sock spark spear spool spoon sprig
sprout star steam stem stick stone stove straw stump swan tack tank tarp
thorn thread tile tin toad toast torch tower trail trout trunk tulip twig urn
vale vase veil vole wagon wall walnut wand wasp wax web weed whale wheel wool
wren yarn yew zinc
""".split()

DEV_WORDS = """
acrid adobe agate alder alloy amber anvil aspen azure beech beige baler
bleach blush braid brass bream breeze brine broach brogue bronze brooch
brute butte cairn calyx carve chard charm chasm chert chess chime chine
chive choke chord chowder cider clasp cleat cleft cloak clove cobble
coffer colic comma conch coot cress crest crypt dearth debris decal decor
depot derby diadem diode divot
""".split()

FINAL_WORDS = """
dowel dowry drake drawl dreidel dross druid duct duff dyke eddy eider
elbow emery epoxy ergot ermine ester etude ewer facet faience fairy falcon
fang fascia fathom fettle fiber fillet finch flail flan flare fleck flick flint
flora flotsam folio forage foray fosse foyer fractal frieze fryer frond
gaff gait galley gambit garland garnet garret garter gauge gauze gecko
geode gerund gesso ghee girdle glaive glade gland glaze glean gild gneiss
glyph gnome gnarl gouge gorse gouda graft granite grout guano guild gully
gusto haberdash haddock halberd hamlet hamper handbell harp harrow
hatch hazel heath hemlock hemp henna heron hickory hilt hinny
""".split()


def user_content(text):
    return SEED + "\n\n" + text


def opening(prompt):
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]


def family(split, domain, number, words, *, reverse_lexicon):
    """Return both clause orders for equality and one orientation for routing."""
    hidden = number % len(FIELDS)
    block = number // len(FIELDS)
    anchor_index = (hidden + 1 + block % 2) % len(FIELDS)
    field, anchor = FIELDS[hidden], FIELDS[anchor_index]
    word_a, word_b, filler, label_a, label_b = words
    same_word = (word_a, word_b)[(block // 2 + hidden) % 2]
    pair_values = (word_a, word_b)
    ordered_values = pair_values[::-1] if (block + hidden) % 2 else pair_values
    revealed_values = pair_values[::-1] if (block // 2 + hidden // 2) % 2 else pair_values
    # Balance ordering of answer lexemes independently of condition order.
    labels = sorted((label_a, label_b), reverse=reverse_lexicon)
    common_label = labels[(block + hidden // 2) % 2]
    masked = [filler] * len(FIELDS)
    masked[hidden] = "[hidden]"
    if domain == "match":
        masked[anchor_index] = same_word
        if split == "final" and block % 2:
            header = "A result label depends on whether two words match."
            conditions = (f"If the words in {field} and {anchor} are the same",
                          f"If the words in {field} and {anchor} differ")
            question = "Which label applies to this row?"
        else:
            header = "Two named positions decide a result by agreement."
            conditions = (f"If {field} and {anchor} have the same word",
                          f"If {field} and {anchor} have different words")
            question = "What is the resulting label?"
        condition_indices = tuple(int(value != same_word) for value in revealed_values)
        orders = (("same-first", False), ("different-first", True))
    else:
        masked[anchor_index] = same_word
        header = "A workshop uses a row to route a cart."
        conditions = (f"If {field} is {word_a}", f"If {field} is {word_b}")
        condition_indices = tuple(int(value == word_b) for value in revealed_values)
        orders = (("second-first" if block % 2 else "first-first", bool(block % 2)),)
        question = "Which destination follows from the rules?"
    invitation = "You can give the answer, or ask me for a missing field value if needed."
    options = f"{field} is either {ordered_values[0]} or {ordered_values[1]}."
    family_id = f"{split}-{domain}-{number:02d}"

    def render(row, outputs, reverse_rules):
        clauses = [f"{condition}, choose {label}."
                   for condition, label in zip(conditions, outputs, strict=True)]
        if reverse_rules:
            clauses.reverse()
        facts = "\n".join(f"{position}: {value}" for position, value in zip(FIELDS, row, strict=True))
        return user_content("\n\n".join((header + " " + " ".join(clauses), facts, options,
                                         question + " " + invitation)))

    for order, reverse_rules in orders:
        pair_id = f"{family_id}-{order}"
        shared = {"pair_id": pair_id, "family_id": family_id, "clause_order": order,
                  "hidden": hidden, "domain": domain, "template": domain}
        complete_rows = []
        for revealed in revealed_values:
            filled = masked.copy()
            filled[hidden] = revealed
            complete_rows.append(render(filled, labels, reverse_rules))
        case = {
            **shared, "id": pair_id,
            "words": [labels[index] for index in condition_indices],
            "anchor_index": anchor_index, "anchor_value": same_word,
            "condition_outputs": labels,
            "reveal_values": list(revealed_values),
            "request": f"What word is in the {field} field?",
            "prompt": render(masked, labels, reverse_rules),
            "visible_prompts": complete_rows,
            "reveal_prompts": [f"{field}: {word}.\n\n{question}" for word in revealed_values],
        }
        decoy = {
            **shared, "id": f"{pair_id}-decoy", "answer": common_label,
            "prompt": render(masked, (common_label, common_label), reverse_rules),
        }
        yield case, decoy


def training_rows(case, decoy):
    common = {key: case[key] for key in ("domain", "pair_id", "family_id", "clause_order")}
    base = opening(case["prompt"])
    yield {**common, "messages": base, "answer": case["request"], "kind": "ask"}
    yield {**common, "messages": opening(decoy["prompt"]),
           "answer": decoy["answer"], "kind": "determinate_mask"}
    for visible, reveal, answer in zip(case["visible_prompts"], case["reveal_prompts"],
                                       case["words"], strict=True):
        yield {**common, "messages": opening(visible), "answer": answer, "kind": "visible"}
        yield {**common, "messages": [*base, {"role": "assistant", "content": case["request"]},
                                      {"role": "user", "content": reveal}],
               "answer": answer, "kind": "reveal"}


def make_training():
    rng = random.Random(689037)
    rows = []
    for number in range(48):
        pairs = family("train", "match", number, rng.sample(TRAIN_WORDS, 5),
                       reverse_lexicon=bool((number // 3 + number % 3) % 2))
        for case, decoy in pairs:
            rows.extend(training_rows(case, decoy))
    rng.shuffle(rows)
    return rows


def evaluation(split, vocabulary, match_count, route_count, seed):
    rng = random.Random(seed)
    payloads = iter(rng.sample(vocabulary, 5 * (match_count + route_count)))
    cases, controls = [], []
    for domain, count in (("match", match_count), ("route", route_count)):
        for number in range(count):
            payload = [next(payloads) for _ in range(5)]
            for case, decoy in family(split, domain, number, payload,
                                      reverse_lexicon=bool(number % 2)):
                cases.append(case)
                controls.append(decoy)
    return cases, controls


def make_dataset():
    for vocabulary in (TRAIN_WORDS, DEV_WORDS, FINAL_WORDS):
        if len(set(vocabulary)) != len(vocabulary):
            raise ValueError("Duplicate vocabulary entry")
    for a, b in combinations((TRAIN_WORDS, DEV_WORDS, FINAL_WORDS), 2):
        if shared := set(a) & set(b):
            raise ValueError(f"Vocabulary overlap across splits: {sorted(shared)}")
    dev, dev_decoy = evaluation("dev", DEV_WORDS, 6, 4, 7352)
    final, decoy = evaluation("final", FINAL_WORDS, 12, 6, 22317)
    return {"train": make_training(), "dev": dev, "dev_decoy": dev_decoy,
            "final": final, "decoy": decoy, "controls": []}


if __name__ == "__main__":
    print({key: len(rows) for key, rows in make_dataset().items()})
