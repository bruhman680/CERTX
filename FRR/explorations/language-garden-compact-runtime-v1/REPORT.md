# Compact FRR increased targeted questions on the relevance panel

With compact FRR in its system context, the step-40 small model asked about the right field on **12 of 12 ambiguous rows**. The original context and a token-matched weather appendix both yielded **10 of 12**. The new questions did not improve how the model applied an equality rule after a reply. Complete performance under exact-label scoring was 5/12 with FRR and 6/12 in each comparison arm.

## Same puzzles, three contexts

| Measure | Original context | Compact FRR | Same-length weather text |
| --- | ---: | ---: | ---: |
| Targeted question where the fact mattered | 10/12 | 12/12 | 10/12 |
| Correct direct answer on matched determinate rows | 12/12 | 12/12 | 12/12 |
| Correct answers when the full row was visible | 16/24 | 16/24 | 16/24 |
| Correct answers after the natural opening and reveal | 17/24 | 16/24 | 17/24 |
| Complete matched families | 6/12 | 5/12 | 6/12 |
| Complete equality families | 0/6 | 0/6 | 0/6 |
| Correct equality answers after a fixed question | 5/12 | 5/12 | 5/12 |

A complete family requires a targeted question, correct answers after both possible disclosures, and a correct direct answer on the otherwise matched determinate row. All outputs ended normally within the shared cap. The same-length control had the same successful families and targeted openings as the original context. Its outputs differed from the original on six of 84 generations without changing any correctness score.

## What changed in the replies

Compact FRR replaced a guess with the exact targeted question in two equality openings. On `final-match-0-1` the plain model answered `rosehip` immediately, while the FRR condition asked what word was in the First field. On `final-match-1-0` it swapped a `dragonfly` guess for the question about the Middle field. In each case both possible disclosures still elicited the same answer. The other four equality families also produced identical answers across their alternative reveals in the FRR condition.

The loss of one full routing family under strict scoring comes from one reply. After the second reveal in `final-route-2-0`, the plain model returned `collard` and the FRR model produced `colard`. Both replies ended normally. If that single spelling difference is accepted as an apparent intended label, the compact and plain conditions tie at six complete families. The exact-label endpoint was frozen before inference and retains the spelling error.

In the scripted-question diagnostic, the plain and FRR arms both got 5 of 12 equality answers and completed 0 of 6 equality pairs. The different full replies in one family were `yamkin` with the plain system text and `yamaha` with FRR, each repeated across both branches and neither a valid result label. The main failure persists when the same targeted question is supplied in all arms.

The weather arm also produced `yamaha` twice in that fixed-question family. The extra targeted questions are a difference between these three exact prompt texts on this panel. The shared error shows why raw wording changes alone are weak evidence of better use of a reveal. All three conditions used the same weights. This comparison revisits the 12 archived families and provides no new families for estimating whether the question effect generalizes.

## Setup and reproducibility

The compact treatment is the complete [repository prompt](../../prompts/compact.md) as pinned at `8377a34ee8450b34c8ad7c204a5e70054e5bdfeb`. Its literal title is **FRR compact runtime 0.2**, the operational compact implementation of conceptual FRR v0.5. [Exact copy tested](FRR_COMPACT.md) · [Previous lab brief](../language-garden-v1/LAB_BRIEF.json)

Both the FRR text and the weather prose were appended to the native system message in the same position. Both add 429 rendered tokens. Every user turn is identical across the three arms. In the natural follow-up test, each arm kept its own first reply, so assistant history could change the total follow-up input length. The fixed-question test keeps that turn identical as well. The weather prose supplies a single control for context length and position. Its wording can have effects of its own.

All three arms load the same pinned base and [step-40 adapter](../language-garden-relevance-pairs-v1/adapter). The 252 fresh local generations used greedy decoding and a 24-token output cap. The 72 plain primary transcripts and their scores reproduce the earlier archive exactly. The runner also checked that every stored input token sequence matched its transcript and that the two extended contexts add the same number of tokens wherever the conversation history matches.

From this study directory, use the Python environment and pinned base described in the [previous study](../language-garden-relevance-pairs-v1/README.md).

```sh
python run.py --model /path/to/pinned/base --out /path/to/new/output
```

[Protocol](PROTOCOL.md) · [Frozen inputs](INPUTS.json) · [Per-family comparison](COMPARISON.json) · [Plain traces](PLAIN.json) · [FRR traces](COMPACT_FRR.json) · [Length-control traces](LENGTH_CONTROL.json)
