# Practice did not reliably teach the named-field comparison

The same-row reserve kept the words and the repeated value fixed while swapping the named comparison partner. The step-40 starting adapter and the trained step-48 adapter each got **1 of 48** paired switches right. A successful switch requires both labels to be correct on the identical completed row under the two rules. Both adapters completed **0 of 12** full families. Step 48 kept the archived routing result and regressed on archived repetition.

## Whole-row results

| Measure | Starting step 40 | Trained step 48 |
| --- | ---: | ---: |
| Correct fixed-reveal labels | 49/96 | 46/96 |
| Correct on both sides of a named-partner switch | 1/48 | 1/48 |
| Completed all eight conditions within one family | 0/12 | 0/12 |
| Targeted questions in natural dialogue | 16/24 | 4/24 |
| Correct direct answers on determinate layouts | 24/24 | 24/24 |
| Full natural-dialogue families | 0/6 | 0/6 |
| Archived routing, complete families | 6/6 | 6/6 |
| Archived repetition, complete question and follow-up families | 11/12 | 8/12 |

Training changed which answers came out. The starting adapter copied the first-listed label on 89 of 96 fixed-reveal trials. Step 48 did so on 44. Step 48 changed its reply across four same-row partner switches, up from one for step 40. It reversed both correct labels on three of those four switches. The reserve labels were short and the fixed-reveal replies ended with EOS, so the weak performance is visible in its chosen labels.

In `final-named-09`, the unchanged completed row is First `graph`, Middle `graph`, and Last `thumb`. With the different-word clause first, step 48 correctly gives `timer` for Middle versus First and `epoch` for Last versus First. After First changes to `thumb`, the correct pair of labels reverses. The model repeats `timer` and `epoch` in that same order. One correct partner switch can therefore coexist with a failed response to the next reveal in the same family.

The archived routing test retains 12/12 reveal answers and 6/6 complete families. On archived repetition, targeted questions increase from 11/12 to 12/12 while correct reveal answers fall from 24/24 to 20/24. The small selection panels caught a development routing loss at step 72 and still did not predict step 48's reserve repetition loss.

## Checkpoint selection

| Checkpoint | Correct development partner switches | Correct development labels | Routing completed | Repetition completed |
| --- | ---: | ---: | ---: | ---: |
| Starting step 40 | 0/24 | 24/48 | 3/3 | 2/6 |
| Step 24 | 2/24 | 25/48 | 3/3 | 3/6 |
| Step 48 | 2/24 | 26/48 | 3/3 | 2/6 |
| Step 72 | 1/24 | 25/48 | 2/3 | 3/6 |

No checkpoint completed all eight conditions in any development family. Steps 24 and 48 passed the development retention floors, and step 48 won the individual-answer tie breaker. The archive contains the exact evaluated step-48 weights as a separate research checkpoint. Step 40 remains the reference for this line of work.

## Removing the unused field

The separately frozen six-family probe removed only the field the rule never names. It preserved both named fields, the printed rules, the candidate values, the scripted question, both reveal messages and the gold labels. The starting adapter went from 24/48 to 25/48 individual answers and from 0/24 to 1/24 correct partner pairs. Step 48 went from 22/48 to 21/48 individual answers and stayed at 0/24 correct partner pairs. Neither completed a family in either view.

The shortened view omits a different field for each partner, so those two probe prompts no longer share an identical completed row. This measures an externally selected view and bundles a change of length and positions with the omission. In this format, removing the unused row entry was insufficient for reliable comparison. [Omission probe](SCOPE_PROBE.json)

## A separate comparison and mapping check

An adaptive diagnostic used the step-40 adapter on four reserved families, with the two parts of the decision asked separately. When asked for the relation between the named words, it returned the repeated word from the row on every call. It gave zero correct `same` or `different` answers across 32 generations and 16 distinct prompts. When given the relation explicitly with the two clauses, it returned the label from the first clause on every call. This was correct 16/32 times and correct on both branches of zero paired switches.

The two probes changed the request and reply format, so they describe behavior under those prompts. They point to two practical checks for the next curriculum. The model needs to answer the named comparison directly, then use a stated relation to select an output regardless of order. Each move can be verified before they are combined. [Component prompts and replies](COMPONENT_PROBE.json)

## Practice design

Start from the step-40 relevance adapter on the pinned SmolLM2-135M Instruct base. The prior step-96 adapter improved clean equality and lost on the irrelevant-repeat, routing, and repetition checks. Step 40 serves as the starting point for this separate study. [Prior study](../language-garden-equality-practice-v1/REPORT.md)

The practice and test families compare a focal field with either of the two other fields. Each revealed word repeats one of those other values, so every completed row contains exactly one repeat. In each crossed pair the underlying facts and the two labels stay fixed. Only the compared partner changes, and the correct output changes with it. Reversing the clause order leaves the correct result fixed. An underlying family earns all-eight credit for two values, two partners, and two clause orders.

Each batch used four examples of one completed record, crossed over the partner and clause order, together with two routing and two repetition rehearsal examples. Each family appeared in two batches with opposite reveals and opposite delivery modes, once with the row visible and once with a value supplied after the field question. The 36 practice families supply the 72 updates. Candidate checkpoints are steps 24, 48 and 72. Only the rank-16 adapter received updates. The base fingerprint matched at all three saves.

An independent fixture audit checked the rules against their gold labels, each one-label determinate counterpart, both clause orders, and each same-row partner switch. All 216 payload words were distinct across the new families and encoded as single tokens with or without preceding space. Three payload words occurred in older clarification training. No complete opening or visible test prompt appeared in current training. The main test uses a fixed grammar and a three-field layout.

Selection used six new development families and two previously exposed development panels. The routing panel contains three cases and the repetition panel six. The parent was measured on all three panels. The floors cover completed exercises, targeted requests and correct reveal answers. Archived task reserves were compared after selection on their original prompts and budgets.

The primary reserve has 12 underlying families and 96 follow-up generations. The same scripted field question precedes both alternative reveals in each layout. This isolates responding to the reveal. The natural-dialogue subset was frozen as the first six reserve families and keeps each model's actual opening in the follow-up. The native template and greedy decoder were identical across checkpoints. The new and routing panels have a 24-token generation cap, and the earlier repetition panel retains its 40-token cap.

## Reproduce or inspect

The [earlier relevance study](../language-garden-relevance-pairs-v1/README.md) describes the pinned base and Python environment. In this directory use an empty local output path.

```sh
for phase in prepare train select final; do
  python run.py "$phase" --model /path/to/pinned/base --out /path/to/results
done
```

[Protocol](PROTOCOL.md) · [Frozen inputs](INPUTS.json) · [Development selection](SELECTION.json) · [Scores](COMPARISON.json) · [Adapter hashes](MODEL_SHA256.json)

To reproduce the observer checks, use the same paths after the main run.

```sh
python scope_probe.py freeze --out /path/to/results --split final > /path/to/results/SCOPE_INPUTS.json
python scope_probe.py measure --out /path/to/results --split final --checkpoint both --model /path/to/pinned/base > /path/to/results/SCOPE_PROBE.json
python component_probe.py --model /path/to/pinned/base --parent ../language-garden-relevance-pairs-v1 --out /path/to/results
python audit.py --out /path/to/results --model /path/to/pinned/base
```

The receipt audit reconstructed the inputs and decoded the saved outputs for 1,150 fresh generations, including both probes. Every reply ended at EOS. It also checked the underlying row and opposite gold labels of the whole-row switches. [Audit](AUDIT.json)
