"""README and charts, generated from results/. Prose lives in docs/README.template.md ($placeholders)."""

from __future__ import annotations

import json
from pathlib import Path
from string import Template
from typing import Any

NAMES = {
    "ask_everyone": "Ask everyone for everything (status quo)",
    "rules": "Hand-written rules",
    "model_alone": "One risk score, every document",
    "oracle": "**Document-check Oracle**",
    "minus_reader": "Oracle without the reader",
    "minus_per_document": "Oracle, all documents or none",
    "minus_audit": "Oracle without random audits",
}
RELEASE = {
    "keep_v1": "Keep v1",
    "swap_v2": "Swap in v2 at once",
    "swap_v2_no_audit": "Swap in v2 trained without audits",
    "swap_v2_uncalibrated": "Swap in the uncalibrated v2 at once",
    "release_v2": "Release v2 through shadow and canary",
    "release_v2_uncalibrated": "Release the uncalibrated v2 through shadow and canary",
}
RENEWAL = {
    "price_walking": "Price walking (banned since 2022, for scale)",
    "enbp_cap": "Price walking cut to the ENBP",
    "flat_enbp": "Everyone at the ENBP",
    "model_alone": "Margin-maximising model, no guards",
    "oracle": "**Renewal Oracle** (ENBP and Consumer Duty guards)",
    "minus_duty_guard": "Oracle without the Consumer Duty guard",
}

INK, SOFT, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00a888", "#f2a600"
FONT = 'font-family="Inter, -apple-system, Segoe UI, Helvetica, Arial, sans-serif"'


def _obs(v: float | None) -> str:
    if v is None:
        return "–"
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:.4g}"


def gbp(x: float) -> str:
    return f"£{x:,.0f}"


def pct(x: float, d: int = 1) -> str:
    return f"{100 * x:.{d}f}%"


def _svg(w: int, h: int, body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" {FONT}><rect width="{w}" height="{h}" fill="#ffffff"/>{body}</svg>\n'


def stacked_chart(val: dict[str, Any], title: str) -> str:
    order = sorted(val, key=lambda k: val[k]["net_cost_per_1k"])
    parts = [
        ("loss_through_per_1k", "Misrepresentation let through", BLUE),
        ("lost_margin_per_1k", "Honest sales lost to friction", ORANGE),
        ("review_cost_per_1k", "Review time", AQUA),
    ]
    left, top, width, row = 290.0, 64.0, 360.0, 28.0
    raw = max(v["net_cost_per_1k"] for v in val.values()) * 1.12
    step = next(s for s in (2000, 2500, 5000, 10000, 12500, 15000, 20000, 25000, 50000) if s * 4 >= raw)
    mx = step * 4
    h = int(top + row * len(order) + 56)
    b = [
        f'<text x="16" y="24" font-size="15" font-weight="600" fill="{INK}">{title}</text>',
        f'<text x="16" y="43" font-size="12" fill="{SOFT}">Net cost per 1,000 applications, GBP. Same applicants and same luck for every design.</text>',
    ]
    for k in range(0, 5):
        v = mx * k / 4
        x = left + width * k / 4
        b.append(f'<line x1="{x:.1f}" y1="{top - 6}" x2="{x:.1f}" y2="{h - 44}" stroke="{GRID}"/>')
        b.append(
            f'<text x="{x:.1f}" y="{h - 30}" font-size="11" fill="{SOFT}" text-anchor="middle">£{v / 1000:g}k</text>'
        )
    for i, name in enumerate(order):
        y = top + i * row
        label = NAMES.get(name, name).replace("**", "")
        weight = ' font-weight="600"' if name == "oracle" else ""
        b.append(
            f'<text x="{left - 10}" y="{y + 15}" font-size="12" fill="{INK}" text-anchor="end"{weight}>{label}</text>'
        )
        x = left
        for key, _, colour in parts:
            wv = val[name][key] / mx * width
            if wv > 2:
                b.append(f'<rect x="{x:.1f}" y="{y + 4}" width="{wv - 2:.1f}" height="16" rx="2" fill="{colour}"/>')
            x += wv
        b.append(
            f'<text x="{x + 6:.1f}" y="{y + 16}" font-size="12" fill="{INK}">{gbp(val[name]["net_cost_per_1k"])}</text>'
        )
    lx = 16
    for _, lab, colour in parts:
        b.append(f'<rect x="{lx}" y="{h - 18}" width="12" height="12" rx="2" fill="{colour}"/>')
        b.append(f'<text x="{lx + 18}" y="{h - 8}" font-size="12" fill="{INK}">{lab}</text>')
        lx += 240
    return _svg(720, h, "".join(b))


def bar_chart(
    items: list[tuple[str, float, str]], title: str, sub: str, fmt, ref: float | None = None, ref_label: str = ""
) -> str:
    left, top, width, row = 300.0, 64.0, 360.0, 28.0
    mx = max(max(v for _, v, _ in items), ref or 0) * 1.15
    h = int(top + row * len(items) + 40)
    b = [
        f'<text x="16" y="24" font-size="15" font-weight="600" fill="{INK}">{title}</text>',
        f'<text x="16" y="43" font-size="12" fill="{SOFT}">{sub}</text>',
    ]
    for i, (label, v, colour) in enumerate(items):
        y = top + i * row
        w = max(2.0, v / mx * width)
        b.append(f'<text x="{left - 10}" y="{y + 15}" font-size="12" fill="{INK}" text-anchor="end">{label}</text>')
        b.append(f'<rect x="{left}" y="{y + 4}" width="{w:.1f}" height="16" rx="2" fill="{colour}"/>')
        b.append(f'<text x="{left + w + 6:.1f}" y="{y + 16}" font-size="12" fill="{INK}">{fmt(v)}</text>')
    if ref is not None:
        x = left + ref / mx * width
        b.append(
            f'<line x1="{x:.1f}" y1="{top - 4}" x2="{x:.1f}" y2="{h - 30}" stroke="{INK}" stroke-dasharray="4 3"/>'
        )
        b.append(f'<text x="{x + 4:.1f}" y="{h - 16}" font-size="11" fill="{SOFT}">{ref_label}</text>')
    return _svg(720, h, "".join(b))


def write(root: Path) -> None:
    dev = json.loads((root / "results" / "dev.json").read_text())
    held_path = root / "results" / "heldout.json"
    has_held = held_path.exists()
    cur = json.loads(held_path.read_text()) if has_held else dev
    s = cur["summary"]
    from uo.lab import claims as claims_mod

    claims = (
        json.loads((root / "results" / "heldout_claims.json").read_text())["claims"]
        if has_held
        else claims_mod.check(s, claims_mod.load_claims(root)["claims"])
    )
    v, r, rn, d = s["validation"], s["release"], s["renewal"], s["derived"]
    split = "held-out" if has_held else "dev"

    def vrow(k: str) -> str:
        x = v[k]
        return (
            f"| {NAMES[k]} | {gbp(x['net_cost_per_1k'])} | {gbp(x['loss_through_per_1k'])} | {gbp(x['lost_margin_per_1k'])} | "
            f"{gbp(x['review_cost_per_1k'])} | {x['documents_per_100']:.0f} | {pct(x['honest_asked_share'], 0)} | "
            f"{x['ghost_broking_total'] - x['ghost_broking_bound']} of {x['ghost_broking_total']} |"
        )

    vtable = "\n".join(
        [
            "| Design | Net cost per 1,000 applications | Misrepresentation let through | Honest sales lost | Review time | Documents per 100 applications | Honest applicants asked | Ghost-broked applications stopped |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        + [
            vrow(k)
            for k in (
                "ask_everyone",
                "rules",
                "model_alone",
                "oracle",
                "minus_reader",
                "minus_per_document",
                "minus_audit",
            )
        ]
    )
    o = v["oracle"]
    regions = " · ".join(f"{k} {pct(x, 0)}" for k, x in o["honest_asked_by_region"].items())
    ages = " · ".join(f"{k} {pct(x, 0)}" for k, x in o["honest_asked_by_age"].items())

    rtable_rows = [
        "| Strategy for next month | Net cost per 1,000 applications | vs keeping v1 | What the release did |",
        "|---|---:|---:|---|",
    ]
    keep = r["keep_v1"]["net_cost_per_1k"]
    for k, lab in RELEASE.items():
        rep = s["release_reports"][k]
        what = ""
        if rep[0]:
            what = "; ".join(f"{x['outcome'].replace('_', ' ')} ({x['reason']})" for x in rep)
        rtable_rows.append(
            f"| {lab} | {gbp(r[k]['net_cost_per_1k'])} | {pct(r[k]['net_cost_per_1k'] / keep - 1):>6} | {what} |"
        )
    rtable = "\n".join(rtable_rows)

    ntable_rows = [
        "| Renewal design | Margin per renewal offered | Retention | ENBP breaches | Long-tenure price ÷ ENBP | Vulnerable margin over true cost | Others' margin over true cost |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for k, lab in RENEWAL.items():
        x = rn[k]
        ntable_rows.append(
            f"| {lab} | {gbp(x['margin_per_renewal_offered'])} | {pct(x['retention'], 0)} | {pct(x['enbp_breach_share'], 0)} | "
            f"{x['price_over_enbp_long_tenure']:.2f} | {pct(x['vulnerable_margin_ratio'], 0)} | {pct(x['other_margin_ratio'], 0)} |"
        )
    ntable = "\n".join(ntable_rows)

    held_n = sum(1 for c in claims if c["held"])
    ctable = "\n".join(
        ["| Claim | Threshold | Observed | Held |", "|---|---:|---:|:---:|"]
        + [
            f"| {c['text']} | {c['op']} {c['value']} | {_obs(c['observed'])} | {'yes' if c['held'] else 'no'} |"
            for c in claims
        ]
    )
    claims_line = (
        f"**{held_n} of {len(claims)} pre-registered claims held on the held-out worlds.**"
        if has_held
        else f"Checked against dev only ({held_n} of {len(claims)} hold); the held-out run decides."
    )

    dev_vs = ""
    if has_held:
        dv, dd = dev["summary"]["validation"]["oracle"], dev["summary"]["derived"]
        dev_vs = "\n".join(
            [
                "| Document-check Oracle | Dev (tuned on) | Held-out (run once) |",
                "|---|---:|---:|",
                f"| Net cost per 1,000 applications | {gbp(dv['net_cost_per_1k'])} | {gbp(o['net_cost_per_1k'])} |",
                f"| Cut against asking everyone | {pct(dd['net_cost_cut_vs_ask_everyone'])} | {pct(d['net_cost_cut_vs_ask_everyone'])} |",
                f"| Cut against hand-written rules | {pct(dd['net_cost_cut_vs_rules'])} | {pct(d['net_cost_cut_vs_rules'])} |",
                f"| Honest applicants asked | {pct(dd['honest_asked_share_oracle'])} | {pct(d['honest_asked_share_oracle'])} |",
                f"| Ghost-broked applications stopped | {pct(dd['ghost_broking_stopped_share_oracle'])} | {pct(d['ghost_broking_stopped_share_oracle'])} |",
                f"| Retrained v2 against v1, next month | {pct(-dd['v2_gain_over_v1'])} | {pct(-d['v2_gain_over_v1'])} |",
            ]
        )

    charts = root / "docs" / "charts"
    charts.mkdir(parents=True, exist_ok=True)
    (charts / "net_cost.svg").write_text(stacked_chart(v, f"What each design costs ({split} worlds)"))
    short = {
        "keep_v1": "Keep v1",
        "swap_v2": "v2, swapped in at once",
        "swap_v2_no_audit": "v2 without audits, swapped in",
        "swap_v2_uncalibrated": "Uncalibrated v2, swapped in",
        "release_v2": "v2, shadow + canary",
        "release_v2_uncalibrated": "Uncalibrated v2, shadow + canary",
    }
    rel_items = [
        (
            short[k],
            r[k]["net_cost_per_1k"],
            BLUE if k.startswith("release") else ("#b8b8b8" if k == "keep_v1" else ORANGE),
        )
        for k in RELEASE
    ]
    (charts / "release.svg").write_text(
        bar_chart(
            rel_items,
            f"Next month, by release strategy ({split} worlds)",
            "Net cost per 1,000 applications, GBP. Blue: released through shadow and canary.",
            gbp,
            keep,
            "keep v1",
        )
    )
    ren_items = [
        (
            RENEWAL[k].replace("**", "").split(" (")[0],
            rn[k]["price_over_enbp_long_tenure"],
            ORANGE if rn[k]["enbp_breaches"] else BLUE,
        )
        for k in RENEWAL
    ]
    (charts / "renewal.svg").write_text(
        bar_chart(
            ren_items,
            f"Renewal price ÷ ENBP, customers with 5+ years' tenure ({split} worlds)",
            "Above 1.00 breaks ICOBS 6B.2.1R. Orange: designs that breach for some customers.",
            lambda x: f"{x:.2f}",
            1.0,
            "ENBP",
        )
    )

    rd = s["reader"]
    reader_table = "\n".join(
        [
            "| Document | Honest documents cleared without a person | Contradicting documents flagged |",
            "|---|---:|---:|",
        ]
        + [f"| {k.replace('_', ' ')} | {pct(x['honest_clear'])} | {pct(x['mismatch_recall'])} |" for k, x in rd.items()]
    )
    lin = s["lineage"][0]
    lineage = "\n".join(
        ["| Model | Rows trained on | Data hash | Positives (NCD / fronting / address / ghost) |", "|---|---:|---|---|"]
        + [
            f"| {k} | {x['rows']:,} | `{x['data_hash']}` | {' / '.join(str(x['positives'][t]) for t in ('ncd_inflation', 'fronting', 'address', 'ghost_broking'))} |"
            for k, x in lin.items()
        ]
    )

    t = Template((root / "docs" / "README.template.md").read_text())
    out = t.substitute(
        split=split,
        split_note=(
            f"Numbers are from the held-out worlds (seeds {', '.join(map(str, s['seeds']))}), run once after the claims were committed. Dev numbers are in `results/dev.json`."
            if has_held
            else "The held-out worlds have not run yet. Numbers are from the dev worlds the designs were tuned on."
        ),
        applications=f"{s['applications_per_period']:,}",
        cut_status_quo=pct(d["net_cost_cut_vs_ask_everyone"], 0),
        cut_rules=pct(d["net_cost_cut_vs_rules"], 0),
        cut_model=pct(d["net_cost_cut_vs_model_alone"], 0),
        saving_rules=f"{gbp(s['saving_vs_rules'][0])} (95% interval {gbp(s['saving_vs_rules'][1])} to {gbp(s['saving_vs_rules'][2])})",
        honest_asked=pct(d["honest_asked_share_oracle"], 0),
        loss_ratio=f"{d['loss_through_ratio_vs_ask_everyone']:.1f}",
        ghost=pct(d["ghost_broking_stopped_share_oracle"], 0),
        review_cut=pct(d["review_cost_per_document_cut"], 0),
        vtable=vtable,
        regions=regions,
        ages=ages,
        rtable=rtable,
        uncal=pct(d["uncalibrated_swap_regression"], 0),
        ntable=ntable,
        claims_line=claims_line,
        ctable=ctable,
        dev_vs=dev_vs,
        reader_table=reader_table,
        lineage=lineage,
        hash=cur["hash"],
        dev_hash=dev["hash"],
        duty_cost=gbp(d["renewal_duty_guard_cost_per_renewal"]),
        findings=_findings(s, claims, has_held),
    )
    (root / "README.md").write_text(out)


# Read after the held-out run, from numbers already in this README. They explain; they change no result.
NOTES = {
    "fewer_honest_asked": lambda s: (
        f"Ghost broking is three times as common in these worlds, so an identity check is worth its friction for "
        f"almost everyone. The Oracle asked {pct(s['validation']['oracle']['honest_asked_share'], 0)} of honest "
        f"applicants for something, but {s['validation']['oracle']['documents_per_100']:.0f} documents per 100 "
        f"applications against the status quo's 400, and it still cost "
        f"{pct(s['derived']['net_cost_cut_vs_ask_everyone'], 0)} less. The 60% bar was set on dev's fraud rates. "
        f"The rule did what its costs told it to; the claim was too tight for a world with more fraud."
    ),
    "retrain_helps": lambda s: (
        "The held-out shocks apply to every month of a world, the history month included, so v1 was already "
        "trained on the new ghost-broking pattern and there was nothing new for v2 to learn. The study design "
        "did not test what the claim meant to test: a pattern that appears after the model is trained. "
        "The claim `ghost_broking` says the model 'never saw' the new signature; for the same reason that "
        "wording is wrong, though the number it predicted held."
    ),
}


def _findings(s: dict[str, Any], claims: list[dict[str, Any]], has_held: bool) -> str:
    if not has_held:
        return ""
    lines = ["### What the held-out run showed", ""]
    for c in claims:
        if not c["held"]:
            obs = "no value" if c["observed"] is None else _obs(c["observed"])
            note = NOTES.get(c["id"], lambda _: "")(s)
            lines.append(f"- **Missed: {c['text']}** (threshold {c['op']} {c['value']}, observed {obs}). {note}")
    v = s["validation"]
    lines.append(
        f"- **Hand-written rules and a single risk score fall apart when the fraud pattern moves.** They cost "
        f"{gbp(v['rules']['net_cost_per_1k'])} and {gbp(v['model_alone']['net_cost_per_1k'])} per 1,000 applications "
        f"here, more than asking everyone ({gbp(v['ask_everyone']['net_cost_per_1k'])}): their triggers are the old "
        f"pattern's. The Oracle, whose model learned from this world's own history month, cost "
        f"{gbp(v['oracle']['net_cost_per_1k'])}."
    )
    if len(lines) == 2:
        lines.append("- Every claim held.")
    return "\n".join(lines) + "\n"
