# Length-matched practice feedback replay

1 December 2026, America/Chicago.

Correct-answer feedback did not improve direct repetition readout on this round. The fresh prompt got 9/12, the neutral practice replay got 7/12, and the length-matched feedback replay got 6/12. The two replay arms named the same word on eleven of twelve rows. On the remaining row, `star moon star`, neutral replay named `star` and feedback replay named `moon`.

## Checks before the runs

The frozen scorer passed 14 fixtures, including quoted and Markdown-bold answers, direct subject sentences, conflicting claims, and mentions of initials or unnamed symbols. It reproduced the reviewed candidate judgments on all 47 earlier replies exactly. The pinned runtime and checkpoint checks verified the model assets and tensor digest. We verified equal token counts at each practice boundary and on all twelve full evaluation prompts before the first evaluation call.

## What changed

| Test context | Correct named word | Both sides of an answer switch correct | Correct bare replies |
|---|---:|---:|---:|
| Fresh, 77 tokens | 9/12 | 5/8 | 0/12 |
| Neutral practice replay, 254 tokens | 7/12 | 2/8 | 0/12 |
| Answer feedback replay, 254 tokens | 6/12 | 2/8 | 0/12 |

Reading any one fixed position scores 8/12. The eight switching comparisons are within-family pairs and share one row per family. The four test families each contain all three possible repeat positions.

| Test words | Fresh | Neutral | Feedback |
|---|---:|---:|---:|
| cow / hen | 3/3 | 1/3 | 1/3 |
| chalk / paint | 1/3 | 1/3 | 1/3 |
| star / moon | 2/3 | 2/3 | 1/3 |
| rice / beans | 3/3 | 3/3 | 3/3 |

Under both replay histories, the model answered `hen` on all three cow/hen rows. The fresh prompt correctly changed the answer when the repeat changed. The model answered `paint` on all three chalk/paint rows in every arm. All arms followed the correct switch on rice/beans. These different patterns across word families help explain why one aggregate score is insufficient to characterize the behavior.

## What the experiment isolates

We generated three consecutive practice replies for each of two blocks under neutral acknowledgments, then kept those actual replies fixed across replays. The test histories differed only by the replacement of three acknowledgment sentences with three correct-answer sentences. The final evaluation never reused an evaluation reply. There were 42 total calls, six practice and 36 evaluations, all ending at EOS. The model weights remained fixed.

The prior study let the model respond to each correction during practice. This follow-up holds those responses fixed to isolate feedback in the test context. Its result applies to that replay design. The contrast between fresh and replay bundles practice content and context length. It does not identify which caused the lower scores. The experiment uses two practice blocks and four held-out word families. It leaves live adaptation during practice and durable learning open.

A useful follow-up is to compare zero, one and three visible practice turns on the same fresh balanced rows. A matched-length neutral comparison can help distinguish practice content from extra context before another feedback run.

[Protocol](PROTOCOL.md) · [Frozen cases and preflight checks](INPUTS.json) · [Scores and paired comparisons](RESULTS.json)

The traces preserve every prompt, reply, token sequence and tensor receipt. Run `python replicate.py audit` with the previous study directory and pinned model available. Use `--reference` and `--model-dir` to point at different local locations.
