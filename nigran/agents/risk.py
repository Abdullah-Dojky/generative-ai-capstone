"""Agent 6 - Risk Analyst.

Turns verdicts into a severity-weighted compliance score per framework and overall,
assigns a risk level, and ranks the remediation priorities. Deterministic on purpose:
the score must be reproducible and explainable.
"""
from __future__ import annotations

from ..regulations.checklists import SEVERITY_WEIGHT
from .base import AuditState, ctx_of, timed, trace

STATUS_VALUE = {"met": 1.0, "partial": 0.5, "missing": 0.0}
SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def risk_level(score: float, critical_missing: int) -> str:
    if critical_missing >= 2 or score < 40:
        return "critical"
    if critical_missing == 1 or score < 65:
        return "high"
    if score < 85:
        return "moderate"
    return "low"


def risk_analyst(state: AuditState, config) -> dict:
    ctx = ctx_of(config)
    out: dict = {}
    with timed(out, "risk_analyst"):
        reqs = state["requirements"]
        f = state["findings"]

        def score(items):
            w = sum(SEVERITY_WEIGHT[r["severity"]] for r in items)
            got = sum(SEVERITY_WEIGHT[r["severity"]] * STATUS_VALUE[f[r["id"]]["status"]] for r in items)
            return round(100 * got / w, 1) if w else 100.0

        per_fw = {}
        for fw in state["frameworks"]:
            items = [r for r in reqs if r["framework"] == fw]
            crit_miss = sum(1 for r in items if r["severity"] == "critical" and f[r["id"]]["status"] == "missing")
            s = score(items)
            per_fw[fw] = {"score": s, "risk": risk_level(s, crit_miss), "total": len(items),
                          **{st: sum(1 for r in items if f[r["id"]]["status"] == st) for st in STATUS_VALUE}}
        overall = score(reqs)
        crit_total = sum(1 for r in reqs if r["severity"] == "critical" and f[r["id"]]["status"] == "missing")
        gaps = [r for r in reqs if f[r["id"]]["status"] != "met"]
        gaps.sort(key=lambda r: (SEV_ORDER[r["severity"]], f[r["id"]]["status"] != "missing"))
        scores = {"overall": overall, "risk": risk_level(overall, crit_total), "frameworks": per_fw,
                  "counts": {st: sum(1 for r in reqs if f[r["id"]]["status"] == st) for st in STATUS_VALUE},
                  "critical_missing": crit_total}
        ctx.emit("Risk Analyst", f"Overall score {overall}/100 - {scores['risk']} risk "
                 f"({scores['counts']['missing']} missing, {scores['counts']['partial']} partial)")
        out.update({"scores": scores, "priorities": [r["id"] for r in gaps],
                    "trace": [trace("Risk Analyst", f"Score {overall}, risk {scores['risk']}", scores=scores)]})
    return out
