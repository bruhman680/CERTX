# Live practice and the opportunity to ask

1 December 2026, America/Chicago.

The small model received truthful feedback in two live practice conversations. It made answer attempts throughout and did not ask a task-directed question. Across twelve held-out rows, it got 6/12 right with the practice history in view and 7/12 with the same invitation in a fresh context.

| Evaluation context | Correct repeated word | Both sides of an answer-switch pair correct | Reached the cap |
|---|---:|---:|---:|
| Fresh invitation and row | 7/12 | 1/8 | 4/12 |
| Live practice history, invitation and row | 6/12 | 2/8 | 0/12 |

All evaluation replies named an in-row word under the frozen scorer. None consisted only of a correct bare word. The practice history changed seven correctness outcomes, with three gains and four losses. The eight switching comparisons are paired within families and share a row per family. Each fixed-position shortcut scores 8/12. One branch carried a long repeated explanation into the trials. The full history prompts were 322 or 674 tokens depending on the practice branch, compared with 92 in fresh prompts.

Five fresh replies included the phrase “To ask a question” but continued with assertions or repetitive narration. Neither the six practice nor the twenty-four evaluation replies contained a question mark or a request for information in the read-through. The two reflection probes were reviewed separately. In total there were 32 actual generations.
## The questions we observed

Across the six practice opportunities, the model always attempted to name a repeat. It never used the option to ask a new question, so there were no clarification turns. One conversation got all three practice rows right and carried forward nearly identical explanatory sentences. Those sentences sometimes claimed that a word appeared in the wrong positions even when the final named answer was right. The other conversation got its first row right, then picked the singleton on both later rows. After each row, the next prompt supplied its actual repeated word.

Two additional reflection calls branched from the completed practice histories without a new row or a test reply in context. Both received the final practice feedback and the same explicit invitation to ask. One answered, “What would you like to ask about the rows we just explored?” It redirected the invitation to the user. The other described itself as an assistant that answers questions. Neither asked about a word, a position, a correction or an ambiguity in the task. The second reply's self-description is an observed response, with no implication for the model's actual capability.

## What this setup can tell us

Practice was live. A new row's prompt carried the actual responses and feedback from earlier rows. Evaluation branched independently for every row from each finished history. Practice history changes the amount and content of context together. This design measures how the whole live interaction changes observable behavior with fixed weights. It does not isolate answer feedback or test weight learning. The continuing garden was separate from the run.

Every practice row supplied enough evidence to answer. An information-gap test would create a real reason to ask. For example, show `First: clay, Middle: sand, Last: [hidden]` and specify that the last word is one of the two visible words. The correct answer depends on that hidden value. Pair it with a fully visible version, let the model ask or answer, and reveal only the fact it requests when the question is specific enough. Score clarification, unsupported guesses and correct follow-through separately.

[Protocol](PROTOCOL.md) · [Scores and replies](RESULTS.json) · [Paired review](REVIEW.json)

The practice observations pin the reply they describe. The reflection scripts preserve the exact follow-up opportunities separately. Run `python live.py audit`, `python reflection.py audit` and `python review.py audit` with the prior checked studies and pinned runtime available.
