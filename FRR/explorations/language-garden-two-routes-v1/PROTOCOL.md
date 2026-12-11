# The letter that traveled twice

The visit starts after entry 269, with the folded letter still open. Its two routes grew from the earlier folded-letter weave and the user's pasted exploration of Qwen's four-direction square. The visitor read each reply and wrote the next passage around what the garden offered. The characters move through the story using touchable signs and landmarks. The narrative leaves the observations and the exact comparison outside their dialogue.

The notebook opens a fresh prompt view tied to the prior entry and carries the full dialogue within this visit. It uses the pinned SmolLM2-135M-Instruct base with ribbon update 003. The sampling settings are temperature 0.75, top-p 0.9, and a 192-token output cap. Each entry stores the prompt and output tokens, seed, parent hash, and checkpoint. The scope records the last complete turn.

The independent four-corner example in [WEAVE_CHECK.md](WEAVE_CHECK.md) enumerates all sixteen possible start and step pairs on the square. That deterministic table examines what a change of turn convention does to the two paths. The notebook replies describe the garden's behavior as a story participant. They are observations of the complete dialogue.

## Reopen or reproduce

Run visit.py with `serve` or `audit`, `--model` pointing to the pinned local model, `--explorations` pointing to FRR/explorations in the repository, and `--out` pointing to the visit record directory. In serve mode, send a JSON object with a `visitor` string at each requested turn. The runner links the previous record and applies the saved checkpoint by hash. Generate the exact compass table by running `python weave_check.py` in a copy of the study directory.
