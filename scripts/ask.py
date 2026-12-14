"""Ask Nigran from the command line:  python scripts/ask.py "kya data delete karwa sakte hain?" """
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nigran.agents.qa import answer  # noqa: E402
from nigran.mcp_client import connect  # noqa: E402

tools = connect()
res = answer(" ".join(sys.argv[1:]), tools=tools)
print(f"[{res.language}] route={res.route} en='{res.english_query}'")
for piece in res.stream:
    print(piece, end="", flush=True)
print("\n\nSources:")
for i, s in enumerate(res.sources, 1):
    print(f"[{i}] {s['label']}")
tools.close()
