"""Load the LARGE demo dataset into the real DB (uses embedding API key).

Run: .venv/Scripts/python.exe scripts/load_large.py
"""
import os
import subprocess
import sys
import time
import urllib.request
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
PORT = "4789"
BASE = f"http://127.0.0.1:{PORT}"


def post(path, payload):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, json.loads(r.read())


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=60) as r:
        return json.loads(r.read())


def main():
    env = dict(os.environ, PORT=PORT)
    log = open(ROOT / "server-load.log", "w")
    server = subprocess.Popen(
        [sys.executable, "web_app.py"], cwd=ROOT, env=env,
        stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(60):
            try:
                get("/items")
                break
            except Exception:
                time.sleep(3)
        else:
            print("SERVER DID NOT COME UP")
            return 1
        print("seeding large (confirm=true), embeddings via configured API...", flush=True)
        print(post("/dev/load-demo", {"dataset": "large", "confirm": True})[0], flush=True)
        while True:
            st = get("/dev/load-demo-status")
            print("progress:", st, flush=True)
            if st["stage"] == "idle" and st["done"] >= st["total"] > 0:
                break
            if st["stage"] == "idle" and st["total"] == 0:
                break
            time.sleep(10)
        print("counts:", get("/items")["items"][:0], flush=True)
        items = get("/items")
        print("ITEMS:", len(items["items"]), "BOXES:", len(items["boxes"]), flush=True)
    finally:
        server.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
