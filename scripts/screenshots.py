"""Capture Stash proof shots + GIFs (headless Chromium, local server).

Run: .venv/Scripts/python.exe scripts/screenshots.py  (forward slashes)
Writes: docs/demo-map-light.png, docs/demo-map-dark.png,
        docs/demo-upload.png, docs/demo-sim.gif
"""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"
PORT = "4789"
BASE = f"http://127.0.0.1:{PORT}"


def wait_for_server(timeout_s=240):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            with urllib.request.urlopen(BASE + "/items", timeout=5) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(3)
    return False


def main():
    DOCS.mkdir(exist_ok=True)
    env = dict(os.environ, PORT=PORT, DEMO_MODE="true")
    server = subprocess.Popen(
        [sys.executable, "web_app.py"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        print("waiting for server (cold UMAP start can take a minute)...", flush=True)
        if not wait_for_server():
            print("SERVER DID NOT COME UP")
            return 1

        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=[
                "--use-gl=angle", "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
            ])
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(BASE + "/", wait_until="networkidle", timeout=120000)
            page.wait_for_selector(".theme-segmented", timeout=60000)
            page.wait_for_timeout(4000)  # let the 3D settle

            page.screenshot(path=str(DOCS / "demo-map-light.png"))
            print("light OK", flush=True)

            page.click('[title="Dark theme"]')
            page.wait_for_timeout(2500)
            page.screenshot(path=str(DOCS / "demo-map-dark.png"))
            print("dark OK", flush=True)

            page.click('[title="Simulation theme"]')
            page.wait_for_timeout(2500)
            frames = []
            for _ in range(16):
                frames.append(page.screenshot())
                page.wait_for_timeout(200)
            print("sim frames OK", flush=True)

            page.goto(BASE + "/?upload=1", wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(2000)
            page.screenshot(path=str(DOCS / "demo-upload.png"))
            print("upload OK", flush=True)
            browser.close()

        # Assemble GIF from sim frames
        from PIL import Image
        import io

        imgs = []
        for raw in frames:
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            img = img.resize((720, 450))
            imgs.append(img)
        # keep every 2nd frame to bound size
        gif_frames = imgs[::2]
        gif_frames[0].save(
            DOCS / "demo-sim.gif",
            save_all=True,
            append_images=gif_frames[1:],
            duration=250,
            loop=0,
            optimize=True,
        )
        print("gif OK", flush=True)
    finally:
        server.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
