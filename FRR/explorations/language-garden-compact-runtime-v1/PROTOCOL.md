# Compact FRR prompt comparison

Compare the exact repository compact runtime derived from FRR v0.5 with the original SmolLM system message and with a neutral appendix of identical native prompt token length. Both appendices occupy the same slot after the unchanged identity and before the user turn. The neutral appendix is descriptive weather prose, with no task guidance. There is one neutral text. Its content may have effects of its own.

Use the pinned step-40 relevance adapter and its frozen SmolLM2-135M base. Use the same 12 archived routing and equality families, native template, greedy decoder, scorer, and 24-token output limit. Run all three conditions fresh, then confirm the original system arm reproduces the recorded step-40 outputs and scores. This is a controlled revisit of the previous panel. There is no new training or checkpoint selection.

Primary outcome is full-family success. Require a targeted question on the ambiguous opening, correct answers for both alternative reveals after that opening, and a correct direct answer on the matched determinate case. Report changes by family and separately by template. Report opening, visible, reveal, determinate and stop counts as supporting measures. Judge any effect descriptively at this panel size.

On the six equality families, also generate both reveal answers after the same scripted, canonical field question in all three conditions. This diagnostic fixes the opening text to separate responding to the new fact from the effect of a changed first reply. The fixed question is supplied by the harness and earns no primary credit.
