# Paired equality practice helped on clean rows and failed with a distractor

The step-96 adapter completed **3 of 12** reserved equality families after a supplied opening question, up from **0 of 12** for the starting step-40 adapter. It also completed those same three families in natural dialogue. Adding an irrelevant repeated word to the unused field erased the family-level gain and lowered individual answer accuracy below the starting checkpoint on that challenge. The trained adapter gave up performance on both archived regression panels.

## Reserved results

| Measure | Starting step 40 | Trained step 96 |
| --- | ---: | ---: |
| Clean equality after a fixed question, complete across both rule orders | 0/12 | 3/12 |
| Clean equality after a fixed question, individual answers | 25/48 | 34/48 |
| Clean equality with all fields visible, complete across both rule orders | 0/12 | 4/12 |
| Clean equality with all fields visible, individual answers | 20/48 | 35/48 |
| Clean equality in natural dialogue, complete across both rule orders | 0/12 | 3/12 |
| Targeted questions on ambiguous equality layouts | 13/24 | 24/24 |
| Correct direct answers on determinate equality layouts | 24/24 | 23/24 |
| Distractor equality, complete across both rule orders | 0/12 | 0/12 |
| Distractor equality, individual answers | 22/48 | 17/48 |
| Fresh routing, complete families | 0/6 | 0/6 |
| Archived routing, complete families | 6/6 | 4/6 |
| Archived repetition, targeted question and both follow-ups correct | 11/12 | 7/12 |

A single family earns full equality credit only if both possible revealed values yield the right label in both rule orders. Those four responses are related observations. Across the 48 clean fixed-reveal answers, first-listed responses fell from 43 to 23. Correctness differed by clause order in 12 of 12 baseline families and six of 12 trained families.

## A move that worked and where it broke

In `final-match-07`, the model needs to compare the hidden Middle field with the Last field, which contains `etude`. The starting adapter repeated whichever label was listed first. The trained adapter asked for Middle and correctly chose `druid` after `fascia` and `handbell` after `etude`, in both rule orders. It also answered the matched determinate cases directly.

The challenge put `fascia` into the unused First field. Now both completed rows contain a repeated word. Only one has matching values in the named Middle and Last fields. The trained adapter answered `handbell` after both possible reveals, in both rule orders. Across the full challenge, the trained model's accuracy when the two named fields differed fell from 20/24 on clean rows to 4/24 with the distractor. When the named fields matched, it went from 14/24 to 13/24. That pattern is consistent with relying on or being distracted by a repeat outside the named fields. The test measures the behavior without identifying the underlying computation.

On the earlier routing panel, the continuation still asked for the correct field and answered the determinate counterpart on all six. Correct replies after the reveal fell from 12/12 to 9/12. Errors include both a misspelling and an output outside the supplied labels. On earlier repetition, it asked the right question on all 12, up from 11, while individual follow-up accuracy fell from 24/24 to 19/24. Asking and using the answer moved in different directions. All 942 new replies stopped normally. [Transcript audit](AUDIT.json)

## Checkpoint selection

| Development checkpoint | Fixed-reveal full families | Fixed-reveal individual answers |
| --- | ---: | ---: |
| Starting step 40 | 0/6 | 12/24 |
| Step 32 | 3/6 | 17/24 |
| Step 64 | 4/6 | 20/24 |
| Step 96 | 4/6 | 21/24 |

Step 96 won the prespecified tie breaker on development branch accuracy. It is archived as a separate research checkpoint. The next test recorded in the research index pairs the same row with changes to the named fields while keeping repetition fixed, and checks retention alongside the new skill.

## What the practice changed

Each new training family has two candidate values and two output labels. One value matches the named anchor and one differs. Switching the order of the rule clauses leaves the answer for each value fixed. A batch presents both values in both orders for a single family, then adds a matched asking/direct-answer pair, a routing example, and a rehearsal example from an older exercise. The family is visited once in visible form and once with the model receiving the value after a question. The target is the resulting label or field question.

The new curriculum defines 576 equality examples across 48 families. Its rehearsal pools provide 216 routing and 256 older examples. Each update uses eight examples and updates the existing rank-16 LoRA parameters of the step-40 relevance checkpoint at learning rate 0.0004. The pinned 135M-parameter base ran in FP32. The trainer checked the frozen weight fingerprint at each checkpoint. The three candidate checkpoints were evaluated on development rows, including six equality families and four routing families. Selection was recorded before the main reserve was read by the model.

The 12 main reserve equality families have two clause orders each and two revealed values per order. A family earns primary credit only if all four answers are correct after the same scripted field question. This scores use of the incoming word separately from producing the question. The natural dialogue test uses each model's actual first reply. To complete a natural family, both rule orders must elicit a targeted question, give both follow-up answers correctly, and answer their matched determinate counterparts directly. Fresh routing is a separate six-family panel.

An independent fixture check validated the written rules against each expected label, the single-rule-label differences in determinate counterparts, and the mirrored clause orders. No entire development or reserve prompt occurred in current training. Some reserved words occurred in older rehearsal, so novelty here is in the rows and combinations. The main equality rows have a distinct filler in the unused field, making an anywhere-in-the-row repetition cue sufficient. The distractor test changes only the unused field so both possible completed rows have a repeated word. It preserves the named comparison and correct answers and was frozen as a separate panel before development scores.

This compares the complete training intervention against its starting adapter. It does not isolate paired batching from training exposure, rehearsal or the random seed. Both checkpoints use the native system context and the same greedy decoder with a 24-token cap for the new tasks. The earlier repetition regression keeps its archived cap of 40.

## Reproduce or inspect

The run uses the preceding [relevance study](../language-garden-relevance-pairs-v1/README.md) for its pinned model files, tokenizer, template, and evaluation helpers. In this directory, start with an empty local results path.

```sh
python run.py --model /path/to/pinned/base --out /path/to/results prepare
python challenge.py --out /path/to/results prepare
python run.py --model /path/to/pinned/base --out /path/to/results train
python run.py --model /path/to/pinned/base --out /path/to/results select
python run.py --model /path/to/pinned/base --out /path/to/results final
python challenge.py --model /path/to/pinned/base --out /path/to/results evaluate
```

[Protocol](PROTOCOL.md) · [Checkpoint selection](SELECTION.json) · [Main and retention comparisons](COMPARISON.json) · [Distractor traces](CHALLENGE_RESULTS.json) · [Adapter hashes](MODEL_SHA256.json)
