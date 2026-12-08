import numpy as np

from uo.config import DOCUMENTS, MISREP
from uo.validation import outcomes, policy
from uo.world.applicants import generate


def test_same_world_same_seed_same_applicants(world):
    a, b = generate(world, 9, "live", 500), generate(world, 9, "live", 500)
    assert all(np.array_equal(a.x[k], b.x[k]) for k in a.x)
    assert all(np.array_equal(a.truth[k], b.truth[k]) for k in a.truth)


def test_misrepresentation_rates_match_the_config(world):
    a = generate(world, 3, "live", 40000)
    assert abs(a.truth["ncd_inflation"].mean() - world["misrepresentation"]["ncd_inflation"]["base"]) < 0.006
    assert abs(a.truth["ghost_broking"].mean() - world["misrepresentation"]["ghost_broking"]["base"]) < 0.002


def test_an_inflated_ncd_shows_in_the_declaration(world):
    a = generate(world, 4, "live", 20000)
    lied = a.truth["ncd_inflation"]
    assert np.all(a.x["declared_ncd"][lied] >= a.x["true_ncd"][lied])
    assert np.all(a.x["declared_ncd"][~lied] == a.x["true_ncd"][~lied])


def test_two_designs_asking_the_same_get_the_same_outcome(world, reader_quality):
    a = generate(world, 5, "live", 3000)
    req = policy.rules(a)
    o1 = outcomes.simulate(world, a, req, True, reader_quality)
    o2 = outcomes.simulate(world, a, req.copy(), True, reader_quality)
    assert np.array_equal(o1.net_cost, o2.net_cost)


def test_asking_nothing_lets_every_misrepresentation_through(world, reader_quality):
    a = generate(world, 6, "live", 5000)
    none = np.zeros((a.n, len(DOCUMENTS)), bool)
    o = outcomes.simulate(world, a, none, False, reader_quality)
    assert o.review_cost.sum() == 0 and o.lost_margin.sum() == 0
    assert np.all(o.bound[~a.honest])


def test_asking_everything_stops_more_loss_but_costs_honest_sales(world, reader_quality):
    a = generate(world, 7, "live", 8000)
    none = outcomes.simulate(world, a, np.zeros((a.n, 4), bool), False, reader_quality)
    all_ = outcomes.simulate(world, a, policy.all_documents(a), False, reader_quality)
    assert all_.loss_through.sum() < 0.3 * none.loss_through.sum()
    assert all_.lost_margin.sum() > 0


def test_oracle_asks_nothing_when_nothing_is_likely(world, reader_quality):
    a = generate(world, 8, "live", 2000)
    d = policy.oracle(world, a, np.zeros((a.n, len(MISREP))), True, reader_quality, audit_rate=0.0)
    assert not d.requested.any()


def test_oracle_asks_for_identity_when_ghost_broking_is_likely(world, reader_quality):
    a = generate(world, 8, "live", 200)
    p = np.zeros((a.n, len(MISREP)))
    p[:, MISREP.index("ghost_broking")] = 0.3
    d = policy.oracle(world, a, p, True, reader_quality, audit_rate=0.0)
    assert d.requested[:, DOCUMENTS.index("identity_check")].all()
    assert not d.requested[:, DOCUMENTS.index("ncd_proof")].any()
    assert any(r.startswith("identity_check: expected loss stopped") for r in d.reasons(0))


def test_audits_ask_for_everything_at_the_configured_rate(world, reader_quality):
    a = generate(world, 10, "live", 20000)
    d = policy.oracle(world, a, np.zeros((a.n, len(MISREP))), True, reader_quality, audit_rate=0.02)
    assert abs(d.requested.all(axis=1).mean() - 0.02) < 0.005


def test_walk_aways_leave_no_label(world, reader_quality):
    a = generate(world, 11, "live", 5000)
    o = outcomes.simulate(world, a, policy.all_documents(a), False, reader_quality)
    assert np.array_equal(o.observed, ~o.abandoned)
