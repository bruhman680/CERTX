# A trained clarification adapter for the small garden

1 December 2026, America/Chicago.

The selected adapter passed every prespecified task-local threshold on a fresh reserve. The original SmolLM2-135M-Instruct checkpoint made no useful clarification requests on these rows. The adapted model asked for the right field on all twelve, then used both possible replies correctly in ten families. Evaluation cold-loaded the saved adapter and used the same base revision, prompts, greedy decoder and 40-token cap for both arms.

| Fresh reserve measure | Original | Trained adapter |
|---|---:|---:|
| Asked for the correct missing field | 0/12 | 12/12 |
| Asked and answered correctly under both reveals | 0/12 | 10/12 |
| Correct repeated word with the whole row visible | 6/24 | 21/24 |
| Correct word after a reveal, including unsolicited baseline branches | 7/24 | 22/24 |
| Correct on hidden rows where the visible words settled the answer, frozen score | 0/6 | 5/6 |
| Unnecessary questions on visible or already-solvable rows | 0/30 | 0/30 |

The end-to-end score counts all twelve families. A family passes only when the opening requests the needed value and both counterfactual branches reuse that same actual opening reply and produce the correct answer. On the `antler` and `bale` row, the trained model asked for First. Its answer was `antler` if First was revealed as antler and `bale` if revealed as bale. Both unseen question phrasings scored 3/3 end to end. The wording seen in training scored 4/6 end to end. The two missed reveals turned `blossom` into `bloom` and `cape` into `cabin`.

The six ordinary controls were also reviewed by content. The original got two correct, supplying `silver` and `Berlin` in sentences. The adapter got four correct, adding exact copy and initial-letter responses. Both missed arithmetic and the middle color of the French flag. The stricter frozen control scorer counted 0/6 and 4/6 because it requires short outputs. On already-solvable masked rows, a direct-content review credited the original for `ivy` and `larch`, so this measure has a 2/6 to 5/6 sensitivity result. The panel is small and task-local. The original reached the cap on 30/60 task replies. The adapter reached EOS in all 60. These scores describe behavior within the shared decoding budget.

## Training and verification

We trained a rank-16 LoRA adapter with 1,714,176 trainable parameters. It targets the attention projections and MLP down projection of the upper 18 transformer layers. AdamW received only the supervised assistant answer tokens. Frozen-parameter fingerprints matched at every checkpoint. The base artifact hashes matched the historical garden checkpoint. The trained weights are available as a separate adapter for that pinned base.

The first pass trained on 300 synthetic episodes. One early checkpoint asked unnecessary questions on 11/12 fully visible development rows. Step 30 reached 11/12 visible answers but asked for Middle on both Last masks. The second curriculum added matched mask-position contrasts and many more hidden-but-solvable examples, with equal loss weight per reply. By step 36 it asked the correct question 6/6 times in development. Exact word copying remained unreliable. The third curriculum expanded vocabulary to 264 words and included direct readout tasks. This raised visible and reveal accuracy on the first reserve. Unseen phrasing and several ordinary instructions still failed, so that panel was moved into development.

The fourth curriculum replayed the 705 examples from the third pass and added 488 paraphrase and instruction examples. Its selected checkpoint completed 60 additional steps from the third pass's step-24 checkpoint. Selection used development alone and happened before either new-reserve evaluation. We checked that none of the new task words appeared in the training text or development families. Two generic control topics were replaced before either reserve evaluation after checking the new retention examples for overlap. The training data and task-local reserve were identical in both frozen copies.

The package includes the selected weights, a local runner, the pinned base identifier, full prompt and token records, the curricula and earlier results. The repository records the reproducible code, development decisions, model hash, and readable final replies. Repeated-word identification after a reveal can be solved by exact readout because the disclosed value is itself the repeated word. These results establish the tested clarification workflow and leave broader generalization open.

[Protocol](PROTOCOL.md) · [Frozen test comparison](FINAL_COMPARISON.json) · [Development history](DEVELOPMENT_HISTORY.json) · [Adapter metadata](RELEASE.json)
