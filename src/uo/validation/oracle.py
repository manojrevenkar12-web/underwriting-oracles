"""The document-check Oracle as a service sees it: one application in, documents to ask for and why out."""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from typing import Any

import numpy as np

from uo.config import DOCUMENTS, MISREP
from uo.domain.events import DocumentChecked, DocumentsRequested
from uo.messaging.bus import EventBus
from uo.validation import documents, policy
from uo.validation.models import RiskModel
from uo.world.applicants import FEATURES, Applications


@dataclass
class ApplicationFacts:
    """What the quote journey knows about an applicant. No names, no documents."""

    application_id: str
    age: int
    years_licensed: int
    declared_ncd: int
    postcode_band: int
    vehicle_group: int
    mileage_k: int
    aggregator: bool
    region: int
    email_age_days: float
    device_quotes: int
    requotes: int
    card_mismatch: bool
    credit_header_match: bool
    young_named_driver: bool
    referrer_social: bool
    night_quote: bool

    def batch(self, audit_rate: float) -> Applications:
        x = {
            "age": self.age,
            "years_licensed": self.years_licensed,
            "declared_ncd": self.declared_ncd,
            "ncd_gap": self.years_licensed - self.declared_ncd,
            "postcode_band": self.postcode_band,
            "vehicle_group": self.vehicle_group,
            "mileage_k": self.mileage_k,
            "aggregator": self.aggregator,
            "region": self.region,
            "log_email_age": float(np.log1p(self.email_age_days)),
            "device_quotes": self.device_quotes,
            "requotes": self.requotes,
            "card_mismatch": self.card_mismatch,
            "credit_header_match": self.credit_header_match,
            "young_named_driver": self.young_named_driver,
            "referrer_social": self.referrer_social,
            "night_quote": self.night_quote,
        }
        # audit draw keyed by the application id: the same application always gets the same answer
        u = (zlib.crc32(self.application_id.encode()) % 1_000_000) / 1_000_000
        return Applications(
            n=1,
            x={k: np.array([v]) for k, v in x.items()},
            truth={t: np.array([False]) for t in MISREP},
            u={"audit": np.array([u if audit_rate > 0 else 1.0])},
        )


class ValidationOracle:
    name = "document_check"

    def __init__(self, world: dict[str, Any], model: RiskModel, reader_quality: dict, bus: EventBus, audit_rate=0.02):
        self.world, self.model, self.rq, self.bus, self.audit_rate = world, model, reader_quality, bus, audit_rate
        self.version = model.name

    def decide(self, facts: ApplicationFacts) -> dict[str, Any]:
        apps = facts.batch(self.audit_rate)
        x = np.column_stack([apps.x[f].astype(float) for f in FEATURES])
        p = self.model.predict(x)
        d = policy.oracle(self.world, apps, p, True, self.rq, self.audit_rate, True)
        docs = tuple(doc for j, doc in enumerate(DOCUMENTS) if d.requested[0, j])
        reasons = tuple(d.reasons(0))
        self.bus.publish(DocumentsRequested(facts.application_id, docs, reasons, self.version, bool(d.audit[0])))
        return {
            "application_id": facts.application_id,
            "documents": list(docs),
            "reasons": list(reasons),
            "probabilities": {t: round(float(p[0, j]), 5) for j, t in enumerate(MISREP)},
            "oracle_version": self.version,
        }

    def check(self, application_id: str, kind: str, text: str, declared: documents.Declaration) -> documents.Reading:
        r = documents.read(kind, text, declared)
        self.bus.publish(DocumentChecked(application_id, kind, r.status, r.reason))
        return r
