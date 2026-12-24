# H1 pilot pre-registration (written BEFORE any scorer output was computed)
Data: HaluEval general_data.json (RUCAIBox/HaluEval, GitHub), 4507 ChatGPT responses, human label hallucination yes/no (815 yes).
Split: seeded (0) random 50/50 calibration / held-out. Calibration used only for fitted rivals and thresholds.
Features: v0.3 C_num, C_struct, C_symb as pasted (unchanged; known issues noted beforehand: length effects, sentence-initial capitals).
Direction (fixed a priori, not flipped after seeing data): LOWER fiber score => predicts hallucination. AUC reported as-is; <0.5 means it points the wrong way.
Pre-registered scorers (all reported): min_fiber, mean_fiber, each single fiber, logistic regression on the 3 raw fibers (fit on calibration), output length (words), mean log unigram frequency (from calibration split), random score, min_fiber on shuffled labels (should be ~0.5).
Rival direction (length, frequency, LR): chosen on calibration split (favours rivals).
Scalar confidence: not available in this data -> not tested.
Success for the claim 'min beats rivals': paired bootstrap (2000) 95% CI of AUC(min)-AUC(best pre-registered rival, chosen on held-out max) excludes 0 on the positive side.
Matched control: held-out re-weighted so label groups have equal length-bin counts (10 deciles of words); report AUC again.
Gate (spec v0.3): theta_floor = 5th pct of min_fiber among calibration non-hallucinated; theta_spread = 95th pct of sigma among calibration hallucinated; report held-out pass rate and miss rates. Pass-rate range [0.05,0.95].
Exploratory (labelled post-hoc, not part of the claim): anything else.
