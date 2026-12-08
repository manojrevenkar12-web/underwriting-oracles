import json

import pytest
from fastapi.testclient import TestClient

from uo.domain.events import DocumentChecked, DocumentsRequested, RenewalPriced
from uo.service.app import create_app

from .conftest import ROOT

APP = dict(
    application_id="A-100",
    age=23,
    years_licensed=4,
    declared_ncd=4,
    postcode_band=3,
    vehicle_group=30,
    mileage_k=12,
    aggregator=True,
    region=0,
    email_age_days=5,
    device_quotes=7,
    requotes=2,
    card_mismatch=True,
    credit_header_match=False,
)
RENEWAL = dict(
    policy_id="P-1",
    age=81,
    ncd=9,
    band=4,
    vehicle_group=12,
    mileage_k=6,
    region=3,
    tenure=8,
    vulnerable=True,
    aggregator=False,
    previous_price=900,
)


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(ROOT))


def test_health(client):
    assert client.get("/healthz").json()["ok"]


def test_document_check_explains_every_request(client):
    r = client.post("/v1/applications/document-check", json=APP).json()
    assert r["documents"], "a high-risk applicant should be asked for something"
    assert len(r["reasons"]) == len(r["documents"])
    ev = [e for e in client.app.state.bus.events if isinstance(e, DocumentsRequested)][-1]
    assert ev.application_id == "A-100" and list(ev.documents) == r["documents"]


def test_same_application_same_answer(client):
    a = client.post("/v1/applications/document-check", json=APP).json()
    b = client.post("/v1/applications/document-check", json=APP).json()
    assert a["documents"] == b["documents"]


def test_a_low_risk_applicant_is_not_asked(client):
    low = APP | dict(
        application_id="A-200",
        age=52,
        years_licensed=30,
        declared_ncd=9,
        aggregator=False,
        region=2,
        postcode_band=4,
        vehicle_group=12,
        mileage_k=7,
        email_age_days=3000,
        device_quotes=1,
        requotes=0,
        card_mismatch=False,
        credit_header_match=True,
    )
    assert client.post("/v1/applications/document-check", json=low).json()["documents"] == []


def test_invalid_applications_are_refused(client):
    assert client.post("/v1/applications/document-check", json=APP | {"age": 12}).status_code == 422
    assert client.post("/v1/applications/document-check", json=APP | {"declared_ncd": 9}).status_code == 422


def test_reading_a_document_publishes_the_result_not_the_text(client):
    body = {
        "application_id": "A-100",
        "kind": "ncd_proof",
        "text": "Aviva Insurance\nPolicyholder: AVA SMITH\nNo Claims Discount: 2 years\n",
        "declared": {"surname": "SMITH", "birth": "1990-01-01", "ncd_years": 6, "postcode_band": 3},
    }
    r = client.post("/v1/documents/read", json=body).json()
    assert r["status"] == "mismatch"
    ev = [e for e in client.app.state.bus.events if isinstance(e, DocumentChecked)][-1]
    assert "Aviva" not in json.dumps(ev.payload()) and "SMITH" not in json.dumps(ev.payload())
    assert client.post("/v1/documents/read", json=body | {"kind": "driver_check"}).status_code == 422


def test_renewal_price_never_above_enbp(client):
    for tenure in (1, 4, 9):
        r = client.post("/v1/renewals/price", json=RENEWAL | {"tenure": tenure, "vulnerable": False, "age": 45}).json()
        assert r["price"] <= r["enbp"]
    r = client.post("/v1/renewals/price", json=RENEWAL).json()
    assert r["price"] <= r["enbp"] and r["capped_by_duty"]
    assert any(isinstance(e, RenewalPriced) for e in client.app.state.bus.events)


def test_registry_and_metrics(client):
    reg = client.get("/v1/oracles").json()
    assert reg["document_check"][0]["stage"] == "production" and reg["document_check"][0]["data_hash"]
    assert "uo_document_check_total" in client.get("/metrics").text
