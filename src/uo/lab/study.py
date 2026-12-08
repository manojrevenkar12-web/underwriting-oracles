"""The study: every design on the same simulated months, then the release of a retrained Oracle.

Per world (seed):
  P0 history  - the status-quo era: everyone asked for every document, so labels exist for all; v1 is trained here.
  P1 live     - every validation design runs on the same applicants; renewal designs run on the same book.
  P2 next     - v2 is retrained on what P1 taught (labels only where the Oracle looked, plus audits and later
                discoveries) and released by each strategy: keep v1, swap at once, or shadow then canary.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from uo import config as cfgmod
from uo.config import DOCUMENTS, MISREP
from uo.oracles.runtime import controlled_release
from uo.renewal import pricing
from uo.rng import stream
from uo.validation import models, outcomes, policy
from uo.validation.documents import evaluate_reader
from uo.world.applicants import Applications, generate


def _limit_threads():
    """Same numbers on every machine: one thread for BLAS and the boosters' OpenMP loops."""
    from threadpoolctl import threadpool_limits

    return threadpool_limits(limits=1)


def _merge(a: Applications, oa: outcomes.Outcome, b: Applications, ob: outcomes.Outcome):
    xa, xb = a.matrix()[oa.observed], b.matrix()[ob.observed]
    y = {t: np.concatenate([oa.labels[t][oa.observed], ob.labels[t][ob.observed]]) for t in MISREP}
    return np.vstack([xa, xb]), y


def run_world(cfg: cfgmod.Config, split: str, seed: int) -> dict[str, Any]:
    w = cfg.split_world(split)
    vd = cfg.designs["validation"]
    rq = evaluate_reader(seed)
    regions = w["regions"]

    # ---- P0: history, everyone checked by a person
    p0 = generate(w, seed, "history", w["applications"]["history"])
    o0 = outcomes.simulate(w, p0, policy.all_documents(p0), False, rq)
    x0, y0 = p0.matrix()[o0.observed], {t: o0.labels[t][o0.observed] for t in MISREP}
    v1 = models.train("v1", x0, y0)
    score_model = models.train_any(x0, y0)

    # ---- P1: the designs
    p1 = generate(w, seed, "live", w["applications"]["live"])
    x1 = p1.matrix()
    prob1 = v1.predict(x1)
    res: dict[str, Any] = {}
    net: dict[str, np.ndarray] = {}
    runs: dict[str, outcomes.Outcome] = {}
    for name, d in vd.items():
        reader = bool(d.get("reader", False))
        if d["kind"] == "all":
            req = policy.all_documents(p1)
        elif d["kind"] == "rules":
            req = policy.rules(p1)
        elif d["kind"] == "model_alone":
            req = policy.model_alone(p1, score_model.predict_proba(x1)[:, 1], d["threshold"])
        else:
            req = policy.oracle(w, p1, prob1, reader, rq, d["audit_rate"], d["per_document"]).requested
        o = outcomes.simulate(w, p1, req, reader, rq)
        runs[name] = o
        net[name] = o.net_cost
        res[name] = outcomes.summarise(o, p1, regions)

    # ---- P2: retrain on what P1 taught, then release
    xa, ya = _merge(p0, o0, p1, runs["oracle"])
    xn, yn = _merge(p0, o0, p1, runs["minus_audit"])
    candidates = {
        "v2": models.train("v2", xa, ya),
        "v2_no_audit": models.train("v2_no_audit", xn, yn),
        "v2_uncalibrated": models.train("v2_uncalibrated", xa, ya, calibrated=False),
    }
    p2 = generate(w, seed, "next", w["applications"]["next"])
    x2 = p2.matrix()
    od = vd["oracle"]

    def decide(model) -> np.ndarray:
        return policy.oracle(w, p2, model.predict(x2), True, rq, od["audit_rate"], True).requested

    def cost(req: np.ndarray) -> np.ndarray:
        return outcomes.simulate(w, p2, req, True, rq).net_cost

    inc = decide(v1)
    dec = {k: decide(m) for k, m in candidates.items()}
    canary_draw = stream(seed, "next", "canary").random(p2.n)
    release: dict[str, Any] = {}

    def record(name: str, acting: np.ndarray, report=None) -> None:
        o = outcomes.simulate(w, p2, acting, True, rq)
        s = outcomes.summarise(o, p2, regions)
        release[name] = {
            "net_cost_per_1k": s["net_cost_per_1k"],
            "loss_through_per_1k": s["loss_through_per_1k"],
            "honest_asked_share": s["honest_asked_share"],
            "ghost_broking_bound": s["ghost_broking_bound"],
            "ghost_broking_total": s["ghost_broking_total"],
            "report": asdict(report) if report else None,
        }

    record("keep_v1", inc)
    for k in candidates:
        record(f"swap_{k}", dec[k])
    for k in ("v2", "v2_uncalibrated"):
        acting, rep = controlled_release(cfg.designs["release"], inc, dec[k], p2.x["region"], canary_draw, cost, k)
        record(f"release_{k}", acting, rep)

    # ---- renewals
    hx, hc = pricing.history(w, seed)
    rm = pricing.train_risk(hx, hc)
    el = pricing.train_elasticity(w, seed, rm)
    book = pricing.book(w, seed)
    renew = {}
    for name, d in cfg.designs["renewal"].items():
        q = pricing.price(w, cfg.designs["policy"], d, book, rm, el)
        renew[name] = pricing.outcome(w, book, q)

    return {
        "seed": seed,
        "reader": rq,
        "validation": res,
        "net_cost_arrays": net,
        "release": release,
        "renewal": renew,
        "model_lineage": {
            "v1": {"rows": v1.rows, "data_hash": v1.data_hash, "positives": v1.positives},
            **{k: {"rows": m.rows, "data_hash": m.data_hash, "positives": m.positives} for k, m in candidates.items()},
        },
        "p1_first_period": {"applications": p1.n, "misrepresentation_share": float((~p1.honest).mean())},
    }


# ---------------------------------------------------------------------------------------------- aggregation


def _mean_dicts(ds: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in ds[0].items():
        vals = [d[k] for d in ds]
        if isinstance(v, bool) or v is None or isinstance(v, str):
            out[k] = v
        elif isinstance(v, (int, float)):
            out[k] = float(np.mean(vals)) if isinstance(v, float) else int(np.sum(vals))
        elif isinstance(v, dict):
            out[k] = _mean_dicts(vals)
    return out


def _paired(a: list[np.ndarray], b: list[np.ndarray], n_boot: int, seed: int) -> list[float]:
    """Bootstrap the per-1,000-applications saving of b over a, resampling applicants within each world."""
    d = np.concatenate([x - y for x, y in zip(a, b, strict=True)])
    g = np.random.default_rng(seed)
    boots = np.array([d[g.integers(0, d.size, d.size)].mean() for _ in range(n_boot)]) * 1000
    return [float(d.mean() * 1000), float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))]


def study(root: Path, split: str) -> dict[str, Any]:
    cfg = cfgmod.load(root)
    with _limit_threads():
        worlds = [run_world(cfg, split, s) for s in cfg.lab["seeds"][split]]
    nb = cfg.lab["bootstrap"]
    val = {k: _mean_dicts([wd["validation"][k] for wd in worlds]) for k in worlds[0]["validation"]}
    rel = {k: _mean_dicts([wd["release"][k] for wd in worlds]) for k in worlds[0]["release"]}
    rel_reports = {k: [wd["release"][k]["report"] for wd in worlds] for k in worlds[0]["release"]}
    ren = {k: _mean_dicts([wd["renewal"][k] for wd in worlds]) for k in worlds[0]["renewal"]}
    arr = {k: [wd["net_cost_arrays"][k] for wd in worlds] for k in worlds[0]["net_cost_arrays"]}
    summary: dict[str, Any] = {
        "split": split,
        "seeds": cfg.lab["seeds"][split],
        "applications_per_period": sum(wd["p1_first_period"]["applications"] for wd in worlds),
        "reader": _mean_dicts([wd["reader"] for wd in worlds]),
        "validation": val,
        "saving_vs_ask_everyone": _paired(arr["ask_everyone"], arr["oracle"], nb, 11),
        "saving_vs_rules": _paired(arr["rules"], arr["oracle"], nb, 12),
        "saving_vs_model_alone": _paired(arr["model_alone"], arr["oracle"], nb, 13),
        "release": rel,
        "release_reports": rel_reports,
        "renewal": ren,
        "lineage": [wd["model_lineage"] for wd in worlds],
    }
    summary["derived"] = derived(summary)
    return summary


def derived(s: dict[str, Any]) -> dict[str, float]:
    v, r, rn = s["validation"], s["release"], s["renewal"]
    ae, orc, rl = v["ask_everyone"], v["oracle"], v["rules"]
    keep, good, bad = (
        r["keep_v1"]["net_cost_per_1k"],
        r["swap_v2"]["net_cost_per_1k"],
        r["swap_v2_uncalibrated"]["net_cost_per_1k"],
    )
    reports = s["release_reports"]
    return {
        "uncalibrated_stopped_in_shadow_worlds": sum(
            1 for x in reports["release_v2_uncalibrated"] if x and x["outcome"] == "rejected_in_shadow"
        ),
        "v2_promoted_worlds": sum(1 for x in reports["release_v2"] if x and x["outcome"] == "promoted"),
        "reader_min_honest_clear": min(v["honest_clear"] for v in s["reader"].values()),
        "renewal_margin_per_renewal_oracle": rn["oracle"]["margin_per_renewal_offered"],
        "net_cost_cut_vs_ask_everyone": 1 - orc["net_cost_per_1k"] / ae["net_cost_per_1k"],
        "net_cost_cut_vs_rules": 1 - orc["net_cost_per_1k"] / rl["net_cost_per_1k"],
        "net_cost_cut_vs_model_alone": 1 - orc["net_cost_per_1k"] / v["model_alone"]["net_cost_per_1k"],
        "loss_through_ratio_vs_ask_everyone": orc["loss_through_per_1k"] / ae["loss_through_per_1k"],
        "review_cost_per_document_cut": 1
        - (orc["review_cost_per_1k"] / orc["documents_per_100"])
        / (v["minus_reader"]["review_cost_per_1k"] / v["minus_reader"]["documents_per_100"]),
        "reader_net_cost_cut": 1 - orc["net_cost_per_1k"] / v["minus_reader"]["net_cost_per_1k"],
        "honest_asked_share_oracle": orc["honest_asked_share"],
        "ghost_broking_stopped_share_oracle": 1 - orc["ghost_broking_bound"] / max(1, orc["ghost_broking_total"]),
        "v2_gain_over_v1": 1 - good / keep,
        "uncalibrated_swap_regression": bad / keep - 1,
        "release_v2_capture": (keep - r["release_v2"]["net_cost_per_1k"]) / max(1e-9, keep - good),
        "release_uncalibrated_vs_keep": r["release_v2_uncalibrated"]["net_cost_per_1k"] / keep - 1,
        "audit_value_in_p2": r["swap_v2_no_audit"]["net_cost_per_1k"] / good - 1,
        "renewal_enbp_breaches_oracle": rn["oracle"]["enbp_breaches"],
        "renewal_enbp_breach_share_model_alone": rn["model_alone"]["enbp_breach_share"],
        "renewal_vulnerable_margin_ratio_oracle": rn["oracle"]["vulnerable_margin_ratio"],
        "renewal_duty_guard_cost_per_renewal": rn["minus_duty_guard"]["margin_per_renewal_offered"]
        - rn["oracle"]["margin_per_renewal_offered"],
    }


def _round(x: Any) -> Any:
    if isinstance(x, float):
        return round(x, 6)
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_round(v) for v in x]
    return x


def result_hash(summary: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(_round(summary), sort_keys=True).encode()).hexdigest()[:16]


def write(root: Path, split: str, summary: dict[str, Any]) -> str:
    out = {"split": split, "hash": result_hash(summary), "summary": _round(summary)}
    path = root / "results" / f"{split}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    return out["hash"]


__all__ = ["DOCUMENTS", "result_hash", "run_world", "study", "write"]
