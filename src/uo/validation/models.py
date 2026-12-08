"""Models behind the document-check Oracle: one calibrated probability per kind of misrepresentation.

The models only estimate. What to ask for is decided in code (policy.py) from these probabilities and the
costs in configs/world.yml.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier

from uo.config import MISREP
from uo.world.applicants import FEATURES


def _booster(balanced: bool = False) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_iter=160,
        learning_rate=0.07,
        max_leaf_nodes=15,
        min_samples_leaf=40,
        l2_regularization=1.0,
        class_weight="balanced" if balanced else None,
        categorical_features=[FEATURES.index("region")],  # type: ignore[arg-type]
        random_state=0,
    )


@dataclass
class RiskModel:
    """Per-type probabilities of misrepresentation, with the lineage needed to register it."""

    name: str
    models: dict[str, object] = field(default_factory=dict)
    data_hash: str = ""
    rows: int = 0
    positives: dict[str, int] = field(default_factory=dict)

    def predict(self, x: np.ndarray) -> np.ndarray:
        out = np.zeros((x.shape[0], len(MISREP)))
        for j, t in enumerate(MISREP):
            m = self.models.get(t)
            if m is None:
                continue
            out[:, j] = m.predict_proba(x)[:, 1]  # type: ignore[attr-defined]
        return out


def data_hash(x: np.ndarray, y: dict[str, np.ndarray]) -> str:
    h = hashlib.sha256(np.ascontiguousarray(np.round(x, 6)).tobytes())
    for t in MISREP:
        h.update(np.ascontiguousarray(y[t]).tobytes())
    return h.hexdigest()[:16]


def train(name: str, x: np.ndarray, y: dict[str, np.ndarray], calibrated: bool = True) -> RiskModel:
    """Fit one classifier per kind. calibrated=False reproduces a common bug: class weights, no calibration."""
    rm = RiskModel(name=name, data_hash=data_hash(x, y), rows=int(x.shape[0]))
    for t in MISREP:
        yt = y[t].astype(int)
        rm.positives[t] = int(yt.sum())
        if yt.sum() < 10:
            continue
        if calibrated:
            m = CalibratedClassifierCV(_booster(), method="isotonic", cv=3)
        else:
            m = _booster(balanced=True)
        m.fit(x, yt)
        rm.models[t] = m
    return rm


def train_any(x: np.ndarray, y: dict[str, np.ndarray]) -> HistGradientBoostingClassifier:
    """The single risk score that 'model_alone' uses: any misrepresentation at all."""
    yany = np.any(np.column_stack([y[t] for t in MISREP]), axis=1).astype(int)
    m = _booster()
    m.fit(x, yany)
    return m
