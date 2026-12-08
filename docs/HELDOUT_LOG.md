# Held-out log

- **2026-12-08, during development.** A smoke script ran the document-check designs once on seed 101 under
  `heldout` shocks and printed the results next to dev. At that point the friction and loss settings were
  different and the release study did not exist. Right after it, the lost-margin figure (GBP 58 to 140) and the
  comparison-site friction (5.5% to 5% per document) were changed. The problem they addressed, the Oracle asking
  most honest applicants for documents, showed on dev as well, but the change came after held-out-style numbers
  had been seen. So seeds 101-103 were retired unused and replaced by 211-213 in `configs/lab.yml` before any
  claim was written, and the held-out shocks themselves were not changed.
- **Claims committed** in `configs/claims.yml` before the held-out run; the hash is in `results/heldout.lock`.
- **2026-12-08, held-out run.** Seeds 211-213, run once after commit be376b0 (claims pushed). 14 of 16 claims
  held; `fewer_honest_asked` and `retrain_helps` missed. The README explains both. One finding concerns the
  study itself: the held-out shocks apply to the history month as well, so the first model was trained on the
  new fraud pattern. A test of a pattern that appears after training needs a shock that starts mid-world, with
  fresh held-out seeds and its own claims.
