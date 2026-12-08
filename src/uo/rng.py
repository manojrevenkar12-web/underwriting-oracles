"""Same luck for every design: every random draw is keyed by (seed, period, purpose), never by call order."""

from __future__ import annotations

import zlib

import numpy as np


def stream(seed: int, period: str, purpose: str) -> np.random.Generator:
    key = [seed, zlib.crc32(period.encode()), zlib.crc32(purpose.encode())]
    return np.random.default_rng(np.random.SeedSequence(key))


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def shift_to_mean(raw_logit: np.ndarray, target: float, mask: np.ndarray | None = None) -> np.ndarray:
    """Add one constant to a logit so the mean probability (over mask) equals target. Bisection, deterministic."""
    sel = raw_logit if mask is None else raw_logit[mask]
    if sel.size == 0:
        return raw_logit
    lo, hi = -30.0, 30.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if sigmoid(sel + mid).mean() < target:
            lo = mid
        else:
            hi = mid
    return raw_logit + (lo + hi) / 2
