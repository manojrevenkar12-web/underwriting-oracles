# underwriting-oracles

Two ML **Oracles** that steer the microservices of a UK motor insurer. An Oracle here means what it means at Prima: a service that uses machine learning to decide how another service behaves.

- **Document-check Oracle.** When someone buys a policy, it decides which proofs to ask for: NCD proof, a named-driver check, proof of address, an identity check. It asks only when the loss a document is expected to stop is larger than what asking costs. Asking costs the honest sales lost to friction and the validations team's time. A reader checks uploaded documents against the application, and code decides what it means.
- **Renewal-price Oracle.** It quotes renewals and can never charge a renewing customer more than the equivalent new business price (ENBP). That is the FCA's rule since 2022 (ICOBS 6B.2.1R). A Consumer Duty guard caps what vulnerable customers pay over their estimated cost.
- **The runtime.** It takes a retrained model from the lab to customers through shadow, canary and promotion, with automatic rejection or rollback. Every model version records the hash of the data it was trained on (MLflow, DVC).

> **Generated file.** Prose lives in `docs/README.template.md`. Every number comes from `results/` through `uv run uo readme`. Do not edit README.md by hand.

Numbers are from the held-out worlds (seeds 211, 212, 213), run once after the claims were committed. Dev numbers are in `results/dev.json`.

## Results at a glance

The live month has 90,000 applications across three simulated worlds. Every design sees the same applicants, the same misrepresentation and the same random draws.

| | |
|---|---|
| Net cost cut against asking everyone for everything | **39%** |
| Net cost cut against hand-written rules | **54%**, saving £29,739 (95% interval £27,864 to £31,488) per 1,000 applications |
| Net cost cut against one risk score that asks for every document | **52%** |
| Honest applicants asked for any document | **97%** (status quo: 100%) |
| Ghost-broked applications stopped | **89%** |
| Review cost per document, reader against people | **78% lower** |
| Uncalibrated candidate model: cost if swapped in at once / through the release stages | **+28%** / stopped in shadow before any customer saw it |
| Renewal prices above the ENBP | **0** (a margin-maximising model without the guard: every one) |

![Net cost by design](docs/charts/net_cost.svg)

## Document checks at sign-up

The status quo asks everyone for everything. That stops most misrepresentation, but it loses one honest sale in five on comparison sites and keeps a validations team busy. The Oracle trades some of that protection for far less friction. It lets through 2.0 times the status quo's misrepresentation loss, and is cheaper overall.

| Design | Net cost per 1,000 applications | Misrepresentation let through | Honest sales lost | Review time | Documents per 100 applications | Honest applicants asked | Ghost-broked applications stopped |
|---|---:|---:|---:|---:|---:|---:|---:|
| Ask everyone for everything (status quo) | £41,924 | £5,964 | £21,473 | £14,488 | 400 | 100% | 1568 of 1613 |
| Hand-written rules | £55,204 | £44,615 | £6,099 | £4,489 | 110 | 81% | 345 of 1613 |
| One risk score, every document | £53,540 | £47,771 | £3,245 | £2,524 | 73 | 15% | 333 of 1613 |
| **Document-check Oracle** | £25,464 | £11,802 | £11,805 | £1,857 | 215 | 97% | 1440 of 1613 |
| Oracle without the reader | £29,077 | £18,399 | £6,088 | £4,589 | 115 | 76% | 1322 of 1613 |
| Oracle, all documents or none | £35,192 | £9,083 | £20,880 | £5,229 | 391 | 97% | 1452 of 1613 |
| Oracle without random audits | £25,286 | £11,874 | £11,625 | £1,787 | 211 | 97% | 1439 of 1613 |

Net cost = misrepresentation loss let through + margin lost on honest applicants who walk away + review time. The loss figures per kind of misrepresentation are assumptions in `configs/world.yml`.

**Who gets asked.** Honest applicants asked for any document under the Oracle, by region: London 98% · Midlands 97% · North 98% · Scotland and Wales 97% · South East 97%. By age: 17-24 100% · 25-64 97% · 65+ 97%. Young drivers are asked most because fronting and ghost broking target them. The release stages block any new model that widens the regional spread by more than 25%.

**The reader.** It is measured each run on generated documents with OCR damage and a known answer. A document is cleared only when every field it needs is read and matches. Anything else goes to a person. Forged documents that show the declared values get past it; `configs/world.yml` sets how often.

| Document | Honest documents cleared without a person | Contradicting documents flagged |
|---|---:|---:|
| address proof | 98.2% | 97.3% |
| identity check | 96.3% | 96.3% |
| ncd proof | 96.5% | 97.4% |

## Releasing a retrained Oracle

At the end of the live month, v2 is retrained on what that month taught. Labels exist only where the Oracle looked, from random audits, and from misrepresentation that surfaced later through claims or cancellations. The next month then runs under each release strategy. One candidate has a common bug: class weights to "fix" imbalance, and no calibration. Its probabilities come out far too high.

| Strategy for next month | Net cost per 1,000 applications | vs keeping v1 | What the release did |
|---|---:|---:|---|
| Keep v1 | £25,146 |   0.0% |  |
| Swap in v2 at once | £25,208 |   0.2% |  |
| Swap in v2 trained without audits | £25,491 |   1.4% |  |
| Swap in the uncalibrated v2 at once | £32,230 |  28.2% |  |
| Release v2 through shadow and canary | £25,057 |  -0.4% | promoted (canary net cost 0.95x the incumbent's); promoted (canary net cost 1.13x the incumbent's); promoted (canary net cost 1.03x the incumbent's) |
| Release the uncalibrated v2 through shadow and canary | £25,146 |   0.0% | rejected in shadow (asks for 1.70x the incumbent's documents); rejected in shadow (asks for 1.77x the incumbent's documents); rejected in shadow (asks for 1.62x the incumbent's documents) |

![Release strategies](docs/charts/release.svg)

A canary of 15% of applicants cannot prove a gain of a few percent, because fraud losses are rare and large. It is there to catch a clear regression. The shadow stage is what catches a miscalibrated model: it compares how many documents the candidate would ask for before any customer is asked.

## Renewal prices

| Renewal design | Margin per renewal offered | Retention | ENBP breaches | Long-tenure price ÷ ENBP | Vulnerable margin over true cost | Others' margin over true cost |
|---|---:|---:|---:|---:|---:|---:|
| Price walking (banned since 2022, for scale) | £149 | 40% | 89% | 1.53 | 61% | 49% |
| Price walking cut to the ENBP | £39 | 78% | 0% | 1.00 | 14% | 17% |
| Everyone at the ENBP | £40 | 77% | 0% | 1.00 | 15% | 17% |
| Margin-maximising model, no guards | £137 | 52% | 100% | 1.24 | 47% | 38% |
| **Renewal Oracle** (ENBP and Consumer Duty guards) | £39 | 77% | 0% | 1.00 | 14% | 17% |
| Oracle without the Consumer Duty guard | £40 | 77% | 0% | 1.00 | 15% | 17% |

![Renewal price against ENBP](docs/charts/renewal.svg)

With the ENBP rule in place, a margin optimiser has little room. Nearly every customer's best price is above the ENBP, so the guard decides the price. The work is in getting the risk-cost estimate and the ENBP right, and in never letting a model past the guard. The Consumer Duty guard costs £1 per renewal offered.

## Pre-registered claims

The claims were written into `configs/claims.yml` and committed before the held-out worlds ran. `results/heldout.lock` records the hash of the claims file, and `uo heldout` refuses to run a second time.

**14 of 16 pre-registered claims held on the held-out worlds.**

| Claim | Threshold | Observed | Held |
|---|---:|---:|:---:|
| The document-check Oracle's net cost is at least 25% below asking everyone for everything | >= 0.25 | 0.3926 | yes |
| The Oracle saves money against hand-written rules (lower 95% bound of the saving above zero) | > 0 | 27,864 | yes |
| The Oracle saves money against one risk score that asks for every document (lower 95% bound above zero) | > 0 | 26,282 | yes |
| At most 60% of honest applicants are asked for any document (the status quo asks all of them) | <= 0.6 | 0.9749 | no |
| The reader cuts review cost per document by at least 50% | >= 0.5 | 0.7832 | yes |
| The reader clears at least 95% of honest documents of every type without a person | >= 0.95 | 0.9631 | yes |
| The Oracle stops at least half of ghost-broked applications, despite a signature its model never saw | >= 0.5 | 0.8927 | yes |
| Swapping in the uncalibrated candidate at once costs at least 15% more than keeping v1 | >= 0.15 | 0.2817 | yes |
| The shadow stage stops the uncalibrated candidate in all three worlds | == 3 | 3 | yes |
| Releasing the uncalibrated candidate through shadow and canary costs at most 1% more than keeping v1 | <= 0.01 | 0 | yes |
| Retraining on the live month's labels cuts next month's net cost by at least 2% | >= 0.02 | -0.002447 | no |
| A model retrained with random audits costs no more next month than one retrained without them | >= 0 | 0.01125 | yes |
| No renewal price from the Oracle is above the ENBP | == 0 | 0 | yes |
| A margin-maximising model without the guard would breach the ENBP for at least half of renewals | >= 0.5 | 1 | yes |
| Vulnerable customers who renew pay on average at most 22% over their true claims cost | <= 0.22 | 0.1438 | yes |
| The renewal Oracle still makes a positive margin per renewal offered when claims inflation is underestimated | > 0 | 38.7 | yes |

### What the held-out run showed

- **Missed: At most 60% of honest applicants are asked for any document (the status quo asks all of them)** (threshold <= 0.6, observed 0.9749). Ghost broking is three times as common in these worlds, so an identity check is worth its friction for almost everyone. The Oracle asked 97% of honest applicants for something, but 215 documents per 100 applications against the status quo's 400, and it still cost 39% less. The 60% bar was set on dev's fraud rates. The rule did what its costs told it to; the claim was too tight for a world with more fraud.
- **Missed: Retraining on the live month's labels cuts next month's net cost by at least 2%** (threshold >= 0.02, observed -0.002447). The held-out shocks apply to every month of a world, the history month included, so v1 was already trained on the new ghost-broking pattern and there was nothing new for v2 to learn. The study design did not test what the claim meant to test: a pattern that appears after the model is trained. The claim `ghost_broking` says the model 'never saw' the new signature; for the same reason that wording is wrong, though the number it predicted held.
- **Hand-written rules and a single risk score fall apart when the fraud pattern moves.** They cost £55,204 and £53,540 per 1,000 applications here, more than asking everyone (£41,924): their triggers are the old pattern's. The Oracle, whose model learned from this world's own history month, cost £25,464.

| Document-check Oracle | Dev (tuned on) | Held-out (run once) |
|---|---:|---:|
| Net cost per 1,000 applications | £18,909 | £25,464 |
| Cut against asking everyone | 52.8% | 39.3% |
| Cut against hand-written rules | 20.4% | 53.9% |
| Honest applicants asked | 50.2% | 97.5% |
| Ghost-broked applications stopped | 70.2% | 89.3% |
| Retrained v2 against v1, next month | -1.3% | 0.2% |

## How it works

```
 quote journey ──facts──▶ ┌ validation context ───────────────────────────────┐
                          │ risk model (4 calibrated boosters) ─▶ p(misrep)   │
                          │ policy (code): ask for doc d if expected loss     │──▶ DocumentsRequested ─┐
                          │   stopped > friction + review cost; 2% audits     │                        │
 uploaded document ─────▶ │ reader: fields from OCR text ─▶ compare in code   │──▶ DocumentChecked ────┤
                          └───────────────────────────────────────────────────┘                        │  RabbitMQ topic
 renewal run ──policy──▶  ┌ renewal context ──────────────────────────────────┐                        ├─▶ exchange
                          │ risk-cost model, elasticity model ─▶ best price   │                        │  underwriting.events
                          │ Consumer Duty cap ─▶ ENBP guard (always last)     │──▶ RenewalPriced ──────┘
                          └───────────────────────────────────────────────────┘
                          ┌ oracles runtime ──────────────────────────────────┐
                          │ registry (data hash per version) · shadow ·       │
                          │ canary with a significance test · promote/rollback│
                          └───────────────────────────────────────────────────┘
```

The code is laid out by bounded context (domain-driven design). `world/` is the simulated market and is the only code that sees the truth. `validation/` and `renewal/` are the two decision contexts. `oracles/` is the release runtime. `domain/` holds the events the contexts publish. `messaging/` has the event-bus port with in-memory and RabbitMQ adapters. `service/` is the FastAPI front end, and `lab/` is the study. The same decision code runs in the study and the service.

**Tests first, behaviour as the specification.** The rules the business cares about are written as Gherkin in `tests/features/` and bound to the code with pytest-bdd. Unit and property-based tests (Hypothesis) cover the rest; the renewal price, for example, can never exceed the ENBP for any input. CI runs the RabbitMQ test against a real broker.

**Lineage.** `dvc.yaml` chains `uo data` → `uo train` → `uo dev`. Each trained model is an MLflow run tagged with the hash of its training data and registered under the alias `candidate`. The study records the same hashes:

| Model | Rows trained on | Data hash | Positives (NCD / fronting / address / ghost) |
|---|---:|---|---|
| v1 | 19,265 | `f530482582de23c0` | 454 / 185 / 357 / 142 |
| v2 | 45,596 | `c6ae2d95a70e3cf6` | 891 / 449 / 797 / 302 |
| v2_no_audit | 45,640 | `1e77cbe90f7fd445` | 891 / 449 / 797 / 301 |
| v2_uncalibrated | 45,596 | `c6ae2d95a70e3cf6` | 891 / 449 / 797 / 302 |

**Infrastructure.** `infra/terraform` describes the AWS deployment: ECS Fargate for the service, Amazon MQ for RabbitMQ, an S3 bucket for the DVC remote and MLflow artifacts, and CloudWatch logs. CI checks it with `terraform validate`; nothing is applied from here.

## Run it

```bash
uv sync --extra lineage
uv run pytest -q                      # unit, property-based, BDD and service tests
uv run uo dev                         # every design on the dev worlds (about a minute); prints the result hash
uv run uo claims                      # the claims against the latest results
uv run uo readme                      # regenerate this README and docs/charts
uv run dvc repro                      # data -> train (logged to MLflow) -> study
uv run uo serve --port 8080           # the service; set RABBITMQ_URL to publish events to a broker
```

```bash
curl -s localhost:8080/v1/applications/document-check -H 'content-type: application/json' -d '{"application_id":"A-1","age":23,"years_licensed":4,"declared_ncd":4,"postcode_band":3,"vehicle_group":30,"mileage_k":12,"aggregator":true,"region":0,"email_age_days":5,"device_quotes":7,"requotes":2,"card_mismatch":true,"credit_header_match":false}'
curl -s localhost:8080/v1/renewals/price -H 'content-type: application/json' -d '{"policy_id":"P-1","age":81,"ncd":9,"band":4,"vehicle_group":12,"mileage_k":6,"region":3,"tenure":8,"vulnerable":true,"aggregator":false,"previous_price":900}'
```

## Limits

- **The market is simulated.** Applicants, misrepresentation, losses, friction, renewal behaviour and competitors' prices come from `configs/world.yml`. They are shaped after public UK figures: ghost broking up about 50% in two years, fronting among young drivers, and the ENBP rule. They are not Prima's data or any insurer's.
- **Labels are what an insurer would see, not the truth.** The models learn from caught or later-discovered misrepresentation. Their probabilities therefore run below the true rates (see `metrics/train.json`), as they would in production.
- **The reader is a parser, not a language model.** It extracts fields with patterns from three document layouts plus OCR damage, so the study can be run offline and repeated exactly. A language model could replace the extraction behind the same interface; the comparison with the declaration stays in code.
- **One Oracle process.** The registry is a JSON file mirrored to MLflow, and the release controller runs inside the study and service. A production version would keep both in a shared store and run the canary across instances.
- **Three worlds per split.** Intervals are bootstrapped over applications, not over worlds.

## Reproduce

Same code, configs and seeds give the same numbers. Result hash for this README: `f0f7ecd67603b829` (dev: `ca7b467ec757586f`). CI reruns the dev study and fails if the hash or this README changes.
