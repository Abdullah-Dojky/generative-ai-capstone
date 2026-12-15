"""Download the regulations (or reuse the cache) and build the ChromaDB knowledge base.

    python scripts/build_kb.py            # use bundled processed law snapshots
    python scripts/build_kb.py --refresh  # re-download everything from the live sources
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nigran.kb import get_kb  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--refresh", action="store_true")
ap.add_argument("--frameworks", nargs="*")
a = ap.parse_args()
print(get_kb().build(frameworks=a.frameworks, refresh=a.refresh))
