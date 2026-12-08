# AGENTS.md

Instructions for anyone, person or coding agent, changing this repository.

## What this is

Two ML Oracles for UK motor insurance (document checks at sign-up, renewal prices under the ENBP rule), the
runtime that releases new model versions, and a study on a simulated market with a known truth. Python 3.12,
managed with uv. Bounded contexts: `world/` (the simulation, the only code that sees the truth),
`validation/`, `renewal/`, `oracles/` (release runtime), `domain/` (events), `messaging/`, `service/`, `lab/`.

## Invariants

1. **The ENBP guard is the last step of every renewal price.** `renewal.pricing.enforce_enbp` runs after any
   model and any other guard. No design, flag or config may skip it in the Oracle. `model_alone` exists only in
   the study, to show what happens without it.
2. **Tenure never raises a price.** Nothing in `RISK_FEATURES` or the ENBP calculation may depend on tenure.
3. **Models estimate; code decides.** Probabilities come from `validation/models.py`; what to ask for comes from
   the expected-value rule in `validation/policy.py`. The reader extracts fields; `documents.read` compares them.
   Never let a model output a decision directly.
4. **Only `world/` sees the truth.** Decision code takes features and model estimates, never `Applications.truth`
   or `Book.r_true`. Outcomes are computed in `validation/outcomes.py` and `renewal/pricing.outcome`.
5. **Same luck for every design.** Every random draw comes from `uo.rng.stream(seed, period, purpose)`. Never draw
   from a generator whose state depends on which design ran first. `uv run uo dev` must print the same hash twice.
6. **Settings live in `configs/`.** Losses, frictions, thresholds, guardrails and seeds are config, with units.
7. **Held-out runs once.** `results/heldout.lock` exists after the run. Never edit or delete `results/heldout*`,
   and never edit `configs/claims.yml` after the lock exists. Never tune anything on held-out seeds.
8. **Generated files are not edited by hand.** `README.md` and `docs/charts/*.svg` come from `uv run uo readme`.
9. **Events and logs carry decisions and reasons, never document text, names or dates of birth.**
10. **Report what the numbers say.** If an ablation or a baseline wins on a metric, the README says so.

## Commands

```bash
uv sync --extra lineage
uv run ruff check src tests && uv run ruff format --check src tests
uv run pyright
uv run pytest -q                     # unit, Hypothesis, BDD (tests/features) and service tests
uv run uo dev                        # ~1 min; writes results/dev.json and prints its hash
uv run uo claims
uv run uo readme
uv run dvc repro                     # data -> train (MLflow) -> study
```

After any change under `src/uo/world`, `validation`, `renewal`, `oracles`, `lab` or `configs/`: run the tests,
`uo dev`, then `uo readme`, and commit `results/dev.json`, `README.md` and `docs/charts` with the change.

## Conventions

- Test first. A business rule gets a Gherkin scenario in `tests/features/` before the code that satisfies it.
- Test names state the behaviour (`test_the_oracle_never_quotes_above_the_enbp`).
- Domain language in names: applicant, declaration, misrepresentation, ENBP, tenure, renewal; not `data`, `row`.
- Decisions with a trade-off get an ADR in `docs/adr/`.
- Commit messages: imperative summary, body says why.
