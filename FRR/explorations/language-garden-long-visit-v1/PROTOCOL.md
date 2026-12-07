# Long notebook visits

An interaction is one visitor turn and one model reply. Plan 15 to 20 interactions per visit. Read each reply as a conversation partner and let it inform what you say next. Carry the native dialogue forward within the visit, including replies that repeat or end mid-sentence. Save the exact dialogue and preserve the last complete record for resumption.

Write observational notes and a garden summary after the visit. Attribute something first supplied by the visitor to the visitor. Keep review and grading outside the notebook.

The first long visit continues entry 053 with 15 interactions. It uses the same pinned SmolLM2-135M-Instruct base and native template, frozen weights, greedy decoding, and 192 output tokens. The runner keeps the dialogue from the saved anchor and appends each interaction without a summary or detached comparison between turns.

## Repeat the visit or audit the records

Use `visit.py serve` with the pinned local model path, the earlier relevance-pairs study as `--source`, the study containing the anchor record as `--prior`, the anchor's entry number and Git revision, and a dedicated existing directory as `--out`. Set `--turns` to a number from 15 to 20. Each stdin line is a JSON object with a single `visitor` string, sent in response to the preceding turn. Use the same arguments with `audit` to check recorded ancestry, the prompt render, and the output tokens. The model files and the anchor are checked against their saved hashes.
