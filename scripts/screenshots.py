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
            with urllib.request.urlopen(BASE + "/items", timeout=120) as r:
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
            # Rotation GIF: drag the orbit camera a little between frames so the
            # 3D actually moves. 8 frames @ 500ms = slow and choppy on purpose.
            box = page.locator("canvas").bounding_box()
            cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            frames = []
            page.mouse.move(cx, cy)
            page.mouse.down()
            for i in range(8):
                page.mouse.move(cx + (i + 1) * 90, cy - (i + 1) * 12, steps=6)
                page.wait_for_timeout(400)
                frames.append(page.screenshot())
            page.mouse.up()
            print("sim frames OK", flush=True)

            page.goto(BASE + "/?upload=1", wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(2000)
            page.screenshot(path=str(DOCS / "demo-upload.png"))
            print("upload OK", flush=True)
            browser.close()

        # Assemble GIF from rotation frames (slow + choppy on purpose:
        # 8 frames x 500ms = 4s loop), 720px wide to bound size.
        from PIL import Image
        import io

        imgs = []
        for raw in frames:
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            img = img.resize((720, 450))
            imgs.append(img)
        imgs[0].save(
            DOCS / "demo-sim.gif",
            save_all=True,
            append_images=imgs[1:],
            duration=500,
            loop=0,
            optimize=True,
        )
        print("gif OK", flush=True)
    finally:
        server.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
