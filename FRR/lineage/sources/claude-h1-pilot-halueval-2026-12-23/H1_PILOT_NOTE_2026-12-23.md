# H1 pilot on HaluEval general (Claude, 2026-12-23) — scoped note

**Origin.** Thomas relayed a ChatGPT-lineage chain (swarm synthesis -> pre-registration v0.2 -> audit -> v0.3 scorer). I reviewed each pass (chat only), then ran the one thing none of them had: contact with labeled data. Thomas gave a full go-ahead to do so unsupervised.

**Data.** HaluEval `general_data.json` (RUCAIBox/HaluEval, fetched from raw.githubusercontent): 4507 ChatGPT responses, human label hallucination yes/no (815 yes, 18%). Caveat: queries are Alpaca-style and the "hallucination" label is broader than factual error (e.g. a refusal to make a chart is labelled yes). Not FActScore-style atomic facts.

**Pre-registration.** `PREREG_H1_PILOT.md` was written and hashed (sha256 f5f0acf7...) before any scorer output was computed. Scorer = v0.3 as pasted, unchanged, with its known issues stated in advance. Direction fixed a priori (low fiber = hallucination).

**Result (held-out n=2254, seed 0). Registered outcome: the gate does not beat rivals; it is at or below chance.**
| scorer | AUC |
|---|---|
| min_fiber | 0.472 (95% CI 0.441–0.502) |
| mean_fiber | 0.445 |
| C_num / C_struct / C_symb | 0.496 / 0.455 / 0.417 |
| LR on 3 fibers (fit on cal) | 0.565 |
| length / log-frequency | 0.545 / 0.552 |
| random / min_fiber shuffled labels | 0.485 / 0.505 |
AUC(min) − AUC(best rival=LR) 95% CI [−0.148, −0.036]: min-fiber is credibly worse than the best rival. Length-matched reweighting leaves this unchanged (min 0.475). Gate: pass rate 0.925 (inside [0.05,0.95] but near the edge); false pass on hallucinated 0.908.
Meaning (scoped): **these three regex features, as written, carry little signal for this label on this data.** The pre-registered demotion applies: descriptive only. Not tested: scalar confidence (no logprobs), factual-error-only labels, any model-internal version of the fibers, other datasets.

**What the CI does not say.** The LR rival's 0.565 means the raw features hold a little signal in a *fitted, non-min* combination, which is what the 'floor-before-average' claim needed to beat; here it does not. One dataset, one split seed (seed sensitivity not run), v0.3 features crude.

**Exploratory (post-hoc, labelled; not part of the claim).** A regex for refusal/"as an AI language model" phrases gets AUC 0.587, above every pre-registered scorer; 29% of hallucinated vs 12% of non-hallucinated responses contain such phrases. C_symb with direction flipped (high=bad) gives 0.562 on all data. Flipping after seeing data is not allowed by the registration, so these are leads only. They suggest the label here partly tracks instruction-following/refusal, not just fact errors.

**Previous sanity check (chat, not committed):** on five hand-written strings v0.3 ranked a long true answer below a degenerate repetition loop (length effects in C_struct/C_symb; sentence-initial capitals counted as entities in C_num).

**Failures worth keeping.** (1) My first import run failed because `python -I` removes the script folder from the path (no effect on results). (2) The unit test in v0.3 as pasted does not run (undefined helpers) and is vacuous by construction.

**Next contact, if wanted.** Seed-sensitivity of the split; dataset with factual-only atomic labels (FActScore human annotations if fetchable); fit-and-hold-out of fibers inside a model (needs an open-weight model, not available here).

Nothing in Codex's branches was touched. No claims about ζ*, τ, N or the CERTX constants are made or changed by this note.
