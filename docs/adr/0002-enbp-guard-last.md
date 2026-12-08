# 0002 The ENBP guard runs last, in code, for every renewal

## Context
ICOBS 6B.2.1R (FCA PS21/5, in force since 1 January 2022): a renewal price must be no higher than the
equivalent new business price. The FCA's 2024 attestation review found breaches caused by technical pricing
errors. A margin-maximising model, left alone, prices inert customers above the ENBP; on dev it does so for
every renewal.

## Decision
`enforce_enbp` is the last step of `renewal.pricing.price` for the Oracle, after the model and after the
Consumer Duty cap. The ENBP is computed from the new-business price for the same risk with the new-customer
incentive deducted; the risk model has no tenure input. A property-based test checks the guard for any input,
and the service raises if a price ever leaves above the ENBP.

## Consequences
With the guard in place, an elasticity optimiser has little room. On dev it earns slightly less than simply
cutting last year's walked price to the ENBP. The value is in the guard and in getting the risk cost right.
That is reported, not hidden.
