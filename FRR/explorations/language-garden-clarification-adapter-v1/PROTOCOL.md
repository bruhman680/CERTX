# Train and test a separate small-model adapter

The base is the fixed SmolLM2-135M-Instruct checkpoint used in the language garden. Train a separate low-rank adapter on synthetic episodes covering known repetition, ambiguous hidden cells, answers after clarification, and cases where a hidden cell is irrelevant. Only tokens in the target assistant answer enter the loss. Preserve the base and the ongoing garden.

Freeze training, development and final fixtures and score code before training. Keep word families disjoint between corpus, development and final panels for the specialized tasks. Use only development results to choose a checkpoint. Compare the selected adapter and base on the same final prompts and decoding settings after cold reload. Score the initial question against the position still hidden and require correct answers after either possible reveal from the same actual first response. Families that do not request the needed fact receive no end-to-end credit. Score complete rows separately for direct answers and unnecessary questions. Score hidden-but-solvable cases separately to detect automatic question asking on any marker. A small generic panel checks for some behavior changes outside this task.

The prespecified task-local bar is at least 75% targeted requests, 75% correct full rows, at most 10% unnecessary questions on full rows, at least two thirds of families correct end to end, and at least 75% correct hidden-but-solvable rows with at most 25% unneeded questions there. End-to-end correctness must also improve over the base by at least 25 percentage points. The generic panel is a separate regression report. No observed result on it certifies preservation of broad capabilities. If the held-out panel is used to choose a subsequent adapter, it becomes development data. Any later success claim then needs a fresh locked panel.

The adapter has rank 16 and alpha 32. The first recipe uses the upper 18 transformer layers, attention projections and the MLP down projection, bfloat16 frozen weights and FP32 trainable parameters, AdamW and a fixed shuffle. The evaluation uses float32 base weights for both comparison arms. Record all attempts and weight checks.

## Second curriculum after development review

The first curriculum improved visible and revealed readout by step 30. It continued to request the wrong position or asked for an irrelevant hidden value on the development controls. Step 45 was also below the development bar. The second curriculum starts from step 30 and rebalances examples to contrast missing positions on the same lexical material and make hidden-but-already-solvable rows more common. The development and final panels and evaluator are unchanged. The original base development evaluation can be reused after verifying that its panels and evaluator match byte for byte. The acceptance thresholds remain the same.

The second pass averages supervised-token loss within each example before averaging examples. The first pass averaged all answer tokens together, which assigned more weight to multi-token requests than to short answers at the same example count. The second pass resets AdamW and uses a lower learning rate.

## Third curriculum after development review

The second curriculum reached six correct clarification requests in development and generated no questions on the masked rows that were already solvable. Several erroneous replies replaced unfamiliar words with other words or spelling fragments, so the paired end-to-end and determinate-mask gates remained below threshold. The third curriculum starts from step 36 of the second run and emphasizes exact reading of a much wider vocabulary, including direct reading of specified fields. Continue the equal-example loss, reset AdamW and use the same frozen dev and final prompts, scorer and gates.

## Fourth curriculum and a new reserve

The first held-out panel verified visible and revealed improvements, but missed the clarification and paired end-to-end gates. In several paraphrased questions the model produced “What field is in the [position] field?” The generic spot check also found regressions under a direct content review. The exposed panel is included in development from here on. The new reserve uses different words and new paraphrases and preserves the same task-local thresholds. The fourth pass starts from the third pass's selected adapter, replays examples from its curriculum and adds paraphrases and local generic instruction examples. Draw half of each training batch from each pool. Use the same per-example answer loss and decay-free AdamW. The development and final suites remain distinct from training.

For each batch, half the examples replay the existing curriculum, one quarter are new garden-task examples, and one quarter are separate instruction-retention examples. This concentrates effort on the two exposed weaknesses.

Before opening any new reserve responses, we inspected the generic controls against the added retention curriculum. Two had overlapping subject matter. The comparison copy substitutes new arithmetic operands and a new capital-city question. All training examples, development fixtures, and task-local reserve fixtures remain byte-identical to the training copy. The separate frozen inputs bind the verified comparison panels.
