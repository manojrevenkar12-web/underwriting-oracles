# 0003 New Oracle versions go through shadow, then canary

## Context
Fraud losses are rare and large. A canary on 15% of applicants for a few weeks cannot prove a gain of a few
percent, and point estimates swing by 30% or more. A model with a bug (class weights without calibration)
asks for about three times the documents and costs about a third more.

## Decision
Shadow first: the candidate decides on live traffic without acting. It is rejected if it asks for more than
1.5x the incumbent's documents, or if it widens the regional spread of requests by more than 25%. Then canary:
it acts for 15% of applicants and is rolled back only if it is worse with one-sided 95% confidence and by more
than 3%.

## Consequences
The miscalibrated candidate is stopped before any customer sees it. A good candidate is sometimes rolled back
by noise (one of three dev worlds), which costs a small, foregone gain. That trade was chosen deliberately.
