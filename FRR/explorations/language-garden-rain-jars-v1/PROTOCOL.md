# The rain jars and the candidate weight comparison

The visit begins after entry 221. The four arms are the saved serving checkpoint and the three existing glazier candidates. Each weight file was checked against the glazier pilot and its original archive. Each arm was loaded into the same pinned SmolLM2 base before inference. The MLP down-projection arm changes 884,736 parameters, the attention output arm changes 331,776, and the final RMSNorm arm changes 576. These counts describe the original matched six-step updates. This comparison reads those weights without running another optimizer step.

## Fresh sign scenes

The six scenes in FAMILIES.json each hold the observed cue and intended pair of actions fixed. A case can reverse which action the cue calls for, reverse the order of the current legend, or include a conflicting use of the cue at a different place. Crossing these factors gives eight variants per scene. The prompt contains the legend and the scene. The candidate action sentences are scored separately.

For each sentence, the model scores its mean token log probability. The difference between the action scores is measured in nats per token. Within a matched mapping pair, the half-difference of the action-score differences estimates sensitivity to the change in mapping. The half-sum estimates a baseline preference for one action. Looking at both respects the model's preexisting preferences for wording and actions. These are descriptive scores for the completions, with sentence lengths recorded. Each scenario must pass both mapping directions under either legend order to count as stable, separately for the clear context and the competing convention context.

The open-reply check uses the twelve clear scenarios with the original legend order, two mappings per family. The model gives short greedy replies on the same prompts and without seeing the two continuations. All generations and label-free score rows are in COMPARISON.json. The selection rule requires a gain in stable families and preserves inherited successes under both context conditions. The serving checkpoint won this comparison by default once every updated arm tied its coverage. The story is an observation following that selection.

## Reopen or reproduce

Run compare.py with `--model` set to the pinned local model, `--explorations` set to FRR/explorations from the repository, and `--out` set to the run directory. Keep FAMILIES.json beside compare.py. The runner resolves the weight files from the ribbon and glazier archives by their saved hashes. Run visit.py with the same arguments and `serve` to continue a saved visit, or `audit` to verify the journal records. The visitor supplied one JSON object with a `visitor` string per turn. The live story used a fresh opening, the full dialogue within the visit, and the same seeded sampling protocol as the glazier visit.

The saved serving checkpoint is [ribbon update 003](../language-garden-trainable-wander-v1/records/updates/update-003/weights.safetensors). The previously tested MLP, attention output, and norm snapshots are in [the glazier study](../language-garden-glazier-v1/records/candidates/). The rain-jars archive contains the exact 15 live exchanges and the full comparison.
