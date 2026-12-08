"""HTTP service for the two Oracles.

  POST /v1/applications/document-check   which documents to ask this applicant for, with reasons
  POST /v1/documents/read                read a document's OCR text and compare it with the declaration
  POST /v1/renewals/price                renewal price, never above the ENBP
  GET  /v1/oracles                       model versions and the data each was trained on
  GET  /metrics                          Prometheus text format
  GET  /healthz

Models are trained at start-up from the simulated history (seconds), so the service runs anywhere without
artefacts. In production they would be loaded from the registry instead.
"""

from __future__ import annotations

import logging
import os
from collections import Counter
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from threadpoolctl import threadpool_limits

from uo import config as cfgmod
from uo.config import DOCUMENTS
from uo.messaging.bus import from_env
from uo.oracles.runtime import ModelVersion, Registry
from uo.renewal import pricing
from uo.renewal.oracle import RenewalOracle, RenewingPolicy
from uo.validation import models, outcomes, policy
from uo.validation.documents import Declaration, evaluate_reader
from uo.validation.oracle import ApplicationFacts, ValidationOracle
from uo.world.applicants import generate

log = logging.getLogger("uo.service")


class ApplicationIn(BaseModel):
    application_id: str = Field(min_length=1, max_length=64)
    age: int = Field(ge=17, le=100)
    years_licensed: int = Field(ge=0, le=83)
    declared_ncd: int = Field(ge=0, le=30)
    postcode_band: int = Field(ge=1, le=10)
    vehicle_group: int = Field(ge=1, le=50)
    mileage_k: int = Field(ge=1, le=100)
    aggregator: bool
    region: int = Field(ge=0, le=4)
    email_age_days: float = Field(ge=0)
    device_quotes: int = Field(ge=1)
    requotes: int = Field(ge=0)
    card_mismatch: bool = False
    credit_header_match: bool = True
    young_named_driver: bool = False
    referrer_social: bool = False
    night_quote: bool = False


class DeclaredIn(BaseModel):
    surname: str
    birth: date
    ncd_years: int = Field(ge=0, le=30)
    postcode_band: int = Field(ge=1, le=10)


class DocumentIn(BaseModel):
    application_id: str
    kind: str
    text: str = Field(max_length=20000)
    declared: DeclaredIn


class RenewalIn(BaseModel):
    policy_id: str
    age: int = Field(ge=17, le=100)
    ncd: int = Field(ge=0, le=30)
    band: int = Field(ge=1, le=10)
    vehicle_group: int = Field(ge=1, le=50)
    mileage_k: int = Field(ge=1, le=100)
    young_named_driver: bool = False
    claims_last_year: bool = False
    region: int = Field(ge=0, le=4)
    tenure: int = Field(ge=1, le=60)
    vulnerable: bool = False
    aggregator: bool = True
    previous_price: float = Field(gt=0)


def create_app(root: Path | str = ".", seed: int = 7, history: int | None = None) -> FastAPI:
    root = Path(root)
    cfg = cfgmod.load(root)
    world = cfg.split_world("dev")
    if history:
        world["applications"] = {**world["applications"], "history": history}
        world["renewals"] = {**world["renewals"], "history_policies": history, "customers": history}
    bus = from_env(os.environ.get("RABBITMQ_URL"))
    registry = Registry()
    counters: Counter[str] = Counter()

    with threadpool_limits(1):
        rq = evaluate_reader(seed, per_kind=300)
        p0 = generate(world, seed, "history", world["applications"]["history"])
        o0 = outcomes.simulate(world, p0, policy.all_documents(p0), False, rq)
        x0 = p0.matrix()[o0.observed]
        v1 = models.train("v1", x0, {t: v[o0.observed] for t, v in o0.labels.items()})
        hx, hc = pricing.history(world, seed)
        rm = pricing.train_risk(hx, hc)
        el = pricing.train_elasticity(world, seed, rm)
    registry.register(ModelVersion("document_check", "v1", v1.data_hash, v1.rows, "production"))
    registry.register(ModelVersion("renewal_price", "v1", "history-claims", int(hx.shape[0]), "production"))
    validation = ValidationOracle(world, v1, rq, bus, cfg.designs["validation"]["oracle"]["audit_rate"])
    renewal = RenewalOracle(world, cfg.designs["policy"], rm, el, bus)

    app = FastAPI(title="underwriting-oracles", version="0.1.0")
    app.state.bus, app.state.registry = bus, registry

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "oracles": [validation.name, renewal.name]}

    @app.post("/v1/applications/document-check")
    def document_check(a: ApplicationIn):
        if a.declared_ncd > a.years_licensed:
            raise HTTPException(422, "declared NCD cannot exceed years licensed")
        with threadpool_limits(1):
            out = validation.decide(ApplicationFacts(**a.model_dump()))
        counters["document_check_total"] += 1
        for d in out["documents"]:
            counters[f'documents_requested_total{{document="{d}"}}'] += 1
        log.info("document_check application=%s documents=%d", a.application_id, len(out["documents"]))
        return out

    @app.post("/v1/documents/read")
    def read_document(d: DocumentIn):
        if d.kind not in DOCUMENTS or d.kind == "driver_check":
            raise HTTPException(422, f"no reader for {d.kind}")
        r = validation.check(d.application_id, d.kind, d.text, Declaration(**d.declared.model_dump()))
        counters[f'documents_read_total{{status="{r.status}"}}'] += 1
        return {"status": r.status, "fields": r.fields, "reason": r.reason}

    @app.post("/v1/renewals/price")
    def renewal_price(p: RenewalIn):
        with threadpool_limits(1):
            out = renewal.decide(RenewingPolicy(**p.model_dump()))
        counters["renewals_priced_total"] += 1
        if out["capped_by_enbp"]:
            counters["renewals_capped_by_enbp_total"] += 1
        return out

    @app.get("/v1/oracles")
    def oracles():
        return {k: [vars(v) for v in vs] for k, vs in registry.versions.items()}

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics():
        return "".join(f"uo_{k} {v}\n" for k, v in sorted(counters.items()))

    return app
