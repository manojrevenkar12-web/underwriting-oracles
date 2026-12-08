# 0001 Models estimate; code decides

## Context
A document request costs an honest sale one time in twenty on comparison sites, and review time. Missing a
misrepresentation costs hundreds of pounds, and thousands for ghost broking. A classifier with a threshold
cannot weigh these per document.

## Decision
The models give a calibrated probability per kind of misrepresentation. Code asks for document d when
`sum over kinds of p(kind) x loss(kind) x P(d stops kind)` exceeds `p(honest) x friction x lost margin +
review cost`. Costs and losses are config. Every request carries that comparison as its reason.

## Consequences
On dev, this beats one risk score that asks for everything by 21% of net cost. A change in losses or friction
changes behaviour without retraining. Calibration becomes a hard requirement: an uncalibrated model asks for
about three times the documents (ADR 0003).
