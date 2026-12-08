# 0004 Two percent of applicants are asked for everything

## Context
Once the Oracle decides who is checked, labels exist mainly where it looked. A new fraud pattern it does not
look for stays invisible, except through claims and cancellations that surface later.

## Decision
A random 2% of applicants are asked for every document, whatever the model says. The audit draw is keyed by the
application id, so it is reproducible. These labels go into the next retrain.

## Consequences
Audits cost money in the month they run: on dev, the Oracle without audits is about 2% cheaper. Their value
shows only when the world changes. The held-out worlds introduce a ghost-broking pattern the first model never
saw; claim `audits_help` tests whether audits pay for themselves there.
