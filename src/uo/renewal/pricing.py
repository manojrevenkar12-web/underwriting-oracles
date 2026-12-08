"""The renewal-price Oracle and the rule it can never break.

ICOBS 6B.2.1R (FCA PS21/5, in force since 1 January 2022): a renewal price must be no higher than the
equivalent new business price (ENBP), the price this firm would charge the same customer, with the same risk,
through the same channel, as a new customer, with cash incentives taken off. Tenure must not raise a price.

The models estimate risk cost and how likely a customer is to renew at a price. Code picks the price, and the
ENBP and Consumer Duty guards are applied in code after any model, so no model version can breach them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression

from uo.rng import sigmoid, stream

RISK_FEATURES = ("age", "ncd", "band", "vehicle_group", "mileage_k", "young_named_driver", "claims_last_year", "region")


@dataclass
class Book:
    n: int
    x: dict[str, np.ndarray]
    tenure: np.ndarray
    vulnerable: np.ndarray
    aggregator: np.ndarray
    r_true: np.ndarray  # expected claims cost this year, GBP
    market: np.ndarray  # competitors' price for this customer, GBP
    prev_price: np.ndarray
    u_renew: np.ndarray

    def risk_matrix(self) -> np.ndarray:
        return np.column_stack([self.x[f].astype(float) for f in RISK_FEATURES])


def _risk(x: dict[str, np.ndarray]) -> np.ndarray:
    """Expected annual claims cost before inflation: frequency x severity, from features only."""
    freq = sigmoid(
        -2.55
        + 0.95 * (x["age"] < 25)
        + 0.35 * (x["age"] > 75)
        - 0.06 * x["ncd"]
        + 0.07 * x["band"]
        + 0.018 * x["vehicle_group"]
        + 0.02 * x["mileage_k"]
        + 0.45 * x["young_named_driver"]
        + 0.5 * x["claims_last_year"]
    )
    sev = 4200 * np.exp(0.01 * x["vehicle_group"]) * (1 + 0.04 * (x["region"] == 0))
    return freq * sev


def _features(g: np.random.Generator, n: int, regions: int) -> dict[str, np.ndarray]:
    young = g.random(n) < 0.08
    age = np.where(young, g.integers(18, 25, n), np.clip(np.round(g.normal(50, 15, n)), 25, 90)).astype(int)
    return {
        "age": age,
        "ncd": np.minimum(np.maximum(0, age - 18), g.integers(0, 16, n)),
        "band": g.integers(1, 11, n),
        "vehicle_group": np.clip(np.round(g.gamma(4, 5, n)), 1, 50).astype(int),
        "mileage_k": np.clip(np.round(g.lognormal(2.1, 0.45, n)), 2, 40).astype(int),
        "young_named_driver": (age >= 38) & (age <= 68) & (g.random(n) < 0.2),
        "claims_last_year": g.random(n) < 0.08,
        "region": g.integers(0, regions, n),
    }


def history(world: dict[str, Any], seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Last year's book with realised claims cost: what the risk-cost model is trained on."""
    g = stream(seed, "history", "claims")
    n = world["renewals"]["history_policies"]
    x = _features(g, n, len(world["regions"]))
    r = _risk(x)
    freq_draw = g.random(n) < r / (4200 * np.exp(0.01 * x["vehicle_group"]) * (1 + 0.04 * (x["region"] == 0)))
    sev = 4200 * np.exp(0.01 * x["vehicle_group"]) * (1 + 0.04 * (x["region"] == 0)) * g.lognormal(-0.32, 0.8, n)
    cost = np.where(freq_draw, sev, 0.0)
    return np.column_stack([x[f].astype(float) for f in RISK_FEATURES]), cost


def book(world: dict[str, Any], seed: int, period: str = "live") -> Book:
    shock = world.get("shock", {})
    rw = world["renewals"]
    g = stream(seed, period, "renewal-book")
    n = rw["customers"]
    x = _features(g, n, len(world["regions"]))
    tenure = g.integers(1, 10, n)
    vulnerable = (x["age"] >= 75) | (g.random(n) < rw["vulnerable_share"] * 0.7)
    aggregator = g.random(n) < 0.6
    inflation = shock.get("claims_inflation", rw["claims_inflation"])
    r_true = _risk(x) * (1 + inflation)
    mm = np.where(aggregator, rw["market_margin"]["aggregator"], rw["market_margin"]["direct"])
    market = r_true * (1 + mm) * g.lognormal(0, 0.08, n)
    prev = _risk(x) * (1 + rw["nb_margin"]) * (1 + rw["price_walk_per_year"]) ** (tenure - 1) * g.lognormal(0, 0.05, n)
    return Book(n, x, tenure, vulnerable, aggregator, r_true, market, prev, stream(seed, period, "renew").random(n))


def renew_probability(b: Book, price: np.ndarray) -> np.ndarray:
    """True behaviour: long-tenure, older and vulnerable customers shop around less (the FCA's loyalty finding)."""
    a = 1.0 + 0.18 * np.minimum(b.tenure, 6) + 0.9 * b.vulnerable + 0.4 * (b.x["age"] > 65) - 0.4 * b.aggregator
    slope = np.where(b.vulnerable, 0.35, 0.9) * np.where(b.aggregator, 1.3, 1.0)
    return sigmoid(a - 8.0 * slope * (price / b.market - 1.0))


# ---------------------------------------------------------------------------------------------- models


def train_risk(x: np.ndarray, cost: np.ndarray) -> HistGradientBoostingRegressor:
    m = HistGradientBoostingRegressor(
        loss="poisson", max_iter=200, learning_rate=0.06, max_leaf_nodes=15, min_samples_leaf=80, random_state=0
    )
    m.fit(x, cost)
    return m


def _elastic_x(b: Book, price: np.ndarray, m_hat: np.ndarray) -> np.ndarray:
    lr = np.log(price / m_hat)
    return np.column_stack(
        [lr, lr * b.vulnerable, lr * b.aggregator, np.minimum(b.tenure, 6), b.vulnerable, b.x["age"] > 65, b.aggregator]
    ).astype(float)


def train_elasticity(world: dict[str, Any], seed: int, risk_model: HistGradientBoostingRegressor) -> LogisticRegression:
    """Learn renewal behaviour from last year's renewals, which were priced with random +-10% tests."""
    hb = book(world | {"shock": {}}, seed, "history-renewals")
    m_hat = market_estimate(world, risk_model, hb)
    test = stream(seed, "history-renewals", "price-tests").uniform(0.9, 1.1, hb.n)
    price = m_hat * test
    renewed = hb.u_renew < renew_probability(hb, price)
    m = LogisticRegression(max_iter=2000, C=10.0)
    m.fit(_elastic_x(hb, price, m_hat), renewed.astype(int))
    return m


def _market_loading(world: dict[str, Any], b: Book) -> np.ndarray:
    mm = world["renewals"]["market_margin"]
    return np.where(b.aggregator, mm["aggregator"], mm["direct"])


def market_estimate(world: dict[str, Any], risk_model, b: Book) -> np.ndarray:
    return risk_cost(world, risk_model, b) * (1 + _market_loading(world, b))


def risk_cost(world: dict[str, Any], risk_model, b: Book) -> np.ndarray:
    """Estimated claims cost this year: the model's estimate, uplifted by the inflation the pricing team assumes."""
    return np.maximum(30.0, risk_model.predict(b.risk_matrix())) * (1 + world["renewals"]["claims_inflation"])


def enbp(world: dict[str, Any], r_hat: np.ndarray) -> np.ndarray:
    """Equivalent new business price: same risk, same channel, new customer, incentive deducted. No tenure input."""
    rw = world["renewals"]
    return r_hat * (1 + rw["nb_margin"]) - rw["nb_incentive"]


# ---------------------------------------------------------------------------------------------- decisions


@dataclass
class Quote:
    price: np.ndarray
    enbp: np.ndarray
    r_hat: np.ndarray
    capped_by_enbp: np.ndarray
    capped_by_duty: np.ndarray


def price(
    world: dict[str, Any],
    policy: dict[str, Any],
    design: dict[str, Any],
    b: Book,
    risk_model,
    elasticity: LogisticRegression,
) -> Quote:
    r_hat = risk_cost(world, risk_model, b)
    e = enbp(world, r_hat)
    kind = design["kind"]
    walk = b.prev_price * (1 + world["renewals"]["claims_inflation"]) * (1 + world["renewals"]["price_walk_per_year"])
    zero = np.zeros(b.n, bool)
    if kind == "walk":
        return Quote(walk, e, r_hat, zero, zero)
    if kind == "walk_capped":
        p = np.minimum(walk, e)
        return Quote(p, e, r_hat, walk > e, zero)
    if kind == "flat":
        return Quote(e.copy(), e, r_hat, zero, zero)
    if kind != "optimise":
        raise ValueError(kind)
    expense = world["renewals"]["expense_per_policy"]
    m_hat = r_hat * (1 + _market_loading(world, b))
    best_p = np.zeros(b.n)
    best_v = np.full(b.n, -np.inf)
    floor = policy["cost_floor"] * (r_hat + expense)
    for mult in policy["price_grid"]:
        p = np.maximum(e * mult, floor)
        v = elasticity.predict_proba(_elastic_x(b, p, m_hat))[:, 1] * (p - r_hat - expense)
        better = v > best_v
        best_p = np.where(better, p, best_p)
        best_v = np.where(better, v, best_v)
    p = best_p
    capped_duty = zero
    if design.get("duty_guard"):
        cap = r_hat * (1 + policy["vulnerable_max_margin"])
        capped_duty = b.vulnerable & (p > cap)
        p = np.where(capped_duty, cap, p)
    capped_enbp = zero
    if design.get("enbp_guard"):
        p, capped_enbp = enforce_enbp(p, e)
    return Quote(p, e, r_hat, capped_enbp, capped_duty)


def enforce_enbp(price: np.ndarray, enbp_price: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The last step before any renewal price leaves the Oracle. Never skipped, never configurable off in production."""
    over = price > enbp_price
    return np.where(over, enbp_price, price), over


def outcome(world: dict[str, Any], b: Book, q: Quote) -> dict[str, Any]:
    expense = world["renewals"]["expense_per_policy"]
    renewed = b.u_renew < renew_probability(b, q.price)
    margin = np.where(renewed, q.price - b.r_true - expense, 0.0)
    breach = q.price > q.enbp + 1e-9
    long = b.tenure >= 5
    v_ren, o_ren = renewed & b.vulnerable, renewed & ~b.vulnerable
    ratio = (q.price - b.r_true) / b.r_true
    return {
        "customers": int(b.n),
        "margin_per_renewal_offered": float(margin.mean()),
        "retention": float(renewed.mean()),
        "enbp_breaches": int(breach.sum()),
        "enbp_breach_share": float(breach.mean()),
        "price_over_enbp_long_tenure": float((q.price / q.enbp)[long].mean()),
        "price_over_enbp_new": float((q.price / q.enbp)[b.tenure <= 2].mean()),
        "vulnerable_margin_ratio": float(ratio[v_ren].mean()) if v_ren.any() else 0.0,
        "other_margin_ratio": float(ratio[o_ren].mean()) if o_ren.any() else 0.0,
        "vulnerable_retention": float(renewed[b.vulnerable].mean()),
        "loss_making_renewals": float(((q.price < b.r_true + expense) & renewed).mean()),
        "capped_by_enbp": float(q.capped_by_enbp.mean()),
        "capped_by_duty": float(q.capped_by_duty.mean()),
    }
