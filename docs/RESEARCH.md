# Research context

This project supports Faris Ali Javed's PhD research interest: **trustworthy, human-centred AI for IT service management and cyber-secure digital public services**.

## Research questions it explores
- Can an explainable triage assistant reduce first-line handling time without reducing analyst trust?
- How should confidence and evidence be presented so analysts accept, edit, or reject suggestions appropriately (avoiding automation bias)?
- When must a system abstain and route to a human (e.g. security incidents, low confidence)?

## Evaluation plan
1. Baseline: rule-based classifier (this repo) measured on synthetic labelled tickets.
2. Compare with TF-IDF + logistic regression; report accuracy, macro-F1, and calibration.
3. Analyst study: accept/edit/reject rates and time-to-triage with vs without evidence display.
4. Error analysis by category, especially Security false negatives (safety-critical).

## Limitations
Rule-based matching misses paraphrases and context; confidence is heuristic, not calibrated probability. No real ticket data is used.
