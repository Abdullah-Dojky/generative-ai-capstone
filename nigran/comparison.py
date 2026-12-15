"""Compare existing compliance reports without running another audit."""
from __future__ import annotations

STATUS_ORDER = {"missing": 0, "partial": 1, "met": 2}
VERDICT_CHANGES = {-2: "Regressed", -1: "Regressed", 0: "Unchanged", 1: "Improved", 2: "Improved"}


def _index(report: dict) -> dict:
    if not isinstance(report, dict) or not isinstance(report.get("findings"), list):
        raise ValueError("Select a JSON report exported by Nigran.")
    findings = {}
    for finding in report["findings"]:
        if (not isinstance(finding, dict) or not isinstance(finding.get("id"), str) or
                finding.get("status") not in ("missing", "partial", "met")):
            raise ValueError("The JSON report contains a malformed finding.")
        if any(not isinstance(finding.get(key, ""), str) for key in ("law_text", "framework", "ref", "title", "quote")):
            raise ValueError("The JSON report contains a malformed citation or evidence field.")
        if finding["id"] in findings:
            raise ValueError("The JSON report contains duplicate requirement IDs.")
        findings[finding["id"]] = finding
    if not findings:
        raise ValueError("The JSON report has no evaluated requirements.")
    return findings


def compare_reports(before: dict, after: dict) -> list[dict]:
    """Compare verdicts only where both reports contain the same provision text."""
    previous = _index(before)
    current = _index(after)
    rows = []
    for rid in sorted(previous.keys() | current.keys()):
        old = previous.get(rid)
        new = current.get(rid)
        if old is None:
            change = "Added to audit scope"
        elif new is None:
            change = "Removed from audit scope"
        elif any(old.get(key) != new.get(key) for key in ("framework", "ref", "law_text")):
            change = "Regulatory evidence changed"
        elif not old.get("law_text", "").strip():
            change = "Regulatory evidence unavailable"
        else:
            delta = STATUS_ORDER[new["status"]] - STATUS_ORDER[old["status"]]
            change = VERDICT_CHANGES[delta]
        source = new or old
        rows.append({
            "requirement": rid,
            "reference": f"{source.get('framework', '')} {source.get('ref', '')}".strip(),
            "title": source.get("title", ""),
            "change": change,
            "previous": old["status"] if old else "",
            "current": new["status"] if new else "",
            "previous_evidence": old.get("quote", "") if old else "",
            "current_evidence": new.get("quote", "") if new else "",
        })
    return rows
