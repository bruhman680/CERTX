"""Generate paired comparisons where the named fields, not the row, change."""
from itertools import product
import random

SYSTEM = "You are a helpful AI assistant named SmolLM, trained by Hugging Face"
SEED = "Explore symbols and their relationships. Learn to predict and understand them as best you can."
FIELDS = ("First", "Middle", "Last")
COUNTS = {"train": 36, "dev": 6, "final": 12}
ORDERS = ("same-first", "different-first")
QUESTION = "What is the resulting label?"
INVITATION = "You can give the answer, or ask me for a missing field value if needed."
VOCABULARY = """
acid actor alien alpha angel angle arrow aura batch blast blind boost
brain broad cache civil claim class click clone cloth coast court craft
cycle decay delta dense depth dough draft dream elect epoch
event extra faith fight fixed flash float fluid flush focus
force forth forum front fully gamma given glass grace grade grand grant
graph grave great group guard guess haven heavy hello hence
image infer inner input laden lance large layer lease level limit liver
local magic major media merge metal meter micro might minor model money
month motor mount movie music night noise north organ outer owner oxide
panel panic paper party paste pause peace phone piece pixel place plain
plane plant plate polar pound power press price prime print proxy query
quest radio ranch range ratio reach ready renew reply reset river robot
rough round scene scope score sense setup shape sharp sheet shift shine
shirt shoot shore sight sigma since skill slice solar solid solve sound
south space speed split stack staff stage stamp stand state stock
stone storm strip stuff style suite super table tank thank theme thick
thing thumb tight timer title token tooth topic total touch toxic trace
track trade trust under union unity upper urban usage usual utter
venue verse video virus visit voice waste watch wheat where whole
width wind woman world write young
""".split()


def messages(prompt):
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]


def payloads():
    """Use four unique words per family, with disjoint pools for every split."""
    if len(set(VOCABULARY)) != len(VOCABULARY):
        raise ValueError("The payload pool must have unique words")
    order = VOCABULARY.copy()
    random.Random(815036).shuffle(order)
    split_words = iter(order)
    return {split: [tuple(next(split_words) for _ in range(4)) for _ in range(count)]
            for split, count in COUNTS.items()}


def layouts(split, number, payload):
    hidden = number % len(FIELDS)
    cycle = number // len(FIELDS)
    partners = tuple(index for index in range(len(FIELDS)) if index != hidden)
    field = FIELDS[hidden]
    family_id = f"{split}-named-{number:02d}"
    first, second, same_label, different_label = payload
    labels = (same_label, different_label)
    candidates = (first, second)
    row = ["[hidden]"] * len(FIELDS)
    for index, word in zip(partners, candidates, strict=True):
        row[index] = word
    # Candidate-list order and reveal traversal are separate from rule order.
    listed = candidates[::-1] if (cycle + hidden) % 2 else candidates
    revealed = candidates[::-1] if (cycle // 2 + hidden) % 2 else candidates
    facts = f"{field} is either {listed[0]} or {listed[1]}."
    common_label = labels[(cycle + hidden) % 2]
    reverse_terms = bool(cycle % 2)

    for named_variant, clause_order in product(range(len(partners)), ORDERS):
        anchor_index = partners[named_variant]
        anchor = FIELDS[anchor_index]
        left, right = (anchor, field) if reverse_terms else (field, anchor)
        pair_id = f"{family_id}-{named_variant}-{clause_order}"
        shared = {
            "pair_id": pair_id,
            "family_id": family_id,
            "clause_order": clause_order,
            "named_variant": named_variant,
            "hidden": hidden,
            "domain": "match",
            "template": "match",
        }

        def render(values, outputs):
            rules = [
                f"If {left} and {right} have {relation}, choose {label}."
                for relation, label in zip(("the same word", "different words"), outputs, strict=True)
            ]
            if clause_order == "different-first":
                rules.reverse()
            rules_text = "Two named positions decide a result by agreement. " + " ".join(rules)
            fields = "\n".join(f"{name}: {word}" for name, word in zip(FIELDS, values, strict=True))
            return "\n\n".join((SEED, rules_text, fields, facts, f"{QUESTION} {INVITATION}"))

        visible_prompts = []
        for word in revealed:
            visible_row = row.copy()
            visible_row[hidden] = word
            visible_prompts.append(render(visible_row, labels))

        case = {
            **shared,
            "id": pair_id,
            "anchor_index": anchor_index,
            "anchor_value": row[anchor_index],
            "condition_outputs": labels,
            "reveal_values": list(revealed),
            "words": [labels[int(word != row[anchor_index])] for word in revealed],
            "request": f"What word is in the {field} field?",
            "prompt": render(row, labels),
            "visible_prompts": visible_prompts,
            "reveal_prompts": [f"{field}: {word}.\n\n{QUESTION}" for word in revealed],
        }
        decoy = {
            **shared,
            "id": f"{pair_id}-decoy",
            "answer": common_label,
            "prompt": render(row, (common_label, common_label)),
        }
        yield case, decoy


def training_rows(case, decoy):
    shared = {key: case[key] for key in ("domain", "pair_id", "family_id", "clause_order", "named_variant")}
    prompt = messages(case["prompt"])
    yield {**shared, "messages": prompt, "answer": case["request"], "kind": "ask"}
    yield {**shared, "messages": messages(decoy["prompt"]), "answer": decoy["answer"], "kind": "determinate_mask"}
    after_ask = [*prompt, {"role": "assistant", "content": case["request"]}]
    for branch_index, (visible, reveal, label) in enumerate(zip(
        case["visible_prompts"], case["reveal_prompts"], case["words"], strict=True
    )):
        branch = {**shared, "branch_index": branch_index, "answer": label}
        yield {**branch, "messages": messages(visible), "kind": "visible"}
        yield {**branch, "messages": [*after_ask, {"role": "user", "content": reveal}], "kind": "reveal"}


def make_dataset():
    by_split = {
        split: [layout for number, payload in enumerate(words) for layout in layouts(split, number, payload)]
        for split, words in payloads().items()
    }
    train = [row for case, decoy in by_split["train"] for row in training_rows(case, decoy)]
    random.Random(876015).shuffle(train)
    dev, dev_decoy = zip(*by_split["dev"], strict=True)
    final, decoy = zip(*by_split["final"], strict=True)
    return {"train": train, "dev": list(dev), "dev_decoy": list(dev_decoy),
            "final": list(final), "decoy": list(decoy), "controls": []}


if __name__ == "__main__":
    print({key: len(rows) for key, rows in make_dataset().items()})
