"""Simulated UK motor insurance applications with a known truth.

Each application carries what the insurer can see at quote time (features) and what it cannot (which
misrepresentation, if any, is behind it). The truth decides outcomes; designs only ever see the features.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from uo.config import DOCUMENTS, MISREP
from uo.rng import shift_to_mean, sigmoid, stream

FEATURES = (
    "age",
    "years_licensed",
    "declared_ncd",
    "ncd_gap",
    "postcode_band",
    "vehicle_group",
    "mileage_k",
    "aggregator",
    "region",
    "log_email_age",
    "device_quotes",
    "requotes",
    "card_mismatch",
    "credit_header_match",
    "young_named_driver",
    "referrer_social",
    "night_quote",
)

AGE_BANDS = ("17-24", "25-64", "65+")


@dataclass
class Applications:
    """A batch of applications. Arrays are aligned by index."""

    n: int
    x: dict[str, np.ndarray]
    truth: dict[str, np.ndarray]  # misrepresentation type -> bool
    # per-application uniforms, drawn once so every design sees the same luck
    u: dict[str, np.ndarray] = field(default_factory=dict)

    def matrix(self) -> np.ndarray:
        return np.column_stack([self.x[f].astype(float) for f in FEATURES])

    @property
    def honest(self) -> np.ndarray:
        return ~np.any(np.column_stack([self.truth[t] for t in MISREP]), axis=1)

    def age_band(self) -> np.ndarray:
        a = self.x["age"]
        return np.where(a < 25, 0, np.where(a < 65, 1, 2))

    def subset(self, idx: np.ndarray) -> Applications:
        return Applications(
            n=int(idx.size),
            x={k: v[idx] for k, v in self.x.items()},
            truth={k: v[idx] for k, v in self.truth.items()},
            u={k: v[idx] for k, v in self.u.items()},
        )


def generate(world: dict[str, Any], seed: int, period: str, n: int) -> Applications:
    shock = world.get("shock", {})
    g = stream(seed, period, "applicants")
    agg_share = shock.get("aggregator_share", world["applications"]["aggregator_share"])

    young = g.random(n) < 0.12
    age = np.where(young, g.integers(17, 25, n), np.clip(np.round(g.normal(46, 14, n)), 25, 88)).astype(int)
    years_licensed = np.maximum(0, np.minimum(age - 17, np.round(g.gamma(4, (age - 17 + 1) / 5.0)))).astype(int)
    true_ncd = np.minimum(years_licensed, np.round(g.beta(4, 2, n) * np.minimum(years_licensed, 15))).astype(int)
    band_true = g.integers(1, 11, n)
    vehicle_group = np.clip(np.round(g.gamma(4, 5, n)), 1, 50).astype(int)
    mileage_k = np.clip(np.round(g.lognormal(2.1, 0.45, n)), 2, 40).astype(int)
    aggregator = g.random(n) < agg_share
    region = g.choice(len(world["regions"]), size=n, p=world["region_share"])
    email_age = np.exp(g.normal(6.5, 1.4, n))  # days
    device_quotes = g.poisson(1.3, n) + 1
    requotes = g.poisson(0.35, n)
    card_mismatch = g.random(n) < 0.03
    credit_header_match = g.random(n) < 0.92
    young_named_driver = (age >= 38) & (age <= 68) & (g.random(n) < 0.22)
    referrer_social = g.random(n) < 0.05
    night_quote = g.random(n) < 0.08

    def flag(name: str, raw: np.ndarray, rate: float, mask: np.ndarray | None = None) -> np.ndarray:
        p = sigmoid(shift_to_mean(raw, rate, mask))
        if mask is not None:
            p = np.where(mask, p, 0.0)
        return stream(seed, period, f"truth:{name}").random(n) < p

    m = world["misrepresentation"]
    ncd_raw = 1.2 * (requotes >= 2) + 0.9 * ((true_ncd >= 3) & (years_licensed - true_ncd <= 1)) + 0.4 * aggregator
    ncd_infl = flag("ncd", ncd_raw, m["ncd_inflation"]["base"])

    fr_rate = m["fronting"]["base"] * shock.get("fronting_rate_x", 1.0)
    fr_raw = 0.9 * (vehicle_group > 28) + 0.7 * (mileage_k > 12) + 0.5 * (age < 52) + 0.4 * aggregator
    fronting = flag("fronting", fr_raw, fr_rate, young_named_driver)

    addr_raw = 1.6 * (~credit_header_match) + 0.7 * (requotes >= 1) + 0.6 * (region == 0) + 0.4 * (band_true >= 7)
    address = flag("address", addr_raw, m["address"]["base"])

    gb_rate = m["ghost_broking"]["base"] * shock.get("ghost_broking_rate_x", 1.0)
    if shock.get("ghost_broking_new_signature"):
        # bought, aged email accounts; leads from social media at night; stolen cards still show
        gb_raw = 2.3 * referrer_social + 1.4 * night_quote + 1.3 * card_mismatch + 0.6 * ((age >= 20) & (age <= 30))
    else:
        gb_raw = (
            2.2 * (email_age < 30) + 1.5 * card_mismatch + 1.1 * (device_quotes > 4) + 0.7 * ((age >= 20) & (age <= 30))
        ) + 0.4 * referrer_social
    ghost = flag("ghost", gb_raw, gb_rate)
    # a ghost broker's fresh email is part of the old pattern: make it visible in the data
    if not shock.get("ghost_broking_new_signature"):
        email_age = np.where(
            ghost & (stream(seed, period, "gb-email").random(n) < 0.6), email_age.clip(max=20), email_age
        )

    # misrepresentation changes what was declared
    k = stream(seed, period, "declared")
    declared_ncd = np.where(ncd_infl, np.minimum(years_licensed, true_ncd + k.integers(2, 6, n)), true_ncd)
    band_declared = np.where(address, np.maximum(1, band_true - k.integers(2, 6, n)), band_true)

    x = {
        "age": age,
        "years_licensed": years_licensed,
        "declared_ncd": declared_ncd,
        "ncd_gap": years_licensed - declared_ncd,
        "postcode_band": band_declared,
        "vehicle_group": vehicle_group,
        "mileage_k": mileage_k,
        "aggregator": aggregator,
        "region": region,
        "log_email_age": np.log1p(email_age),
        "device_quotes": device_quotes,
        "requotes": requotes,
        "card_mismatch": card_mismatch,
        "credit_header_match": credit_header_match,
        "young_named_driver": young_named_driver,
        "referrer_social": referrer_social,
        "night_quote": night_quote,
        # not features: what the documents would show
        "true_ncd": true_ncd,
        "band_true": band_true,
    }
    truth = {"ncd_inflation": ncd_infl, "fronting": fronting, "address": address, "ghost_broking": ghost}
    apps = Applications(n=n, x=x, truth=truth)
    ur = stream(seed, period, "outcome-uniforms")
    apps.u = {"abandon": ur.random(n), "audit": ur.random(n), "discovered": ur.random(n), "forged": ur.random(n)}
    for d in DOCUMENTS:
        apps.u[f"check:{d}"] = ur.random(n)
        apps.u[f"deter:{d}"] = ur.random(n)
        apps.u[f"flag:{d}"] = ur.random(n)
    return apps
