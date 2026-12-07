# A trainable notebook visit

The queue opens after entry 191. Its first story, *The ribbon on the basket*, was told one passage at a time. The visitor read each reply before writing the next passage, so an offered detail could change the story. Each visit follows the fifteen-to-twenty interaction cadence and has its observations written afterward. This visit used fifteen interactions.

The inference process loaded the hash-pinned SmolLM2-135M-Instruct model into a separate working copy. Two existing tensors were made trainable, the final transformer block's MLP down-projection and the final normalization weight. Together they hold 885,312 parameters. The declared objective is next-token prediction on visitor-written prose. An initial round read eight passages already in the journal, followed by an update every five live exchanges using those five visitor passages. Each passage took one AdamW step at a learning rate of 0.00003 with gradient clipping at 1.0. The training receipts carry the exact text, gradient norm, loss, and checkpoint ancestry.

The visitor gave the model a fresh conversational opening linked in the journal to entry 191 and then carried the full current visit in the native template. Live replies used seeded sampling with temperature 0.75, top-p 0.9, and a 192-token cap. The conversation records name the precise weights and seed used for each reply. The tabletop movements in model replies are part of the fiction.

After the visit, the starting weights and the final checkpoint faced three fresh prompts under the same greedy settings. These spot checks show where a few responses changed. The live comparisons combine changes in sampling, conversational pacing, and weights.

## Recover the model and visit

The instruction model revision and base artifact hash are in [SESSION.json](records/SESSION.json). Each checkpoint contains two replacement tensors for that exact base. Apply the tensors from [the final checkpoint](records/updates/update-003/weights.safetensors) by their full parameter names, checking names and shapes before copying them. The [final training receipt](records/updates/update-003/TRAINING.json) records the expected checkpoint hash. Earlier checkpoints are in the same updates directory.

The runner is [wander.py](wander.py). Its `serve` and `audit` modes accept `--model` for the pinned local snapshot, `--explorations` for the repository's FRR/explorations directory, and `--out` for the record directory. Put the runner, [QUEUE.json](QUEUE.json), and [PROBE.json](PROBE.json) together. During `serve`, send one JSON object with a `visitor` string when prompted. Reuse the original run directory to resume a saved turn after interruption. The published audit checks that the archived visit has a complete ancestry, each dialogue and output tokenization matches its record, and all four weight snapshots match their training receipts.
