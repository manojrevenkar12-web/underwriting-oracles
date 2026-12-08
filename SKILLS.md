# SKILLS.md

Repeatable tasks. Each ends with the tests passing and the generated files current.

## Add a kind of misrepresentation

1. Add it to `MISREP` in `src/uo/config.py` and to `misrepresentation` in `configs/world.yml` (base rate, loss).
2. Give it a truth signal in `world/applicants.py` and say which documents catch and deter it in `world.yml`.
3. Write a scenario in `tests/features/document_requests.feature` for the applicant who should be asked.
4. `uv run pytest -q`, `uv run uo dev`, `uv run uo readme`.

## Add a document the validations team can ask for

1. Add it to `DOCUMENTS` and to `documents` in `configs/world.yml` (catches, deters).
2. If the reader should read it, add a layout to `render`, a branch to `read`, and the name to `reader.reads`.
3. Add reader tests: a clean document clears, a contradicting one is flagged with a reason, garbage goes to a person.

## Release a retrained document-check model

1. `uv run dvc repro` (or `uo data` then `uo train`): the run is logged to MLflow with its data hash and
   registered under the alias `candidate`.
2. Shadow, then canary, with the guardrails in `configs/designs.yml` under `release`. Promotion moves the
   alias to `production`; a rejection or rollback records the reason in the registry.
3. Never change a guardrail in the same change as the model it would judge.

## Change the renewal price logic

1. Write the rule as a scenario in `tests/features/renewal_pricing.feature` first.
2. Keep `enforce_enbp` the last step. `tests/test_renewal.py` checks it for any input with Hypothesis.
3. Run the renewal tests, then `uo dev` and `uo readme`.

## Run against a real RabbitMQ

```bash
docker run -d -p 5672:5672 rabbitmq:3
RABBITMQ_URL=amqp://guest:guest@localhost:5672/%2F uv run pytest -q -m integration
RABBITMQ_URL=amqp://guest:guest@localhost:5672/%2F uv run uo serve
```
