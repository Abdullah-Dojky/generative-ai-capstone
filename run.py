"""One-command launcher.

1. Starts a dedicated Ollama server on port 11435 with OLLAMA_NUM_PARALLEL=4 (about 2x faster audits on CPU,
   because the auditor agents run in parallel). Your normal Ollama on 11434 is left untouched.
2. Builds the regulatory knowledge base the first time, or when the stored law text has changed.
3. Launches the Streamlit app.

    python run.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = int(os.getenv("NIGRAN_OLLAMA_PORT", "11435"))


def up(url: str) -> bool:
    try:
        urllib.request.urlopen(url + "/api/tags", timeout=2)
        return True
    except Exception:
        return False


def main():
    fast = f"http://127.0.0.1:{PORT}"
    if not up(fast):
        exe = shutil.which("ollama")
        if exe:
            env = {**os.environ, "OLLAMA_HOST": f"127.0.0.1:{PORT}", "OLLAMA_NUM_PARALLEL": "4",
                   "OLLAMA_KEEP_ALIVE": "30m"}
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            log = open(ROOT / "data" / "ollama_fast.log", "a", encoding="utf-8")
            subprocess.Popen([exe, "serve"], env=env, stdout=log, stderr=log, creationflags=flags)
            for _ in range(30):
                if up(fast):
                    break
                time.sleep(0.5)
        print("Fast Ollama server:", "running on " + fast if up(fast) else "not available - using default Ollama")
    sys.path.insert(0, str(ROOT))
    from nigran.kb import get_kb
    # Builds the index on the first run, and again only for a law whose stored text has changed.
    print("Checking the regulatory knowledge base (the first build takes several minutes)...")
    get_kb().build()
    subprocess.call([sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"),
                     "--server.headless", "false", "--browser.gatherUsageStats", "false"], cwd=ROOT)


if __name__ == "__main__":
    main()
