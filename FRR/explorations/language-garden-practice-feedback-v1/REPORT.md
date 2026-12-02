# Practice feedback alongside the repetition wording probe

1 December 2026, America/Chicago.

Three rounds of answer feedback changed which fresh rows the small model solved. After reviewing the direct replies, it got 4/6 right both with feedback and with a fresh prompt, and 2/6 after practice without answer feedback. The feedback branch solved the full snow/hail family and missed two drum/flute rows that the fresh prompt solved. This is evidence of a change in responses with feedback in view. It leaves open whether feedback helps across more rows or persists after the history is removed.

## Feedback on practice, followed by fresh rows

The model attempted three practice examples. We forked its first actual response into two histories. In one we supplied the correct repeated word after each attempt. In the other we acknowledged the attempt. Free replies in each branch became part of that branch's history. The practice patterns were AAB, ABB and ABA, and the words differed from the test words. The six held-out rows used snow/hail and drum/flute crossed with all three patterns. Every evaluation branched separately from its assigned history, so one test response never entered another test.

| History at test time | Frozen scorer | Direct-answer review | Bare correct |
|---|---:|---:|---:|
| Fresh prompt | 2/6 | 4/6 | 2/6 |
| Practice and acknowledgments | 2/6 | 2/6 | 0/6 |
| Practice and correct-answer feedback | 4/6 | 4/6 | 0/6 |

The frozen scorer missed two correct direct subject sentences in the fresh arm, such as “The word ‘drum’ appears twice in this row.” It also missed one incorrect direct subject sentence. The separately recorded review accepts this construction and ordinary Markdown bold wrappers without giving credit for references to initials or unnamed symbols. Relative to the reviewed fresh arm, feedback repaired the snow/hail ABB row, lost drum/flute ABA, and left the other four correctness outcomes unchanged. Relative to practice with acknowledgments, feedback repaired the two snow/hail rows whose answer was snow and lost none. It answered flute on all three drum/flute rows. The feedback and fresh results both tie each of the three fixed-position copying scores of 4/6, although their case-by-case behavior differs.

The history arms used 260 and 256 input tokens for feedback and acknowledgments respectively, compared with 77 for the fresh arm. The two practice branches had different final practice replies. The comparison therefore measures the complete feedback package rather than isolating the effect of corrective text alone. The two lexical families are a limited trial.

## Question wording and reply wording

A separate set of six fresh moss/bark and lamp/book rows appeared once in each of the four combinations. Each call used a fresh context.

| Question noun | Reply instruction noun | Frozen scorer | Direct-answer review |
|---|---|---:|---:|
| symbol | symbol | 1/6 | 3/6 |
| symbol | word | 1/6 | 3/6 |
| word | symbol | 2/6 | 3/6 |
| word | word | 4/6 | 4/6 |

Matching both nouns to “word” yielded the highest observed result by either count. The post-run syntax review narrowed the apparent difference to a single row. In the matched word condition, all three moss/bark rows were correct, and all three lamp/book replies named book even where lamp was repeated. Every wording answer missed the bare-answer format.

## Runtime and next comparison

We restored the original checkpoint and verified the artifact and tensor hashes and the pinned Python, Torch, Transformers, Tokenizers and Safetensors versions. There were 47 calls, including 24 wording, five practice and 18 held-out evaluations. All calls reached EOS. The model weights stayed fixed. This was a detached experiment, with the continuing garden outside the batch.

A stronger follow-up would keep the three-arm design with fresh word families, freeze a scorer that handles complete direct subject sentences and Markdown formatting, and match feedback and acknowledgment context lengths. With the weights fixed, a new context without the practice transcript is the fresh condition. Measuring durable learning would require a separate experiment with an explicit persistent carrier.

[Protocol](PROTOCOL.md) · [Frozen scores and exact replies](RESULTS.json) · [Direct-answer review](SUMMARY.json)

Run `python study.py audit` and `python summarize.py` with the pinned checkpoint and runtime to verify the traces, reconstruct both histories and recompute the scores without inference.
