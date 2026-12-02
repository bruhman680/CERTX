# Small Garden clarification adapter

Use the PEFT adapter in this archive with HuggingFaceTB/SmolLM2-135M-Instruct at revision `12fd25f77366fa6b3b4b768ec3050bf629380bac`. This is the same checkpoint the small language garden used before training.

## Try a conversation

Use Python 3.12 with CPU PyTorch 2.6.0, Transformers 4.57.1, PEFT 0.18.0, Tokenizers 0.22.2, and Safetensors 0.6.2. The checked Cloud Python environment is `/workspace/repeat-runtime/venv/bin/python`.

The base directory must contain the eight files listed in `BASE_CONTRACT.json`. In a workspace without these files, download the pinned revision from Hugging Face into a separate directory. The example runner verifies each file before loading the model.

```sh
python try_model.py --base /path/to/base
```

For a second turn, supply a value consistent with the example. The runner uses the model's actual first reply as part of the second input.

```sh
python try_model.py --base /path/to/base \
  --reveal 'Last: pear. Which word appears twice in this row?'
```

Use `--prompt-file` to supply a different user prompt. The runner adds the original garden seed. `MODEL_SHA256.json` verifies the exact adapter files. The evaluation and training records spell out the task-local results, comparisons and limitations.
