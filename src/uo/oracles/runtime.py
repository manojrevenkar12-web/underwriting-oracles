"""The Oracle runtime: versions, the decision log, and how a new model version reaches customers.

An Oracle is an ML-backed decision service that a microservice calls (here: which documents to ask for, and
what renewal price to quote). A new version goes through three stages:

1. shadow  - the candidate decides on live traffic but nothing it decides reaches a customer. If its decisions
             look unlike the incumbent's (it asks for far more documents, or asks one region far more), it stops.
2. canary  - the candidate acts for a random 15% of applicants. When the outcomes are in, it is rolled back if
             its net cost is worse than the incumbent's on the same days with one-sided 95% confidence and by
             more than 3%. Fraud losses are rare and large, so a canary cannot prove a small gain; it is there
             to stop a clear regression the shadow could not see.
3. promote - the candidate becomes the incumbent.

The thresholds live in configs/designs.yml under `release`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np


class Oracle(Protocol):
    name: str
    version: str

    def decide(self, request: Any) -> Any: ...


@dataclass
class ModelVersion:
    oracle: str
    version: str
    data_hash: str
    rows: int
    stage: str = "candidate"  # candidate | shadow | canary | production | rolled_back | archived
    metrics: dict[str, float] = field(default_factory=dict)
    notes: str = ""


class Registry:
    """Model versions per Oracle, with the data hash each was trained on. JSON-backed; MLflow can mirror it."""

    def __init__(self, path: Path | None = None):
        self.path = path
        self.versions: dict[str, list[ModelVersion]] = {}
        if path and path.exists():
            raw = json.loads(path.read_text())
            self.versions = {k: [ModelVersion(**v) for v in vs] for k, vs in raw.items()}

    def register(self, mv: ModelVersion) -> ModelVersion:
        self.versions.setdefault(mv.oracle, []).append(mv)
        self._save()
        return mv

    def production(self, oracle: str) -> ModelVersion | None:
        for mv in reversed(self.versions.get(oracle, [])):
            if mv.stage == "production":
                return mv
        return None

    def transition(self, oracle: str, version: str, stage: str, notes: str = "") -> ModelVersion:
        target = None
        for mv in self.versions.get(oracle, []):
            if mv.version == version:
                target = mv
        if target is None:
            raise KeyError(f"{oracle} {version}")
        if stage == "production":
            for mv in self.versions[oracle]:
                if mv.stage == "production":
                    mv.stage = "archived"
        target.stage = stage
        if notes:
            target.notes = notes
        self._save()
        return target

    def _save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps({k: [asdict(v) for v in vs] for k, vs in self.versions.items()}, indent=1) + "\n"
            )


@dataclass
class ReleaseReport:
    candidate: str
    outcome: str  # promoted | rejected_in_shadow | rolled_back
    reason: str
    exposed: int  # applicants the candidate decided for
    shadow_docs_ratio: float
    shadow_region_ratio: float  # candidate's regional spread of requests over the incumbent's
    canary_cost_ratio: float | None


def controlled_release(
    release_cfg: dict[str, Any],
    incumbent: np.ndarray,
    candidate: np.ndarray,
    region: np.ndarray,
    canary_draw: np.ndarray,
    net_cost: Callable[[np.ndarray], np.ndarray],
    candidate_name: str = "candidate",
) -> tuple[np.ndarray, ReleaseReport]:
    """Run shadow, canary and promote over traffic in arrival order. Returns who acted for each applicant.

    incumbent, candidate: n x documents decisions. net_cost(acting) gives the realised cost per applicant when
    `acting` (n x documents) is what customers were actually asked; it stands for outcomes coming back from
    the validations team.
    """
    n = incumbent.shape[0]
    g = release_cfg["guardrails"]
    shadow_end = int(n * release_cfg["shadow_share"])
    canary_end = shadow_end + int(n * release_cfg["canary_window"])
    acting = incumbent.copy()

    # shadow: compare decision distributions, touch nobody
    s = slice(0, shadow_end)
    docs_ratio = float(candidate[s].sum() / max(1, incumbent[s].sum()))

    def spread(decisions: np.ndarray) -> float:
        asked = decisions[s].any(axis=1)
        rates = [asked[region[s] == r].mean() for r in np.unique(region[s])]
        return float(max(rates) / max(1e-9, min(rates)))

    region_ratio = spread(candidate) / max(1e-9, spread(incumbent))
    if docs_ratio > g["docs_ratio_max"] or region_ratio > 1 + g["region_ratio_increase_max"]:
        why = (
            f"asks for {docs_ratio:.2f}x the incumbent's documents"
            if docs_ratio > g["docs_ratio_max"]
            else f"regional spread of requests {region_ratio:.2f}x the incumbent's"
        )
        return acting, ReleaseReport(candidate_name, "rejected_in_shadow", why, 0, docs_ratio, region_ratio, None)

    # canary: candidate acts for a random share; compare realised net cost in the same window
    window = np.zeros(n, bool)
    window[shadow_end:canary_end] = True
    arm = window & (canary_draw < release_cfg["canary_share"])
    acting[arm] = candidate[arm]
    cost = net_cost(acting)
    a, b = cost[arm], cost[window & ~arm]
    cand, inc = float(a.mean()), float(b.mean())
    se = float(np.sqrt(a.var(ddof=1) / max(1, a.size) + b.var(ddof=1) / max(1, b.size)))
    ratio = cand / max(1e-9, inc)
    exposed = int(arm.sum())
    worse = (cand - inc) - release_cfg["canary_z"] * se > 0 and ratio > 1 + g["net_cost_regression_max"]
    if worse:
        return acting, ReleaseReport(
            candidate_name,
            "rolled_back",
            f"canary net cost {ratio:.2f}x the incumbent's",
            exposed,
            docs_ratio,
            region_ratio,
            ratio,
        )
    acting[canary_end:] = candidate[canary_end:]
    exposed += n - canary_end
    return acting, ReleaseReport(
        candidate_name,
        "promoted",
        f"canary net cost {ratio:.2f}x the incumbent's",
        exposed,
        docs_ratio,
        region_ratio,
        ratio,
    )
