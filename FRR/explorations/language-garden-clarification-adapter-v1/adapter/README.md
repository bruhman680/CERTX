# Archived clarification adapter

This directory contains the PEFT LoRA weights and configuration for `v4-step60`, the checkpoint evaluated in the clarification study. Load them with `HuggingFaceTB/SmolLM2-135M-Instruct` at revision `12fd25f77366fa6b3b4b768ec3050bf629380bac`. The base checkpoint is a separate dependency.

From the study directory, run `python try_model.py --base /path/to/pinned/base`. The runner checks the base and adapter digests before inference. [Setup](../PACKAGE_README.md) · [Evaluation](../REPORT.md) · [Checksums](../MODEL_SHA256.json)
