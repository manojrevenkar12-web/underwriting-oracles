"""What happens after the validations team asks for documents: walk-aways, catches, losses, cost and labels.

Outcomes come from the simulated truth and the uniforms drawn once per application, so two designs that ask
the same applicant for the same documents get the same result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from uo.config import DOCUMENTS, MISREP
from uo.world.applicants import Applications


@dataclass
class Outcome:
    requested: np.ndarray  # n x documents, bool
    abandoned: np.ndarray
    honest_lost: np.ndarray
    caught: dict[str, np.ndarray]
    bound: np.ndarray
    loss_through: np.ndarray  # GBP per application
    prevented: np.ndarray  # GBP of misrepresentation loss avoided
    lost_margin: np.ndarray  # GBP of honest business lost to friction
    review_cost: np.ndarray  # GBP of reading and reviewing
    labels: dict[str, np.ndarray]  # observed label per type (what a retrain would learn from)
    observed: np.ndarray  # whether this application yields labels at all

    @property
    def net_cost(self) -> np.ndarray:
        return self.loss_through + self.lost_margin + self.review_cost


def catch_probability(world: dict[str, Any], doc: str, kind: str, reader: bool, reader_quality: dict) -> float:
    """Probability that checking `doc` catches misrepresentation `kind`, given how the document is reviewed."""
    human = world["documents"][doc]["catches"].get(kind, 0.0)
    if not reader or doc not in world["reader"]["reads"] or human == 0.0:
        return human
    forged = world["reader"]["forged"].get(kind, 0.0)
    return (1 - forged) * reader_quality[doc]["mismatch_recall"] * world["reader"]["human_confirms"]


def review_cost_per_document(world: dict[str, Any], doc: str, reader: bool, reader_quality: dict) -> float:
    human = world["review"]["human_per_document"]
    if not reader or doc not in world["reader"]["reads"]:
        return human
    return world["review"]["reader_per_document"] + (1 - reader_quality[doc]["honest_clear"]) * human


def simulate(
    world: dict[str, Any], apps: Applications, requested: np.ndarray, reader: bool, reader_quality: dict
) -> Outcome:
    n = apps.n
    honest = apps.honest
    k = requested.sum(axis=1)
    f = np.where(
        apps.x["aggregator"],
        world["friction"]["abandon_per_document"]["aggregator"],
        world["friction"]["abandon_per_document"]["direct"],
    )
    friction_walk = apps.u["abandon"] < 1 - (1 - f) ** k

    deterred = np.zeros(n, bool)
    for j, doc in enumerate(DOCUMENTS):
        for kind, p in world["documents"][doc]["deters"].items():
            deterred |= requested[:, j] & apps.truth[kind] & (apps.u[f"deter:{doc}"] < p)
    abandoned = deterred | friction_walk
    submitted = requested & ~abandoned[:, None]

    caught: dict[str, np.ndarray] = {}
    genuine = {t: apps.u["forged"] >= world["reader"]["forged"].get(t, 0.0) for t in MISREP}
    for kind in MISREP:
        c = np.zeros(n, bool)
        for j, doc in enumerate(DOCUMENTS):
            human = world["documents"][doc]["catches"].get(kind, 0.0)
            if human == 0.0:
                continue
            u = apps.u[f"check:{doc}"]
            if reader and doc in world["reader"]["reads"]:
                p = reader_quality[doc]["mismatch_recall"] * world["reader"]["human_confirms"]
                hit = genuine[kind] & (u < p)
            else:
                hit = u < human
            c |= submitted[:, j] & apps.truth[kind] & hit
        caught[kind] = c
    caught_any = np.any(np.column_stack(list(caught.values())), axis=1)
    bound = ~abandoned & ~caught_any

    loss = np.zeros(n)
    prevented = np.zeros(n)
    for kind in MISREP:
        v = world["misrepresentation"][kind]["loss"]
        loss += np.where(apps.truth[kind] & bound, v, 0.0)
        prevented += np.where(apps.truth[kind] & ~bound, v, 0.0)
    honest_lost = honest & friction_walk
    lost_margin = np.where(honest_lost, world["friction"]["lost_margin"], 0.0)

    review = np.zeros(n)
    human = world["review"]["human_per_document"]
    for j, doc in enumerate(DOCUMENTS):
        if reader and doc in world["reader"]["reads"]:
            flagged_honest = apps.u[f"flag:{doc}"] >= reader_quality[doc]["honest_clear"]
            needs_person = flagged_honest | ~honest
            review += np.where(
                submitted[:, j], world["review"]["reader_per_document"] + np.where(needs_person, human, 0.0), 0.0
            )
        else:
            review += np.where(submitted[:, j], human, 0.0)

    discovered = apps.u["discovered"] < world["labels"]["discovered_later"]
    labels = {t: caught[t] | (apps.truth[t] & bound & discovered) for t in MISREP}
    observed = ~abandoned  # walk-aways leave no label
    return Outcome(
        requested, abandoned, honest_lost, caught, bound, loss, prevented, lost_margin, review, labels, observed
    )


def summarise(o: Outcome, apps: Applications, regions: list[str]) -> dict[str, Any]:
    n = apps.n
    honest = apps.honest
    asked_any = o.requested.any(axis=1)
    per_k = 1000.0 / n
    region = apps.x["region"]
    band = apps.age_band()
    by_region = {
        regions[r]: float(asked_any[honest & (region == r)].mean()) if np.any(honest & (region == r)) else 0.0
        for r in range(len(regions))
    }
    by_age = {
        name: float(asked_any[honest & (band == b)].mean()) if np.any(honest & (band == b)) else 0.0
        for b, name in enumerate(("17-24", "25-64", "65+"))
    }
    rates = [v for v in by_region.values() if v > 0]
    return {
        "applications": n,
        "net_cost_per_1k": float(o.net_cost.sum() * per_k),
        "loss_through_per_1k": float(o.loss_through.sum() * per_k),
        "prevented_per_1k": float(o.prevented.sum() * per_k),
        "lost_margin_per_1k": float(o.lost_margin.sum() * per_k),
        "review_cost_per_1k": float(o.review_cost.sum() * per_k),
        "documents_per_100": float(o.requested.sum() * 100.0 / n),
        "honest_asked_share": float(asked_any[honest].mean()),
        "honest_lost_per_1k": float(o.honest_lost.sum() * per_k),
        "misrep_bound_share": float(o.bound[~honest].mean()) if np.any(~honest) else 0.0,
        "ghost_broking_bound": int((apps.truth["ghost_broking"] & o.bound).sum()),
        "ghost_broking_total": int(apps.truth["ghost_broking"].sum()),
        "honest_asked_by_region": by_region,
        "honest_asked_by_age": by_age,
        "region_ratio": float(max(rates) / min(rates)) if rates else 1.0,
    }
