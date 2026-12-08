"""The renewal-price Oracle as a service sees it: one renewing policy in, a price no higher than the ENBP out."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from uo.domain.events import RenewalPriced
from uo.messaging.bus import EventBus
from uo.renewal import pricing


@dataclass
class RenewingPolicy:
    policy_id: str
    age: int
    ncd: int
    band: int
    vehicle_group: int
    mileage_k: int
    young_named_driver: bool
    claims_last_year: bool
    region: int
    tenure: int
    vulnerable: bool
    aggregator: bool
    previous_price: float

    def book(self) -> pricing.Book:
        x = {
            k: np.array([getattr(self, k)])
            for k in (
                "age",
                "ncd",
                "band",
                "vehicle_group",
                "mileage_k",
                "young_named_driver",
                "claims_last_year",
                "region",
            )
        }
        z = np.zeros(1)
        return pricing.Book(
            1,
            x,
            np.array([self.tenure]),
            np.array([self.vulnerable]),
            np.array([self.aggregator]),
            z,
            z,
            np.array([self.previous_price]),
            z,
        )


class RenewalOracle:
    name = "renewal_price"

    def __init__(
        self, world: dict[str, Any], policy_cfg: dict[str, Any], risk_model, elasticity, bus: EventBus, version="v1"
    ):
        self.world, self.policy_cfg, self.risk_model, self.elasticity, self.bus = (
            world,
            policy_cfg,
            risk_model,
            elasticity,
            bus,
        )
        self.version = version
        self.design = {"kind": "optimise", "enbp_guard": True, "duty_guard": True}

    def decide(self, p: RenewingPolicy) -> dict[str, Any]:
        q = pricing.price(self.world, self.policy_cfg, self.design, p.book(), self.risk_model, self.elasticity)
        price, enbp = round(float(q.price[0]), 2), round(float(q.enbp[0]), 2)
        if price > enbp + 0.005:  # unreachable: enforce_enbp is the last step; kept as a tripwire
            raise RuntimeError(f"renewal price {price} above ENBP {enbp}")
        ev = RenewalPriced(p.policy_id, price, enbp, bool(q.capped_by_enbp[0]), bool(q.capped_by_duty[0]), self.version)
        self.bus.publish(ev)
        return {
            "policy_id": p.policy_id,
            "price": price,
            "enbp": enbp,
            "estimated_claims_cost": round(float(q.r_hat[0]), 2),
            "capped_by_enbp": bool(q.capped_by_enbp[0]),
            "capped_by_duty": bool(q.capped_by_duty[0]),
            "oracle_version": self.version,
        }
