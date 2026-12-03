# Small garden relevance-learning trial

The packaged adapter is the continuation checkpoint evaluated in this report. Load it with `HuggingFaceTB/SmolLM2-135M-Instruct` revision `12fd25f77366fa6b3b4b768ec3050bf629380bac`. The separate base files are named and hashed in `BASE_CONTRACT.json`. The previous clarification adapter is preserved at [its original study](../language-garden-clarification-adapter-v1/adapter), and the warm-start rule-learning checkpoint at [its study](../language-garden-rule-transfer-v1/adapter).

Use Python 3.12 with CPU PyTorch 2.6.0, Transformers 4.57.1, PEFT 0.18.0, Tokenizers 0.22.2, and Safetensors 0.6.2. The checked workspace interpreter is `/workspace/repeat-runtime/venv/bin/python`.

```sh
python try_model.py --base /path/to/pinned/base --prompt-file row.txt
```

Supply the row, explicit rules and question in `row.txt`. The runner adds the original garden framing. Use `--reveal` with a second user message to test the actual first reply followed by the disclosed fact. It verifies model files against the supplied hashes before inference.

The result files preserve complete messages, generated token IDs, answer scoring and both counterfactual branches. [Protocol](PROTOCOL.md) · [Comparison](COMPARISON.json) · [Report](REPORT.md)
