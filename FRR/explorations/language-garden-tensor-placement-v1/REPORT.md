# One worked example at three distances

1 December 2026, America/Chicago.

Moving the same worked example changed whether the small model answered at all. At the closest placement it copied the full test row and question in all twelve replies. At the farthest placement it named a row word in all twelve and got seven right. This is a prompt placement effect in the tested format.

## Source

The source extraction covers the shared-label price in Theorem 1.1, its uniqueness in Theorem 5.3, and the incremental bound in Proposition 5.2. The transferable distinction is between adding another copy and changing the span over which something is shared. The experiment uses token position as a controlled input variable. It does not measure a tensor price or establish a theorem about language-model attention. [Source extraction](SOURCE_EXTRACTION.md)

## 36 matched calls

Each trial placed one worked example before, between, or after two fixed archive notes. The test block stayed at the end. Every row used the same example, notes, generation settings and prompt length in all three arms. Entire prompt lengths were 192 to 194 tokens depending on the row. The token gap counts the tokens strictly between the end of the worked example and the start of the test block. We used two examples with different shapes, each assigned to two new test word families. Every test family contains all three ways to place the repeated item.

| Example placement | Gap | Correct with frozen scorer | Correct after review | Exact test echoes |
|---|---:|---:|---:|---:|
| Far | 76 | 7/12 | 7/12 | 0/12 |
| Middle | 38 | 4/12 | 6/12 | 3/12 |
| Near | 2 | 0/12 | 0/12 | 12/12 |

Every generation reached EOS. No reply gave the requested bare word. The review accepted three middle replies in the form “Answer: rake.” Two were right and one was wrong. The frozen scores are preserved separately. Far and middle each got both sides right on only one of eight within-family answer switches. The fixed First, Middle and Last copying rules would each score 8/12. Under far placement, the model named `bread` on all bread/soup rows, `rose` on all rose/fern rows, and `hoe` on all rake/hoe rows.

The largest difference was in completing the task, even though the tokens and example were the same within each group. In the near arm the worked example and test were adjacent blocks with parallel instructions. The experiment moved the example by changing which block immediately preceded the test. Token distance, adjacency and ordering are therefore bundled in this intervention. A graded distance law or a general claim that long distances help would exceed this result.

The strongest follow-up is a crossed test with a consistent answer cue after the final question, used in all three placements, alongside the original cue-free prompts. If the near arm recovers, score whether it tracks the right word or merely produces a well-formed answer. That distinguishes the copy-the-question failure from failure to select the repeat.

[Protocol](PROTOCOL.md) · [Frozen scores](RESULTS.json) · [Answer-label review](CONTENT_REVIEW.json)

Run `python placement.py audit` with the two referenced studies and pinned checkpoint present, then `python review.py audit`. The audit recomputes the frozen pairs, tokenizer offsets and scores from the raw traces. No weights were updated.
