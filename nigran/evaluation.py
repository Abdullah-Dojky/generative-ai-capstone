"""Metrics shared by the evaluation runner and the saved-runs dashboard."""
from __future__ import annotations


def counts_as_false_compliance(row: dict) -> bool:
    """Count every unsupported met verdict, including on partial requirements."""
    return row["pred"] == "met" and "met" not in row["acceptable"]


def dashboard_row(run_name: str, run: dict) -> dict:
    """Read saved runs using the same false-compliance definition across versions."""
    summary = run["summary"]
    rows = run["rows"]
    return {
        "run": run_name,
        "model": summary["model"],
        "embedding": summary["embed"],
        "requirements": summary["requirements"],
        "coordinator_mode": summary.get("coordinator_mode"),
        "accuracy": summary["accuracy"],
        "strict_accuracy": summary["strict_accuracy"],
        "false_compliance": sum(counts_as_false_compliance(row) for row in rows),
        "false_alarm": summary["false_alarm"],
        "not_evaluated": summary.get("not_evaluated"),
        "grounded": summary["grounded"],
        "seconds_total": summary["seconds_total"],
        "seconds_per_requirement": summary["seconds_per_requirement"],
    }
