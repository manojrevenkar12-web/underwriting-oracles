"""Settings live in configs/*.yml; code reads them here and nowhere else."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DOCUMENTS = ("ncd_proof", "driver_check", "address_proof", "identity_check")
MISREP = ("ncd_inflation", "fronting", "address", "ghost_broking")


@dataclass(frozen=True)
class Config:
    world: dict[str, Any]
    designs: dict[str, Any]
    lab: dict[str, Any]

    def split_world(self, split: str) -> dict[str, Any]:
        """The world for a split, with that split's shocks folded in."""
        w = {k: v for k, v in self.world.items()}
        w["shock"] = dict(self.world.get("shocks", {}).get(split, {}))
        return w


def load(root: Path | str = ".") -> Config:
    root = Path(root)

    def read(name: str) -> dict[str, Any]:
        with open(root / "configs" / name) as f:
            return yaml.safe_load(f)

    return Config(world=read("world.yml"), designs=read("designs.yml"), lab=read("lab.yml"))
