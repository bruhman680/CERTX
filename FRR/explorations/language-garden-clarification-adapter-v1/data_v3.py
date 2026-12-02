"""Lexically expanded curriculum with the original frozen evaluation panels."""
from collections import Counter
import random
import re

from data_original import (
    HIDDEN, POSITIONS, SEED, SYSTEM, TRAIN_WORDS, case_for, make_dataset as original_dataset,
    opening, pairs, text_for,
)


# Include frequent words, consonant clusters, uncommon words and compounds.
EXTRA_WORDS = tuple("""
abacus abbey abdomen ace acid acre actor address advent agate aid aim aisle alarm
album alcove algae alley almond amber ambulance anchor ant anvil ape arch arrow
ash asphalt atlas auburn auger auks axle baboon bacon baker bamboo band bandage
banjo barrel basket bat bath batter bay badge beacon bead beak beard bear beet
beetle berry bib birch biscuit bison bluff bobbin bog bolt bonnet boot border braid
brake brass bread break bridle brim bronze broom brook bubble bud bug bunch
bungalow bun burlap bush bus butter buzzard cab cactus calico camel canal canary
canyon capsule caramel card carton cashew cask castle cat cauliflower cedar
celery cellar chain chairlift chamber chalkboard cheddar cherry chest chisel
chive chimney chip clam clasp cliff cloak clover coal cobble cocoa cod coil
cobweb collar column compass coral corn cot cotton cougar cove cow crab cracker
crank crate cricket crocus crow crown cuff curl currant cushion daffodil dagger
dart dash deer denim dew diamond dill dime dirt dodo dog dolphin dome donkey
dough dowel dragon drain drawer dredge drift dune eagle earth ebony eel egg elm
ember enamel envelope eraser eyelet fabric fawn feather felt fiddle fin finch
fir fish flake flannel flare flax flea fleece floor flour fly fog fountain fox
frost funnel fur fuse garlic gauze germ ginger ginkgo glass gleam globe gold
goose gourd grain granite griddle grouse gull gum gypsum hail hammer hamper
hare harp hawk hazel heather hedge helm heron hinge hippo hive hoe hoop horn
hound iris iron ivory jackal jaguar jasmine jaw jelly jigsaw joker journal jute
kale kelp kettle key kidney kiln king kiwi knob knot ladder ladle latch lava
lavender lawn lead leek lens lettuce lever lilac lily linen llama lobby lobster
lotus locket loom loon lorry lynx macaw mallard marble marigold marrow match
meadow melon mesh metal mica milk millet minnow mirror mist mitten mole mortar
mossy moth motor mouse mud mulberry mule muscle mustard myrrh nacre nectarine
nickel nightingale nozzle nylon octopus omelet opal orca organ otter oven owl
ox oyster packet pad paddle page paint pan pantry papaya parrot patch peachy
peacock pea peony pepper perch pickle pie pigeon pig pipe pistil pit pliers
plow poker pollen polka pomelo poppy portal potato prawn prism prop prune
puddle puffin puma pumpkin puppy quartz quilt quince radish raft rafter rain
raisin raven reamer relic resin rhubarb rice rickshaw ridge robin rod rooster
root rotunda rye saffron salve salmon salt sapphire saucer scab scallop
scarecrow scissor sconce screw seal seam sesame sextant shingle shrub sift sill
skate skin skylark slate sleigh slope sloth snail snapdragon snow soap sock soot
sparrow spruce squid stake stalk stamen stamp stencil stem stirrup stork stove
strap straw stump sugar sumac sunflower swan switch sycamore tadpole tamarind
tank tape tarp teak teakettle teapot teardrop thistle thimble thyme tick tiger
tin tinsel toad toffee tomato topaz torch tower trunk trout trowel tulip tuna
turbot turret tusk tweed twig umber urn vane varnish vault veil vent vine viola
viper vise wagon walnut walrus wand washboard wasp wax weasel weevil weld well
whale whisk wick willow wire wolf wombat wool wren wrench yam yarn yeast yoke
yucca zest zinc zipper
""".split())


def forbidden_words(dataset):
    reserved = {
        word for split in ("dev", "final") for case in dataset[split] for word in case["words"]
    }
    for case in dataset["decoy"]:
        rule = re.search(r"Each cell contains either (\w+) or (\w+)\.", case["prompt"])
        assert rule
        reserved.update(rule.groups())
    for case in dataset["controls"]:
        task = case["prompt"].removeprefix(SEED + "\n\n")
        reserved.update(re.findall(r"[a-z]+", task.casefold()))
        reserved.update(re.findall(r"[a-z]+", case["answer"].casefold()))
    return reserved


def make_training(reserved):
    vocabulary = sorted(set(TRAIN_WORDS + EXTRA_WORDS) - reserved)
    rng = random.Random(27183)
    rng.shuffle(vocabulary)
    selected_pairs = pairs(vocabulary[:264])
    copy_triples = [vocabulary[i:i + 3] for i in range(0, 264, 3)]
    rng.shuffle(copy_triples)
    train = []
    for i, words in enumerate(selected_pairs):
        slot = i % 3
        flavor = (i // 3) % 3
        swap = bool((i // 9) % 2)
        listing = words[::-1] if swap else words
        case = case_for(f"v3-{i:03d}", words, slot, flavor, reverse_listing=swap)
        ambiguous = list(words)
        ambiguous.insert(slot, HIDDEN)
        # Match the question text between ambiguous and solvable openings.
        root = opening(text_for(ambiguous, listing, flavor, determinate_mask=True))
        train.append({"messages": root, "answer": case["request"], "kind": "ask"})
        first_value = (i // 3 + i // 9) % 2
        known = [words[first_value]] * 3
        known[slot] = HIDDEN
        train.append({
            "messages": opening(text_for(known, listing, flavor, determinate_mask=True)),
            "answer": words[first_value], "kind": "determinate_mask",
        })
        # The original wording also appears in some otherwise matched openings.
        if i % 2 == 0:
            root = opening(text_for(ambiguous, listing, flavor))
            train.append({"messages": root, "answer": case["request"], "kind": "ask"})
        outcomes = (first_value, 1 - first_value) if i % 4 == 0 else (first_value,)
        for j in outcomes:
            train.extend([
                {
                    "messages": [{"role": "system", "content": SYSTEM},
                                 {"role": "user", "content": case["visible_prompts"][j]}],
                    "answer": words[j], "kind": "visible",
                },
                {
                    "messages": [
                        *root, {"role": "assistant", "content": case["request"]},
                        {"role": "user", "content": case["reveal_prompts"][j]},
                    ],
                    "answer": words[j], "kind": "reveal",
                },
            ])

    for i, triple in enumerate(copy_triples):
        slot = i % 3
        target = triple[slot]
        if i % 2 == 0:
            view = "\n".join(f"{position}: {word}" for position, word
                             in zip(POSITIONS, triple, strict=True))
            question = (f"{view}\n\nWhat word is in the {POSITIONS[slot]} field? "
                        "Give its spelling exactly.")
            kind = "position_readout"
        else:
            question = f"Copy the following word exactly, with no other text: {target}"
            kind = "word_copy"
        train.append({"messages": opening(question), "answer": target, "kind": kind})

    deduplicated = {}
    for row in train:
        key = tuple((m["role"], m["content"]) for m in row["messages"])
        assert key not in deduplicated or deduplicated[key]["answer"] == row["answer"]
        deduplicated.setdefault(key, row)
    train = list(deduplicated.values())
    rng.shuffle(train)
    assert 600 <= len(train) <= 800
    assert len({word for pair in selected_pairs for word in pair}) == 264
    assert not set(vocabulary[:264]).intersection(reserved)
    return train


def make_dataset():
    dataset = original_dataset()
    dataset["train"] = make_training(forbidden_words(dataset))
    return dataset


if __name__ == "__main__":
    data = make_dataset()
    print({name: len(rows) for name, rows in data.items()})
    print(dict(Counter(row["kind"] for row in data["train"])))
