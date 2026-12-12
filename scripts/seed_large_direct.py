"""One-off: seed a demo dataset directly (no HTTP timeouts).

Usage: .venv/Scripts/python.exe scripts/seed_large_direct.py <key-source-file> [small|large|mega]
Reads the OpenRouter key from the given file IN MEMORY ONLY.
Untracked helper — do not commit.
"""
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

m = re.search(r"sk-or-[A-Za-z0-9\-_]{8,}", Path(sys.argv[1]).read_text(errors="ignore"))
if not m:
    raise SystemExit("no OpenRouter key found")
os.environ["EMBEDDING_BASE_URL"] = "https://openrouter.ai/api/v1"
os.environ["EMBEDDING_API_KEY"] = m.group(0)
os.environ["EMBEDDING_MODEL"] = "openai/text-embedding-3-small"

dataset = sys.argv[2] if len(sys.argv) > 2 else "large"
if dataset == "mega":
    import demo.demo_seed_mega as data
elif dataset == "small":
    import demo.demo_seed as data
else:
    import demo.demo_seed_large as data
import stash.db as db

print(f"clearing + seeding {dataset}...", flush=True)
db.clear_all()
t0 = time.time()


def prog(done, total):
    print(f"  {done}/{total} ({time.time()-t0:.0f}s)", flush=True)


print(db.seed_boxes_batched(data.BOXES, on_progress=prog), flush=True)
print(db.counts(), flush=True)
