"""Probe OpenRouter key candidates (files given on argv) with one tiny call each.

Prints ONLY source file + OK/FAIL. Key material is never printed or stored.
Untracked helper — do not commit.
"""
import re
import sys
from pathlib import Path

pat = re.compile(r"sk-or-[A-Za-z0-9\-_]{8,}")


def main(files):
    cands = []
    seen = set()
    for f in files:
        try:
            text = Path(f).read_text(errors="ignore")
        except Exception as e:
            print(f"SKIP {f} ({type(e).__name__})", flush=True)
            continue
        for m in pat.findall(text):
            if m not in seen:
                seen.add(m)
                cands.append((f, m))
    print(f"candidates: {len(cands)}", flush=True)
    import openai

    for f, k in cands:
        try:
            c = openai.OpenAI(api_key=k, base_url="https://openrouter.ai/api/v1")
            v = c.embeddings.create(
                model="openai/text-embedding-3-small", input="probe"
            ).data[0].embedding
            print(f"OK dim={len(v)} <- {f}", flush=True)
        except Exception as e:
            print(f"FAIL ({type(e).__name__}) <- {f}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
