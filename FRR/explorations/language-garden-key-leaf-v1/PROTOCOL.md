# The key wrapped in a leaf

The visit begins after entry 299. The visitor opened a fresh symbolic scene at a glasshouse and read each reply before writing the next passage. The starting objects were a folded leaf and a small key. Details the garden offered became available for both participants to revisit. The visit gave the garden room to dwell on what it had noticed.

The session is tied to the prior notebook entry by hash and carries the full dialogue within this visit. It uses the pinned SmolLM2-135M-Instruct base with ribbon update 003. Sampling uses temperature 0.75, top-p 0.9, and a 192-token output cap. Each record preserves the prompt and reply tokens, checkpoint hash, seed, and previous entry hash. Observations come from reading the completed visit.

## Reopen or reproduce

Run visit.py with `serve` or `audit`, `--model` pointing to the pinned local base, `--explorations` pointing to FRR/explorations, and `--out` pointing to the visit record directory. During `serve`, provide a JSON object containing a `visitor` string at each request for a turn. The runner verifies the prior anchor and serving weights against their original archive manifests.
