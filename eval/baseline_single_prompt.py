"""Baseline: what a plain chatbot does with the same job.

The whole document and the whole checklist (with the same rubric the Auditor uses) go to one model in
ONE prompt. No retrieval, no agents, no Critic. Scored on the same gold labels as eval/run_eval.py and
written in the same format, so the runs can be compared side by side.

    python eval/baseline_single_prompt.py --model qwen3:1.7b --tag baseline-qwen1.7b
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nigran import config, llm  # noqa: E402
from nigran.agents.critic import verify_quote  # noqa: E402
from nigran.documents import load_document  # noqa: E402
from nigran.evaluation import counts_as_false_compliance  # noqa: E402
from nigran.regulations.checklists import BY_ID  # noqa: E402

SYSTEM = (
    "You are a strict regulatory compliance auditor. Judge the DOCUMENT against every REQUIREMENT. "
    "met = explicitly and fully stated; partial = addressed but vague or incomplete; missing = not addressed. "
    "For each requirement id return the status and a quote of up to 20 words copied exactly from the document "
    "(empty if missing). Return one entry for every requirement id."
)


def schema(ids: list[str]) -> dict:
    item = {"type": "object", "required": ["quote", "status"], "properties": {
        "quote": {"type": "string"}, "status": {"type": "string", "enum": ["met", "partial", "missing"]}}}
    return {"type": "object", "required": ids, "properties": {i: item for i in ids}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=config.LLM_MODEL)
    ap.add_argument("--tag", default="baseline")
    ap.add_argument("--heldout", action="store_true", help="use the held-out document in eval/heldout")
    a = ap.parse_args()
    gold_path = ROOT / "eval" / ("heldout/gold.json" if a.heldout else "gold.json")
    doc_dir = gold_path.parent if a.heldout else ROOT / "data" / "samples"
    gold = json.loads(gold_path.read_text(encoding="utf-8"))["documents"]
    rows, docs = [], []
    for g in gold:
        path = doc_dir / g["file"]
        text = load_document(path.read_bytes(), path.name)
        ids = list(g["labels"])
        reqs = "\n".join(f"{i}: {BY_ID[i]['must']} | met if {BY_ID[i]['met_if']} | partial if {BY_ID[i]['partial_if']}"
                         for i in ids)
        t0 = time.perf_counter()
        out = llm.chat_json(f"DOCUMENT:\n{text}\n\nREQUIREMENTS:\n{reqs}", schema(ids), system=SYSTEM,
                            model=a.model, max_tokens=4000, num_ctx=16384)
        secs = time.perf_counter() - t0
        here = []
        for i, ok in g["labels"].items():
            v = out.get(i) or {}
            pred = v.get("status", "not_evaluated")
            here.append({"doc": g["file"], "req": i, "gold": ok[0], "acceptable": ok, "pred": pred,
                         "correct": pred in ok, "strict": pred == ok[0], "quote": v.get("quote", ""),
                         "verified": verify_quote(v.get("quote", ""), [{"id": "doc", "text": text}])[0]})
        rows += here
        docs.append({"doc": g["file"], "seconds": round(secs, 1), "n": len(here),
                     "accuracy": round(sum(r["correct"] for r in here) / len(here), 3)})
        print(docs[-1], flush=True)
    n, claims = len(rows), [r for r in rows if r["pred"] in ("met", "partial")]
    summary = {
        "model": a.model, "embed": "none (single prompt)", "requirements": n, "coordinator_mode": "gold_overrides",
        "accuracy": round(sum(r["correct"] for r in rows) / n, 3),
        "strict_accuracy": round(sum(r["strict"] for r in rows) / n, 3),
        "false_compliance": sum(counts_as_false_compliance(r) for r in rows),
        "false_alarm": sum(r["pred"] == "missing" and r["gold"] == "met" for r in rows),
        "not_evaluated": sum(r["pred"] == "not_evaluated" for r in rows),
        "grounded": round(sum(r["verified"] for r in claims) / max(1, len(claims)), 3),
        "unverifiable_quotes": sum(not r["verified"] for r in claims),
        "seconds_total": round(sum(d["seconds"] for d in docs), 1),
        "seconds_per_requirement": round(sum(d["seconds"] for d in docs) / n, 2),
    }
    out_dir = ROOT / "eval" / "results"
    (out_dir / f"{a.tag}.json").write_text(
        json.dumps({"summary": summary, "documents": docs, "rows": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
