"""Domain events published by the Oracles. Other services (policy admin, validations queue, pricing audit)
subscribe to these instead of calling the Oracles back. Events carry decisions and reasons, never documents."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from uuid import uuid4


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Event:
    @property
    def name(self) -> str:
        return type(self).__name__

    def payload(self) -> dict:
        return {"event": self.name, **asdict(self)}


@dataclass(frozen=True)
class DocumentsRequested(Event):
    application_id: str
    documents: tuple[str, ...]
    reasons: tuple[str, ...]
    oracle_version: str
    audit: bool
    event_id: str = field(default_factory=lambda: uuid4().hex)
    at: str = field(default_factory=_now)


@dataclass(frozen=True)
class DocumentChecked(Event):
    application_id: str
    document: str
    status: str  # clear | mismatch | unreadable
    reason: str
    event_id: str = field(default_factory=lambda: uuid4().hex)
    at: str = field(default_factory=_now)


@dataclass(frozen=True)
class RenewalPriced(Event):
    policy_id: str
    price: float
    enbp: float
    capped_by_enbp: bool
    capped_by_duty: bool
    oracle_version: str
    event_id: str = field(default_factory=lambda: uuid4().hex)
    at: str = field(default_factory=_now)
