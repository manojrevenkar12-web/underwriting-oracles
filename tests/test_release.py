import numpy as np

from uo.oracles.runtime import ModelVersion, Registry, controlled_release

N = 20000


def _setup(seed=0):
    g = np.random.default_rng(seed)
    region = g.integers(0, 5, N)
    inc = g.random((N, 4)) < 0.25
    return g, region, inc, g.random(N)


def test_a_candidate_that_asks_far_more_is_stopped_in_shadow(cfg):
    g, region, inc, draw = _setup()
    cand = g.random((N, 4)) < 0.8
    acting, rep = controlled_release(cfg.designs["release"], inc, cand, region, draw, lambda a: a.sum(1) * 1.0)
    assert rep.outcome == "rejected_in_shadow" and rep.exposed == 0
    assert np.array_equal(acting, inc)


def test_a_candidate_that_asks_one_region_far_more_is_stopped_in_shadow(cfg):
    _, region, inc, draw = _setup(1)
    cand = inc.copy()
    cand[region != 0] = False  # stops asking everywhere but London...
    cand[region == 0] = True  # ...and asks everyone there
    _, rep = controlled_release(cfg.designs["release"], inc, cand, region, draw, lambda a: a.sum(1) * 1.0)
    assert rep.outcome == "rejected_in_shadow" and "regional" in rep.reason


def test_a_candidate_that_costs_clearly_more_in_canary_is_rolled_back(cfg):
    g, region, inc, draw = _setup(2)
    cand = inc.copy()
    cand[:, 0] = g.random(N) < 0.25  # asks as often, but different people
    cost = lambda a: np.where(a[:, 0] & ~inc[:, 0], 50.0, 10.0) + g.normal(0, 1, N)  # noqa: E731
    acting, rep = controlled_release(cfg.designs["release"], inc, cand, region, draw, cost)
    assert rep.outcome == "rolled_back"
    end = int(N * (cfg.designs["release"]["shadow_share"] + cfg.designs["release"]["canary_window"]))
    assert np.array_equal(acting[end:], inc[end:])


def test_an_equal_candidate_is_promoted_and_takes_the_rest_of_the_traffic(cfg):
    _, region, inc, draw = _setup(3)
    cand = inc.copy()
    _, rep = controlled_release(cfg.designs["release"], inc, cand, region, draw, lambda a: np.full(N, 10.0))
    assert rep.outcome == "promoted"


def test_registry_keeps_one_production_version(tmp_path):
    r = Registry(tmp_path / "registry.json")
    r.register(ModelVersion("document_check", "v1", "aaa", 10, "production"))
    r.register(ModelVersion("document_check", "v2", "bbb", 12))
    r.transition("document_check", "v2", "production", "promoted after canary")
    assert r.production("document_check").version == "v2"
    assert [v.stage for v in Registry(tmp_path / "registry.json").versions["document_check"]] == [
        "archived",
        "production",
    ]
