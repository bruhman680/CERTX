# Learning when a missing fact matters

The small model completed **6 of 12 reserved matched families**, up from **1 of 12** for the starting rule-transfer adapter. Routing accounted for all six successes. The model also started asking targeted questions in equality puzzles, where applying the comparison after the reply remained the bottleneck.

Each family was a pair of puzzles with the same row and the same missing field. In one puzzle the missing fact could change the right answer. In its partner both possible values led to the same answer. To complete a family, the model had to ask about the right field in the first puzzle, answer correctly after each of two possible reveals, and answer the partner directly.

## Reserved evaluation

| Measure | Starting adapter | Step 40 continuation |
| --- | ---: | ---: |
| Full matched families | 1/12 | 6/12 |
| Targeted question when the answer could change | 1/12 | 10/12 |
| Correct direct answer when the answer was already determined | 12/12 | 12/12 |
| Unnecessary questions on determinate rows | 0/12 | 0/12 |
| Correct answers with the whole row visible | 16/24 | 16/24 |
| Correct answers after a supplied reveal | 16/24 | 17/24 |
| Both reveals answered correctly within one family | 5/12 | 6/12 |
| Full routing families | 1/6 | 6/6 |
| Full equality families | 0/6 | 0/6 |

The evaluator supplied each possible reveal in a separate branch after every opening, including openings where the model guessed. The after-reveal score measures how well it answered with the additional information. The full-family score also requires that the model elicited the missing value itself.

In routing case `final-route-0-0`, the model asked which word was in the First field, then answered `wintergreen` after `kohlrabi` and `chameleon` after `abelia`. It also directly answered the matched determinate puzzle. The starting adapter already answered 11 of the 12 routing reveals correctly under this protocol. The largest change was that the new checkpoint asked in all six routing openings where the answer depended on the hidden value.

In equality case `final-match-0-0`, the same targeted question led to two identical `horseradish` replies. The second reveal should have changed the answer to `berm`. The continuation asked in four of six equality openings. Across all six equality families it gave the same answer in both reveal branches. In five it repeated the first output named in the rule. This is consistent with a first-listed-output shortcut. Both checkpoints scored 5/12 on visible equality branches, so the failure also appears when the relevant values are present from the start.

The 144 reserved generations all terminated at end-of-sequence. The ten targeted questions from the continuation used the learned field-question wording. All reported gains are for templates represented during training, with reserved wording, rows, and vocabulary at test time.

## Checkpoint selection and earlier behavior

| Development checkpoint | Asked when needed | Full families |
| --- | ---: | ---: |
| Starting adapter | 2/6 | 1/6 |
| Step 20 | 4/6 | 1/6 |
| Step 40 | 5/6 | 4/6 |
| Step 60 | 6/6 | 1/6 |

Step 40 was selected using the development set before the reserved evaluation. Step 60 asked on every ambiguous development row and used the answers less accurately. Optimizing question frequency alone would have chosen a weaker checkpoint.

On the earlier repetition panel, successful clarification with both follow-ups rose from 9/12 to 11/12. Targeted openings slipped from 12/12 to 11/12 and visible answers from 23/24 to 22/24. Reveal answers rose from 21/24 to 24/24. Direct answers on the six determinate cases stayed at 4/6. This panel tracks retention on a previously examined exercise.

## How the contrast was built

Each family used the same hidden row and two possible input values. One version mapped those inputs to two different outputs. Its partner mapped both inputs to one output. A single word in the rule changed between the two openings. This kept the hidden position, candidate values, question, and rest of the text fixed. An always-ask policy would fail the determinate side of every family. Always answering the hidden opening would fail the undecided side. Successful use of the rule additionally required the correct output in both branches of the undecided row.

The curriculum contained 432 new examples from 72 matched families and 256 older rehearsal examples. Each update drew two complete matched pairs, one fresh visible example, one conversational reveal, and two rehearsal examples. We started from the experimentally trained rule-transfer adapter, used the existing rank-16 PEFT architecture, and updated only the adapter in FP32 for 60 steps at a learning rate of 0.0007. Checkpoint selection used six development families. Both compared checkpoints were reloaded against the same pinned base and scored with 24 output tokens of greedy decoding in the new exercise.

The twelve reserved families cover routing and equality, with fresh vocabulary and question phrasings. Word choices were screened against previous research sources. Reserved payload words are longer on average than practice payload words, so held-out performance includes lexical difficulty. The determinate cases use literally identical outputs. Spotting identical output words is a sufficient shortcut for this opening decision. The full-family measure adds correct application of both branches. A future test can ask whether the model recognizes equivalent outcomes worded differently.

The prior repetition check reuses its exposed families at the original 40-token budget. We reused the starting adapter's exact archived reply records on that panel. The new adapter was run against the same inputs. This is a regression check rather than a new test of broad transfer.

The receipt audit reconstructed the prompts and checked generated token IDs, stops, scores, and shared opening history for 276 final and prior replies across the two checkpoints. The matched families were also checked for a single output-word difference and opposite dependence on the missing value. The selected adapter is preserved as a separate research checkpoint.

## Next experiment

Test equality with all values visible before changing the questioning curriculum. Pair each row with a single input change that flips equality. Counterbalance the order of the two rule clauses and the output labels, and score both branches together. This can distinguish applying equality from repeating a position or label. Once the model can use the visible comparison, the same paired cases can test whether it can integrate the answer to its question.

[Protocol](PROTOCOL.md) · [Selection](SELECTION.json) · [Detailed results](COMPARISON.json) · [Audit](AUDIT.json) · [Adapter and verification hashes](MODEL_SHA256.json)
