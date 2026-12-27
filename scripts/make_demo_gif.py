"""Record a short demo GIF of minibt desk (offline) via headless + Edge CDP.

Requirements: Pillow (``pip install pillow``), Microsoft Edge installed on
Windows (or set ``EDGE`` / ``--edge`` to a Chromium-based browser path).

Usage (from the repository root)::

    python scripts/make_demo_gif.py
    python scripts/make_demo_gif.py --out docs/assets/desk-demo.gif --frames 16
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
ROOT = os.path.dirname(PKG)

DEFAULT_EDGE = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _find_edge(explicit: str | None) -> str:
    candidates = [explicit] if explicit else []
    candidates += [os.environ.get("EDGE"), os.environ.get("CHROME")]
    candidates += DEFAULT_EDGE
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    raise SystemExit("No Edge/Chrome binary found; pass --edge <path>.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=os.path.join(
        PKG, "docs", "assets", "desk-demo.gif"))
    parser.add_argument("--frames", type=int, default=14)
    parser.add_argument("--interval", type=float, default=0.8,
                        help="seconds between frames")
    parser.add_argument("--width", type=int, default=1000)
    parser.add_argument("--height", type=int, default=625)
    parser.add_argument("--edge", default=None)
    parser.add_argument("--keep-frames", default=None,
                        help="optional folder to save frames as PNG")
    args = parser.parse_args()

    try:
        from PIL import Image
    except Exception:  # noqa: BLE001
        raise SystemExit("Pillow is required: pip install pillow")
    try:
        import websocket
    except Exception:  # noqa: BLE001
        raise SystemExit("websocket-client is required: pip install websocket-client")

    edge_exe = _find_edge(args.edge)
    port, cdp = _free_port(), _free_port()
    tmp = tempfile.mkdtemp(prefix="minibt-demo-")
    env = dict(os.environ)
    env["MINIBT_DESK_PREFS"] = os.path.join(tmp, "prefs.json")
    env["MINIBT_DESK_NO_INDEX"] = "1"
    env["MINIBT_DESK_NO_BRIDGE"] = "1"
    env["MINIBT_DESK_NO_PATROL"] = "1"
    env["PYTHONUNBUFFERED"] = "1"

    server = subprocess.Popen(
        [sys.executable, "-u", "-m", "minibt.desk.headless", "--host", "127.0.0.1",
         "--port", str(port), "--offline", "--no-trading", "--json",
         "--token-name", "demo"],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace")
    edge = None
    frames = []
    try:
        info = None
        deadline = time.time() + 45
        while time.time() < deadline:
            line = server.stdout.readline()
            if not line:
                if server.poll() is not None:
                    break
                time.sleep(0.05)
                continue
            if line.strip().startswith("{"):
                try:
                    info = json.loads(line)
                    break
                except Exception:  # noqa: BLE001
                    pass
        if not info:
            raise RuntimeError("headless desk did not become ready")
        url = info["url"]
        edge = subprocess.Popen(
            [edge_exe, "--headless=new", "--disable-gpu", "--no-sandbox",
             "--hide-scrollbars", f"--remote-debugging-port={cdp}",
             "--remote-allow-origins=*",
             f"--user-data-dir={os.path.join(tmp, 'edge')}",
             f"--window-size={args.width},{args.height}", url],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        ws_url = ""
        deadline = time.time() + 25
        while time.time() < deadline and not ws_url:
            try:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{cdp}/json/list", timeout=2) as resp:
                    tabs = json.loads(resp.read().decode("utf-8"))
                for tab in tabs:
                    if tab.get("type") == "page" and "http://127.0.0.1" in str(
                            tab.get("url", "")):
                        ws_url = tab.get("webSocketDebuggerUrl") or ""
                        break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        if not ws_url:
            raise RuntimeError("CDP endpoint not ready")

        ws = websocket.create_connection(ws_url, timeout=10, suppress_origin=True)
        seq = [0]

        def call(method: str, params=None, timeout: float = 20):
            seq[0] += 1
            target = seq[0]
            ws.send(json.dumps({"id": target, "method": method,
                                "params": params or {}}))
            end = time.time() + timeout
            while time.time() < end:
                ws.settimeout(0.5)
                try:
                    raw = ws.recv()
                except Exception:  # noqa: BLE001
                    continue
                data = json.loads(raw)
                if data.get("id") == target:
                    return data.get("result", {})
            return {}

        call("Page.enable")
        call("Runtime.enable")
        # wait for first render (contracts / local chart loading)
        time.sleep(26)

        def click_timeframe(label: str) -> None:
            call("Runtime.evaluate", {
                "expression": (
                    "(function(){const b=[...document.querySelectorAll('button')]"
                    f".find(e=>(e.textContent||'').trim()==='{label}');"
                    "if(b){b.click();return true;}return false;})()"),
                "returnByValue": True})

        # sequence of timeframe switches to make the chart visibly update
        sequence = ["5m", "15m", "1h", "1m"]
        if args.keep_frames:
            os.makedirs(args.keep_frames, exist_ok=True)
        for index in range(args.frames):
            if index and index % 3 == 0:
                click_timeframe(sequence[min(len(sequence) - 1, index // 3 - 1)])
            time.sleep(args.interval)
            shot = call("Page.captureScreenshot", {"format": "png"})
            data = shot.get("data")
            if not data:
                continue
            png = base64.b64decode(data)
            img = Image.open(io.BytesIO(png)).convert("RGB")
            target_h = int(round(args.width * img.height / img.width))
            img = img.resize((args.width, target_h), Image.LANCZOS)
            frames.append(img)
            if args.keep_frames:
                img.save(os.path.join(args.keep_frames, f"frame_{index:02d}.png"))
        if not frames:
            raise RuntimeError("no frames captured")

        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        # adaptive 256-color palette per frame for readable UI text
        gif_frames = [frame.convert("P", palette=Image.ADAPTIVE, colors=128)
                      for frame in frames]
        gif_frames[0].save(
            args.out, save_all=True, append_images=gif_frames[1:],
            duration=int(args.interval * 1000), loop=0, optimize=True)
        print(f"wrote {args.out} ({os.path.getsize(args.out)} bytes, "
              f"{len(frames)} frames)")
    finally:
        for proc in (edge, server):
            try:
                if proc is not None:
                    proc.terminate()
            except Exception:  # noqa: BLE001
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
