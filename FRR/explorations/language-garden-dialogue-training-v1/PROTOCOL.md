# Dialogue practice across meaning, symbols, and language

This is a staged experiment. The selected Cloud workspace failed to prepare its executor on 6 December 2026. The examples, evaluation panel, and runner were saved as a recovery point. Training, new visits, and model evaluation are pending a usable compute environment.

Continue from the existing small-garden interaction journal. The next scene carries the model’s question about the histories of the stones into a fresh example. The full original transcript remains in its journal, and the first prompt is in NEXT_VISIT.json. If the model asks about the scene, reply to that actual question. A visitor can contribute one example, compare views, or suggest a way to check a guess. Let the conversation change subject when the model takes it elsewhere. Save exact turns and any concise notebook rendering alongside the original. A visitor-authored summary is a rendering of the context, with its authorship recorded.

## Training design

Use the pinned SmolLM2-135M-Instruct base. The earlier open visits showed that the step-40 question adapter often gave one word even with the same scene in view, while the base model produced prose and could still repeat it. Start a separate rank-8 dialogue adapter from the base. The earlier question and rule checkpoints remain available as research references.

The authored corpus contains 30 semantic, 28 symbolic, and 28 linguistic dialogues. Some are single invitations. Others include a model turn and a visitor reply before the supervised continuation. One more target uses the archived touch exchange. Its final response is a teacher example written for that scene. None of the authored targets is an observed reply from a newly trained model.

A batch has two episodes from each mode. Optimize the final assistant reply and its EOS token with equal weight per episode. Save LoRA updates at 24 and 48 steps. Keep the base weights frozen. The visitor offers possibilities and responds to the model’s contributions. The runtime imposes no response template beyond the native chat roles.

## Evidence and selection

The base and the trained candidates get up to 192 generated tokens at the same greedy settings. The earlier visitor used 96. Measure length descriptively. Track exact repeats of earlier assistant replies, whether the output reaches the cap, whether a claim matches the actual scene, and whether the reply makes a relevant move. A relevant move can be a specific question, a checkable conjecture, a correct transformation, an updated interpretation, or a new use of a word.

The development and reserve panels each have six underlying families, two per mode. Three families in each panel have two possible visitor follow-ups. Each arm receives the changed evidence in its own independent prompt. Record prompt-level accuracy and inspect whether both branches of each family succeed. Development decides the selected checkpoint. The reserve measures the selected adapter and base after that decision. Keep the live visit separate from the reserve.

The evaluation file puts the answer rubric beside each prompt for external review only. The model receives just the messages. A reviewer scores grounded and move as booleans for each reply. Reveal which body produced which reply after the rubric is applied when feasible. The selection first uses the count where both grounding and a relevant move hold, then grounding, fewer exact repeats, and fewer capped outputs. Earlier steps win exact ties. The selected trained checkpoint is a research candidate even if it scores below the base.

## Sources and resume

The pinned base contract and Python helpers live with the [relevance study](../language-garden-relevance-pairs-v1/README.md). The model files are loaded locally and verified by hash. Review the authored dialogues and frozen prompts before running. Use an empty output directory.

```sh
python run.py prepare --model /path/to/pinned/base --out /path/to/results
python run.py visit --visit-body base --name before-training --messages NEXT_VISIT.json --model /path/to/pinned/base --out /path/to/results
python run.py train --model /path/to/pinned/base --out /path/to/results
python run.py dev --model /path/to/pinned/base --out /path/to/results
python run.py select --scores /path/to/reviewed-development.json --model /path/to/pinned/base --out /path/to/results
python run.py reserve --model /path/to/pinned/base --out /path/to/results
python run.py visit --name after-training --messages NEXT_VISIT.json --model /path/to/pinned/base --out /path/to/results
```

The selection file expects one object per checkpoint key (0, 24, and 48). Each object maps evaluation case IDs to an object with boolean grounded and move fields. Later live visits take a JSON list of alternating user and assistant messages ending with the visitor’s actual next message.

[Interaction journal](../language-garden-interaction-journal-v1/INTERACTION_JOURNAL.md) · [Last recorded exchange](../language-garden-interaction-journal-v1/records/note-follow.json) · [Evaluation panel](EVALUATION.json)
