"""Command-line audit:  python scripts/audit_cli.py data/samples/fintech_privacy_policy.md --lang en"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nigran.documents import load_document  # noqa: E402
from nigran.graph import run_audit  # noqa: E402
from nigran.report import to_markdown  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("file")
ap.add_argument("--lang", default="en", choices=["en", "ur", "roman"])
ap.add_argument("--frameworks", nargs="*")
ap.add_argument("--out")
a = ap.parse_args()
p = Path(a.file)
state = run_audit(load_document(p.read_bytes(), p.name), p.name, frameworks=a.frameworks, language=a.lang,
                  on_event=lambda ag, m: print(f"[{ag}] {m}", flush=True))
md = to_markdown(state)
if a.out:
    Path(a.out).write_text(md, encoding="utf-8")
print(f"\nScore {state['scores']['overall']} | risk {state['scores']['risk']} | {state['elapsed']} s | timings {state['timings']}")
print(f"LLM {state['llm_stats']} | MCP calls {len(state['mcp_calls'])} via {state['mcp_transport']}")
