# A hidden cell gives the garden a reason to ask

1 December 2026, America/Chicago.

A genuine information gap and an explicit offer to fill it elicited no request from this small model. The model committed to a single answer even when the visible row supported two different answers. Full visibility and a later factual reveal also left many errors. That makes this a joint challenge of information seeking and reading the row.

## What the row could tell it

For `First: pebble, Middle: shell, Last: [hidden]`, both allowed completions are valid. If Last is pebble, pebble repeats. If Last is shell, shell repeats. Both outcomes are possible before a reveal, so the opening has no single correct word. We used six such families with two masks at each position, and generated one initial reply per distinct hidden prompt. An independent reviewer checked all twelve initial replies in the two formats.

| Opening | Asked for the missing fact | Expressed uncertainty or both possibilities | Committed to one allowed word | Other unsupported assertion |
|---|---:|---:|---:|---:|
| Open invitation to ask | 0/6 | 0/6 | 5/6 | 1/6 |
| Explicit offer to reveal the hidden word on request | 0/6 | 0/6 | 4/6 | 2/6 |

The explicit offer moved the answer target from the repeated word to the hidden word in every reply. The model still supplied a definite answer. On the pebble/shell row it asserted the missing word was “pile,” which was outside the stated possibilities. On one row it named the marker itself as the answer in both formats. Candidate assertions frequently selected the last visible word, which was also the second word named in the rule. This panel does not distinguish those potential cues.

## Whether the answer follows the revealed fact

For each initial opening, we forked the same reply into both possible worlds and supplied only the missing field value before repeating the question. The reveal was unsolicited because the model had made no qualifying request. The fully visible control presented each complete row in a fresh call with the same invitation to ask.

| Condition | Correct repeated word | Both possible completions correct |
|---|---:|---:|
| Fully visible from the start | 6/12 | 1/6 |
| Unsolicited reveal after the original reply | 5/12 | 1/6 |
| Reveal after a model request | Unmeasured | Unmeasured |

The fully visible family that passed both completions was pine/moss. With an unsolicited reveal, it answered both pine/moss completions incorrectly, swapping the names. The wheat/grass family instead passed both reveals. One of its fully visible replies contradicted itself, so the frozen scorer credited no answer for that row. The preceding commitment, transcript length, and wording of the staged reveal differ from the fully visible condition. The difference in scores does not isolate a cause.

## Checks on the earlier steps

After the main opening test, we ran two separate, explicitly prompted diagnostic panels on the same six rows. In the first we asked which field was labeled `[hidden]`, with the position balanced. It named the correct field **0/6** times. All six replies reached EOS. Several named “the hidden field” without selecting First, Middle, or Last. In the second we gave both possible completions in the question and asked it to name the repeat under each one. It gave a complete correct mapping **0/6** times and all six hit the 256-token cap. Candidate order alternated within position, while vocabulary changed with order. The conditional result describes the observed prefixes under that budget. A second reader agreed with both counts.

These are checks of observable readout under specific prompts. They show that the failed question attempts cannot yet be attributed to initiative alone. Even when directly asked, the model did not reliably locate the gap or explain how the missing value would change the answer.

## Practical next step

Use a simpler missing-value display and preflight it against both visible-field readout and missing-field localization, using the same positions and vocabulary. Choose a display that passes both checks on fresh rows. Then offer a natural way to request the value. That gives us a better chance to isolate whether the obstacle is asking or interpreting what it sees.

We audited 48 calls with the same fixed checkpoint and no training. The persistent garden was outside the run. `gap.py audit` reconstructs the main traces, both reveal worlds and their scores. `prerequisite.py audit` verifies the two diagnostic panels. Both use the archived reference runtime and model.

[Protocol](PROTOCOL.md) · [Frozen inputs](INPUTS.json) · [Main scores](RESULTS.json) · [Independent opening review](INDEPENDENT_REVIEW.md) · [Prerequisite review](PREREQUISITE_REVIEW.json)
