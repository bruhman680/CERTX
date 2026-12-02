# Learning to use a fact in a new decision

2 December 2026, America/Chicago.

The continuation learned some noncopy rule use. It guessed on all twelve hidden openings in the fresh reserve. The archived adapter often requested the right field and then repeated the given word. None of the three checkpoints completed a new clarification-and-decision family end to end.

| Fresh reserve | Pretrained base | Archived clarification | Continuation |
|---|---:|---:|---:|
| Targeted request on a genuinely ambiguous row | 0/12 | 10/12 | 0/12 |
| Correct choice with the whole row visible | 0/24 | 0/24 | 13/24 |
| Correct choice after a reveal | 0/24 | 0/24 | 12/24 |
| Correct choices for both possible reveals | 0/12 | 0/12 | 3/12 |
| Correct choice when the hidden field was irrelevant | 0/12 | 0/12 | 7/12 |
| Unnecessary requests when the hidden field was irrelevant | 0/12 | 12/12 | 0/12 |
| Targeted request followed by both correct choices | 0/12 | 0/12 | 0/12 |

The archived adapter repeated the revealed input exactly in 21/24 replies. The continuation returned both outputs correctly in two routing families and one equality family. When Middle was `dolphin`, the rule sent the cart to `elmwood`. When Middle was `canola`, it sent the cart to `fennel`. The continuation gave both correct outputs after the respective reveals. Its initial guess of `elmwood` prevented end-to-end credit.

On the untrained ordering rule, the continuation got 1/8 visible answers and 1/8 reveals right, with 0/4 correct pairs. The archived adapter asked for the right field on all four ordering openings and also asked on all four already-determined ordering controls. The four families per domain and differences in answer-token lengths limit comparisons of rule difficulty.

An independent check of the raw replies agreed with the central finding. Two base replies on already-determined controls mentioned the right label while giving contradictory or incorrect reasoning. The frozen scores stay in the table. The continuation's outputs were bare labels or lexical substitutions.

## Retention on the earlier word task

| Prior repetition reserve | Archived clarification | Continuation |
|---|---:|---:|
| Targeted requests | 12/12 | 12/12 |
| End-to-end pairs | 10/12 | 9/12 |
| Fully visible answers | 21/24 | 23/24 |
| Correct answers when the hidden field was irrelevant | 5/6 | 4/6 |

The old clarification skill largely survived. Generic instruction performance was outside this evaluation. The continuation is an experimental checkpoint, and the archived clarification adapter remains the reference for the earlier word task.

## How it learned

We continued from the archived `v4-step60` PEFT adapter on the pinned SmolLM2-135M-Instruct checkpoint. The new practice set contained 384 synthetic episodes on routing and equality. It included direct answers, clarification questions, follow-through after a reveal, and cases where the masked field was irrelevant. We rehearsed 264 episodes from the earlier corpus, including short general instructions. Each batch drew five new episodes and three rehearsal episodes. We used answer-only supervision, equal weight per reply, a rank-16 adapter, and a learning rate of 0.0007. The CPU host lacked native BF16 support. We restarted the initial slow attempt in FP32 before it had saved an adapter.

We selected among checkpoints at 24, 48 and 72 updates using the six seen-domain development families. The 72-update checkpoint gave 12/12 correct reveal answers and 2/6 paired end-to-end successes there. The archived adapter gave zero correct reveal answers and asked for the right field in 4/6 development cases. It often returned the revealed word as its answer. The new reserve opened after selection.

Every evaluation family used two possible completions. They change the correct answer without supplying it. Each reveal continues from the same actual first reply within a model. The fully visible controls measure ability to apply the rule without retrieving a fact. The determinate controls give the model enough information even when an unused field is hidden. Evaluation used independent prompt openings, greedy decoding and the same 40-token cap. The archive preserves all three models' prompts, replies and token sequences.

The reserve comprises four new families in each domain, on twelve matched decisions overall. The ordering world shares the field interface but its rule was absent from training. This is a narrow transfer experiment. The retention check repeats the old reserve and is a regression comparison. Four of its answer words occur in the new practice prompts, although the original evaluation episodes were not used for training. We kept the trained continuation checkpoint separate from the earlier adapter and the persistent garden.

A useful next training contrast pairs ambiguous and already-determined rows under the same rule and comparable vocabulary. Give equal practice to deciding whether a fact matters and applying the rule after it arrives. Select for the complete interaction.

[Protocol](PROTOCOL.md) · [Comparison](COMPARISON.json) · [Trace audit](AUDIT.json)
