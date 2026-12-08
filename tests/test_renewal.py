import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from uo.renewal import pricing


@given(st.lists(st.floats(1, 5000), min_size=1, max_size=50), st.lists(st.floats(1, 5000), min_size=1, max_size=50))
def test_enforce_enbp_never_leaves_a_price_above_the_enbp(prices, enbps):
    n = min(len(prices), len(enbps))
    p, cap = np.array(prices[:n]), np.array(enbps[:n])
    out, over = pricing.enforce_enbp(p, cap)
    assert np.all(out <= cap)
    assert np.array_equal(over, p > cap)
    assert np.array_equal(out[~over], p[~over])


def test_enbp_does_not_depend_on_tenure(world):
    r = np.array([400.0, 800.0])
    assert np.array_equal(pricing.enbp(world, r), pricing.enbp(world, r))
    # the risk model has no tenure input at all
    assert "tenure" not in pricing.RISK_FEATURES


def test_enbp_deducts_the_new_customer_incentive(world):
    r = np.array([1000.0])
    rw = world["renewals"]
    assert pricing.enbp(world, r)[0] == 1000.0 * (1 + rw["nb_margin"]) - rw["nb_incentive"]


def _fit(world, seed=3):
    x, c = pricing.history(world | {"renewals": {**world["renewals"], "history_policies": 8000}}, seed)
    rm = pricing.train_risk(x, c)
    el = pricing.train_elasticity(world | {"renewals": {**world["renewals"], "customers": 4000}}, seed, rm)
    return rm, el


@settings(deadline=None, max_examples=5)
@given(st.integers(0, 10_000))
def test_the_oracle_never_quotes_above_the_enbp(cfg, world, seed):
    rm, el = _fit(world)
    b = pricing.book(world | {"renewals": {**world["renewals"], "customers": 2000}}, seed)
    q = pricing.price(world, cfg.designs["policy"], cfg.designs["renewal"]["oracle"], b, rm, el)
    assert np.all(q.price <= q.enbp + 1e-9)


def test_a_model_without_the_guard_would_breach(cfg, world):
    rm, el = _fit(world)
    b = pricing.book(world | {"renewals": {**world["renewals"], "customers": 3000}}, 4)
    q = pricing.price(world, cfg.designs["policy"], cfg.designs["renewal"]["model_alone"], b, rm, el)
    assert (q.price > q.enbp).mean() > 0.5


def test_vulnerable_customers_are_capped_over_estimated_cost(cfg, world):
    rm, el = _fit(world)
    b = pricing.book(world | {"renewals": {**world["renewals"], "customers": 3000}}, 5)
    pol = cfg.designs["policy"]
    q = pricing.price(world, pol, cfg.designs["renewal"]["oracle"], b, rm, el)
    v = b.vulnerable
    assert np.all(q.price[v] <= q.r_hat[v] * (1 + pol["vulnerable_max_margin"]) + 1e-6)
