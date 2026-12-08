"""Data and model lineage: the training data is a DVC-tracked file, every model version is an MLflow run.

  uo data   write data/history.npz: the status-quo era's applications, labels and which ones were observed
  uo train  train the document-check models on it, measure them on the next month against the simulation's
            truth, log params, metrics and the data hash to MLflow, and register the version (alias: candidate)

dvc.yaml chains data -> train -> study, so `dvc repro` reruns only what changed and `dvc push` stores the data
and models next to the code version that made them (remote: the S3 bucket in infra/terraform).
"""

from __future__ import annotations

import contextlib
import json
import os
import pickle
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score
from threadpoolctl import threadpool_limits

from uo import config as cfgmod
from uo.config import MISREP
from uo.validation import models, outcomes, policy
from uo.validation.documents import evaluate_reader
from uo.world.applicants import FEATURES, generate

SEED = 1


def write_data(root: Path) -> Path:
    cfg = cfgmod.load(root)
    w = cfg.split_world("dev")
    rq = evaluate_reader(SEED)
    p0 = generate(w, SEED, "history", w["applications"]["history"])
    o0 = outcomes.simulate(w, p0, policy.all_documents(p0), False, rq)
    out = root / "data" / "history.npz"
    out.parent.mkdir(parents=True, exist_ok=True)
    arrays: dict[str, np.ndarray] = {"x": p0.matrix(), "observed": o0.observed, "features": np.array(FEATURES)}
    arrays |= {f"y_{t}": o0.labels[t] for t in MISREP}
    np.savez_compressed(out, **arrays)  # type: ignore[arg-type]
    return out


def train(root: Path, tracking_uri: str | None = None) -> dict:
    cfg = cfgmod.load(root)
    d = np.load(root / "data" / "history.npz")
    obs = d["observed"]
    x, y = d["x"][obs], {t: d[f"y_{t}"][obs] for t in MISREP}
    with threadpool_limits(1):
        rm = models.train("v1", x, y)
        w = cfg.split_world("dev")
        live = generate(w, SEED, "live", w["applications"]["live"])
        p = rm.predict(live.matrix())
    metrics = {f"auc_{t}": float(roc_auc_score(live.truth[t], p[:, j])) for j, t in enumerate(MISREP)}
    metrics |= {f"mean_p_{t}": float(p[:, j].mean()) for j, t in enumerate(MISREP)}
    metrics |= {f"base_rate_{t}": float(live.truth[t].mean()) for t in MISREP}
    (root / "models").mkdir(exist_ok=True)
    with open(root / "models" / "document_check.pkl", "wb") as f:
        pickle.dump(rm, f)
    (root / "metrics").mkdir(exist_ok=True)
    record = {"version": rm.name, "data_hash": rm.data_hash, "rows": rm.rows, "positives": rm.positives, **metrics}
    (root / "metrics" / "train.json").write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
    _log_mlflow(record, tracking_uri or os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{root / 'mlflow.db'}"))
    return record


def _log_mlflow(record: dict, uri: str) -> None:
    try:
        import mlflow  # pyright: ignore[reportMissingImports]
    except ImportError:  # the lineage extra is optional; the study never needs it
        return
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("document_check")
    with mlflow.start_run(run_name=record["version"]) as run:
        mlflow.set_tags({"data_hash": record["data_hash"], "oracle": "document_check"})
        mlflow.log_params({"rows": record["rows"], **{f"positives_{k}": v for k, v in record["positives"].items()}})
        mlflow.log_metrics({k: v for k, v in record.items() if k.startswith(("auc_", "mean_p_", "base_rate_"))})
        mlflow.log_dict(record, "lineage.json")
    client = mlflow.MlflowClient()
    with contextlib.suppress(Exception):  # already registered
        client.create_registered_model("document_check")
    mv = client.create_model_version(
        "document_check",
        f"runs:/{run.info.run_id}/lineage.json",
        run.info.run_id,
        tags={"data_hash": record["data_hash"]},
    )
    client.set_registered_model_alias("document_check", "candidate", mv.version)
