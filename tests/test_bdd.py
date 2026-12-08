"""Step definitions: the feature files are the specification; these steps bind them to the code."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from uo.oracles.runtime import controlled_release
from uo.service.app import create_app
from uo.validation.documents import Declaration, read, render

from .conftest import ROOT

scenarios("renewal_pricing.feature", "document_requests.feature", "model_release.feature")

BASE_RENEWAL = dict(
    policy_id="P",
    age=45,
    ncd=6,
    band=5,
    vehicle_group=15,
    mileage_k=8,
    region=2,
    tenure=3,
    vulnerable=False,
    aggregator=True,
    previous_price=700,
)
BASE_APP = dict(
    application_id="B-1",
    age=52,
    years_licensed=30,
    declared_ncd=9,
    postcode_band=4,
    vehicle_group=12,
    mileage_k=7,
    aggregator=False,
    region=2,
    email_age_days=3000,
    device_quotes=1,
    requotes=0,
)


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(ROOT))


@pytest.fixture
def ctx():
    return {}


# ---- renewals


@given(parsers.parse("a renewing customer with {years:d} years of tenure"))
def renewing(ctx, years):
    ctx.setdefault("policies", []).append(BASE_RENEWAL | {"tenure": years})


@given(parsers.parse("the same customer with {years:d} years of tenure"))
def same_customer(ctx, years):
    ctx["policies"].append(BASE_RENEWAL | {"tenure": years})


@given("a renewing customer who is vulnerable")
def vulnerable(ctx):
    ctx["policies"] = [BASE_RENEWAL | {"age": 82, "vulnerable": True, "aggregator": False, "tenure": 9}]


@when("the renewal Oracle prices the policy")
@when("the renewal Oracle prices both")
def price(ctx, client):
    ctx["quotes"] = [client.post("/v1/renewals/price", json=p).json() for p in ctx["policies"]]


@then("the price is no higher than the equivalent new business price")
def not_above_enbp(ctx):
    assert all(q["price"] <= q["enbp"] for q in ctx["quotes"])


@then("both have the same equivalent new business price")
def same_enbp(ctx):
    assert ctx["quotes"][0]["enbp"] == ctx["quotes"][1]["enbp"]


@then(parsers.parse("the price is at most {pct:d}% above the estimated claims cost"))
def duty_cap(ctx, pct):
    q = ctx["quotes"][0]
    assert q["price"] <= q["estimated_claims_cost"] * (1 + pct / 100) + 0.01


# ---- document requests


@given("an applicant with a long clean history and nothing unusual")
def clean(ctx):
    ctx["app"] = BASE_APP


@given("an applicant who declares the maximum no-claims discount after several re-quotes")
def ncd_signs(ctx):
    ctx["app"] = BASE_APP | dict(
        application_id="B-2", age=27, years_licensed=7, declared_ncd=7, requotes=3, aggregator=True
    )


@when("the document-check Oracle decides")
def decide(ctx, client):
    ctx["decision"] = client.post("/v1/applications/document-check", json=ctx["app"]).json()


@then("no documents are requested")
def nothing(ctx):
    assert ctx["decision"]["documents"] == []


@then("NCD proof is requested")
def ncd_requested(ctx):
    assert "ncd_proof" in ctx["decision"]["documents"]


@then("every request comes with the expected loss and the cost of asking")
def explained(ctx):
    d = ctx["decision"]
    assert len(d["reasons"]) == len(d["documents"])
    assert all("expected loss stopped" in r and "cost of asking" in r for r in d["reasons"])


@given(parsers.parse("an NCD proof showing {shown:d} years for an applicant who declared {declared:d}"))
def ncd_doc(ctx, shown, declared):
    truth = Declaration("SMITH", date(1990, 5, 5), shown, 4)
    ctx["text"] = render("ncd_proof", truth, np.random.default_rng(0), noise=0.0)
    ctx["declared"] = Declaration("SMITH", date(1990, 5, 5), declared, 4)


@when("the reader checks it")
def check(ctx):
    ctx["reading"] = read("ncd_proof", ctx["text"], ctx["declared"])


@then("it is flagged as a mismatch with the reason")
def mismatch(ctx):
    assert ctx["reading"].status == "mismatch" and "declared" in ctx["reading"].reason


# ---- releases

N = 20000


@given("an incumbent that asks a quarter of applicants for each document")
def incumbent(ctx):
    g = np.random.default_rng(7)
    ctx["region"], ctx["draw"] = g.integers(0, 5, N), g.random(N)
    ctx["inc"] = g.random((N, 4)) < 0.25


@given("a candidate that asks almost everyone")
def greedy(ctx):
    ctx["cand"] = np.random.default_rng(8).random((N, 4)) < 0.95


@given("a candidate that decides exactly like the incumbent")
def twin(ctx):
    ctx["cand"] = ctx["inc"].copy()


@when("the candidate is released")
def release(ctx, cfg):
    ctx["acting"], ctx["report"] = controlled_release(
        cfg.designs["release"], ctx["inc"], ctx["cand"], ctx["region"], ctx["draw"], lambda a: a.sum(1) * 4.5
    )


@then("it is rejected in shadow")
def rejected(ctx):
    assert ctx["report"].outcome == "rejected_in_shadow"


@then("no applicant was affected by it")
def untouched(ctx):
    assert ctx["report"].exposed == 0 and np.array_equal(ctx["acting"], ctx["inc"])


@then("it is promoted")
def promoted(ctx):
    assert ctx["report"].outcome == "promoted"
