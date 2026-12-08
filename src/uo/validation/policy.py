"""Which documents to ask each applicant for. The decision is made here, in code, from model estimates and costs.

The Oracle asks for a document only when the misrepresentation loss it is expected to stop is larger than
what asking costs: the honest sale it may lose and the review time it takes. A small random share of
applicants is asked for everything, so the next model still learns about patterns the current one misses.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from uo.config import DOCUMENTS, MISREP
from uo.validation.outcomes import catch_probability, review_cost_per_document
from uo.world.applicants import Applications


@dataclass(frozen=True)
class Decision:
    requested: np.ndarray  # n x documents
    benefit: np.ndarray  # n x documents, expected GBP of loss stopped
    cost: np.ndarray  # n x documents, expected GBP of asking
    audit: np.ndarray  # n, asked for everything at random

    def reasons(self, i: int) -> list[str]:
        """Plain-language reasons for one applicant, for the validations team and the customer file."""
        out = []
        for j, d in enumerate(DOCUMENTS):
            if self.audit[i]:
                out.append(f"{d}: random quality audit")
            elif self.requested[i, j]:
                out.append(
                    f"{d}: expected loss stopped £{self.benefit[i, j]:.2f} > cost of asking £{self.cost[i, j]:.2f}"
                )
        return out


def all_documents(apps: Applications) -> np.ndarray:
    return np.ones((apps.n, len(DOCUMENTS)), bool)


def rules(apps: Applications) -> np.ndarray:
    """Hand-written triggers of the kind validations teams start with."""
    x = apps.x
    return np.column_stack(
        [
            x["declared_ncd"] >= 5,
            x["young_named_driver"],
            (~x["credit_header_match"]) | (x["requotes"] >= 2),
            (np.exp(x["log_email_age"]) < 60) | x["card_mismatch"],
        ]
    )


def model_alone(apps: Applications, score: np.ndarray, threshold: float) -> np.ndarray:
    """One risk score; above the threshold, every document."""
    return np.repeat((score >= threshold)[:, None], len(DOCUMENTS), axis=1)


def oracle(
    world: dict[str, Any],
    apps: Applications,
    p: np.ndarray,
    reader: bool,
    reader_quality: dict,
    audit_rate: float,
    per_document: bool = True,
) -> Decision:
    n = apps.n
    honest_p = np.prod(1 - p, axis=1)
    f = np.where(
        apps.x["aggregator"],
        world["friction"]["abandon_per_document"]["aggregator"],
        world["friction"]["abandon_per_document"]["direct"],
    )
    benefit = np.zeros((n, len(DOCUMENTS)))
    cost = np.zeros((n, len(DOCUMENTS)))
    for j, d in enumerate(DOCUMENTS):
        for k, t in enumerate(MISREP):
            c = catch_probability(world, d, t, reader, reader_quality)
            deter = world["documents"][d]["deters"].get(t, 0.0)
            stop = 1 - (1 - deter) * (1 - c)
            benefit[:, j] += p[:, k] * world["misrepresentation"][t]["loss"] * stop
        cost[:, j] = honest_p * f * world["friction"]["lost_margin"] + review_cost_per_document(
            world, d, reader, reader_quality
        )
    want = benefit > cost
    if not per_document:
        want = np.repeat(want.any(axis=1)[:, None], len(DOCUMENTS), axis=1)
    audit = apps.u["audit"] < audit_rate
    requested = want | audit[:, None]
    return Decision(requested, benefit, cost, audit)
