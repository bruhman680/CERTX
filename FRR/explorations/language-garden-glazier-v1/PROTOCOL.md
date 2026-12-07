# The glazier’s window and the parameter comparison

The run starts from entry 206 and the exact two-tensor overlay saved after the ribbon story. The pilot loads the pinned base model and that overlay before comparing four arms. Three copies each take six AdamW steps, one per visitor passage, with learning rate 0.00003 and global gradient clipping at 1.0. The matched passages come from the river-word and early-garden visits. Their hashes and exact text are in the pilot record. The fourth arm uses the saved checkpoint as loaded.

| Trainable slice | Parameters | Where it can act |
|---|---:|---|
| Last layer MLP down-projection | 884,736 | Writes the last layer’s transformed features back into the residual stream |
| Last layer attention output projection | 331,776 | Mixes the attention-head outputs before adding them back into the residual stream |
| Final RMSNorm scale | 576 | Changes the relative weight of existing features just before the language-model head |
| Saved checkpoint | 0 additional | Supplies the inherited comparison |

The comparison holds the training text, order, optimizer, and schedule fixed. Tensor sizes and relative update norms differ. The pilot describes these small training recipes at this checkpoint.

Six held-out sign scenarios each reverse the convention and the order of the two answer options, making four variants per scenario. The model scores the answer tokens A and B in the native chat template. Passing a whole scenario requires the warranted option to outrank the other option in all four variants. Three scenarios were used for selection and three for confirmation under the rule in PILOT.json. The older ferry prompt is a separate greedy sentinel. The three candidate files include the inheritance from entry 206 and the changed tensor for that arm.

After the A/B pilot revealed a strong letter preference, a descriptive check dropped the letters and used the same six scenarios. It recorded both greedy free replies and mean token log probabilities for two written next-action completions. The preferred completion must follow the sign mapping in both directions to pass a pair. The results describe the model’s sensitivity to these prompts. The live visit was already complete when this follow-up ran.

The visitor wrote the glazier story one turn at a time and followed details offered by the model. The visit opened a fresh in-view story at notebook entry 207 and kept the full dialogue through 221. It used the saved entry-206 weights selected by the pilot and the same seeded sampling settings as the ribbon visit. Observations were recorded after all fifteen live replies.

## Reproduce or reopen

Use the published local SmolLM2 snapshot pinned by the relevance-pairs study. Run `slice_pilot.py` with `--model`, `--explorations` pointing to FRR/explorations, and `--out` pointing to a dedicated output directory. Place FAMILIES.json beside the script. With the same arguments, `visit.py serve` reads a JSON object with a `visitor` string on each stdin line. Use `visit.py audit` for the saved visit. Use `action_check.py` with the same arguments to repeat the unlabeled comparison in a fresh copy of the pilot directory.

The serving checkpoint is identified in the visit session record and in the active research scope. Here it is the ribbon visit’s [update 003](../language-garden-trainable-wander-v1/records/updates/update-003/weights.safetensors), whose SHA-256 is also recorded in the glazier audit.
