import json

import pytest

from uo.lab import claims


def test_lookup_and_check():
    s = {"validation": {"oracle": {"net": 10.0}}, "ci": [1.0, 2.0, 3.0]}
    assert claims.lookup(s, "validation.oracle.net") == 10.0
    assert claims.lookup(s, "ci.1") == 2.0
    out = claims.check(
        s,
        [
            {"id": "a", "metric": "validation.oracle.net", "op": "<=", "value": 12},
            {"id": "b", "metric": "ci.1", "op": ">", "value": 2},
            {"id": "c", "metric": "missing.path", "op": ">=", "value": 0},
        ],
    )
    assert [c["held"] for c in out] == [True, False, False]
    assert out[2]["observed"] is None


def test_heldout_refuses_a_second_run(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "heldout.lock").write_text(json.dumps({"claims_sha": "x"}))
    with pytest.raises(claims.HeldoutLocked):
        claims.run_heldout(tmp_path)


def test_every_claim_points_at_a_number_in_the_dev_results():
    from .conftest import ROOT

    p = ROOT / "results" / "dev.json"
    if not p.exists() or not (ROOT / "configs" / "claims.yml").exists():
        pytest.skip("no dev results or claims yet")
    summary = json.loads(p.read_text())["summary"]
    for c in claims.load_claims(ROOT)["claims"]:
        claims.lookup(summary, c["metric"])
