"""Evaluate Nigran against the hand-labelled gold set.

Measures
* Coordinator: document-type accuracy and framework recall.
* Auditor (+Critic): verdict accuracy (status within the acceptable labels), strict accuracy
  (equals the primary label), and the error types that matter for compliance:
  - false compliance: the system says "met" when "met" is outside the acceptable labels;
  - false compliance (missing primary): the historical count for comparison;
  - false alarm: the system says "missing" when the gold label is "met".
* Grounding: share of non-missing verdicts whose quote was verified in the document.
* Speed: seconds per document and per requirement.

    python eval/run_eval.py                 # all documents, default models
    python eval/run_eval.py --model gemma3:4b --tag gemma4b
Results are written to eval/results/<tag>.json and a Markdown table to eval/results/<tag>.md
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nigran.evaluation import counts_as_false_compliance  # noqa: E402


def main():
    from nigran import config, llm

    ap = argparse.ArgumentParser()
    ap.add_argument("--model", help="override the auditor/coordinator LLM")
    ap.add_argument("--tag", default="default")
    ap.add_argument("--docs", nargs="*", help="subset of file names")
    ap.add_argument("--coordinator", action="store_true", help="let the coordinator choose type/frameworks")
    ap.add_argument("--heldout", action="store_true", help="use the held-out document in eval/heldout")
    a = ap.parse_args()
    gold_path = ROOT / "eval" / ("heldout/gold.json" if a.heldout else "gold.json")
    doc_dir = gold_path.parent if a.heldout else ROOT / "data" / "samples"
    if a.model:
        config.LLM_MODEL = a.model
        config.WRITER_MODELS["en"] = a.model

    from nigran.documents import load_document
    from nigran.graph import run_audit
    from nigran.mcp_client import connect

    gold = json.loads(gold_path.read_text(encoding="utf-8"))["documents"]
    if a.docs:
        gold = [g for g in gold if g["file"] in a.docs]
    if not gold:
        ap.error("no evaluation documents matched --docs")
    tools = connect()
    llm.chat("hi", max_tokens=1)
    rows, per_doc = [], []
    for g in gold:
        path = doc_dir / g["file"]
        text = load_document(path.read_bytes(), path.name)
        t0 = time.perf_counter()
        st = run_audit(text, path.name, tools=tools, language="en",
                       frameworks=None if a.coordinator else g["frameworks"],
                       doc_type=None if a.coordinator else g["doc_type"])
        secs = time.perf_counter() - t0
        f = st["findings"]
        doc_rows = []
        for rid, ok in g["labels"].items():
            finding = f.get(rid, {})
            pred = finding.get("status", "not_evaluated")
            ev = st["evidence"].get(rid, {}).get("signals", {})
            doc_rows.append({"doc": g["file"], "req": rid, "gold": ok[0], "acceptable": ok, "pred": pred,
                             "correct": pred in ok, "strict": pred == ok[0],
                             "verified": bool(finding.get("quote_verified")), "rounds": finding.get("round", 0),
                             "kw": len(ev.get("keyword_hits", [])), "sim": ev.get("max_similarity")})
        rows += doc_rows
        per_doc.append({
            "doc": g["file"], "seconds": round(secs, 1), "n": len(doc_rows),
            "accuracy": round(sum(r["correct"] for r in doc_rows) / max(1, len(doc_rows)), 3),
            "doc_type_ok": st["doc_type"] == g["doc_type"],
            "framework_recall": round(len(set(g["coordinator_must_include"]) & set(st["frameworks"]))
                                      / len(g["coordinator_must_include"]), 2),
            "frameworks": st["frameworks"], "doc_type": st["doc_type"], "score": st["scores"]["overall"],
            "timings": st.get("timings", {}),
        })
        print(f"{g['file']}: acc {per_doc[-1]['accuracy']} in {secs:.0f}s "
              f"(type {st['doc_type']}, fws {st['frameworks']})", flush=True)
    n = len(rows)
    summary = {
        "model": config.LLM_MODEL, "embed": config.EMBED_MODEL, "requirements": n,
        "coordinator_mode": "automatic" if a.coordinator else "gold_overrides",
        "accuracy": round(sum(r["correct"] for r in rows) / n, 3),
        "strict_accuracy": round(sum(r["strict"] for r in rows) / n, 3),
        "false_compliance": sum(counts_as_false_compliance(r) for r in rows),
        "false_compliance_missing_primary": sum(
            r["pred"] == "met" and r["gold"] == "missing"
            for r in rows
        ),
        "not_evaluated": sum(r["pred"] == "not_evaluated" for r in rows),
        "false_alarm": sum(r["pred"] == "missing" and r["gold"] == "met" for r in rows),
        "grounded": round(sum(r["verified"] for r in rows if r["pred"] in {"met", "partial"})
                          / max(1, sum(r["pred"] in {"met", "partial"} for r in rows)), 3),
        "rechecked": sum(r["rounds"] > 1 for r in rows),
        "seconds_total": round(sum(d["seconds"] for d in per_doc), 1),
        "seconds_per_requirement": round(sum(d["seconds"] for d in per_doc) / n, 2),
        "doc_type_accuracy": round(sum(d["doc_type_ok"] for d in per_doc) / len(per_doc), 2)
        if a.coordinator else None,
        "framework_recall": round(sum(d["framework_recall"] for d in per_doc) / len(per_doc), 2)
        if a.coordinator else None,
    }
    out_dir = ROOT / "eval" / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / f"{a.tag}.json").write_text(json.dumps({"summary": summary, "documents": per_doc, "rows": rows},
                                                      indent=1), encoding="utf-8")
    md = [f"# Evaluation: {a.tag}", "", "| Metric | Value |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in summary.items()]
    md += ["", "| Document | Accuracy | Seconds | Doc type | Frameworks |", "|---|---|---|---|---|"]
    md += [f"| {d['doc']} | {d['accuracy']} | {d['seconds']} | {d['doc_type']} | {', '.join(d['frameworks'])} |"
           for d in per_doc]
    md += ["", "| Doc | Req | Gold | Predicted | OK | kw | sim |", "|---|---|---|---|---|---|---|"]
    md += [f"| {r['doc'][:18]} | {r['req']} | {'/'.join(r['acceptable'])} | {r['pred']} | "
           f"{'✅' if r['correct'] else '❌'} | {r['kw']} | {r['sim']} |" for r in rows]
    (out_dir / f"{a.tag}.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    tools.close()


if __name__ == "__main__":
    main()
