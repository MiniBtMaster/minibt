"""Record a short MP4 demo of minibt desk (offline) via headless + Edge CDP.

Uses CDP ``Page.startScreencast`` and encodes frames with ``imageio-ffmpeg``
(no system ffmpeg required).

Requirements: Pillow (for frame validation / optional resizing),
``websocket-client``, ``imageio-ffmpeg``, and Microsoft Edge/Chrome.

Usage (from the repository root)::

    python scripts/make_demo_video.py
    python scripts/make_demo_video.py --duration 30 --out docs/assets/desk-demo.mp4
"""
from __future__ import annotations

import argparse
import base64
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
        PKG, "docs", "assets", "desk-demo.mp4"))
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--duration", type=float, default=12.0)
    parser.add_argument("--fps", type=int, default=5,
                        help="target output fps when encoding")
    parser.add_argument("--edge", default=None)
    args = parser.parse_args()

    try:
        import websocket
    except Exception:  # noqa: BLE001
        raise SystemExit("websocket-client is required: pip install websocket-client")
    try:
        import imageio_ffmpeg
    except Exception:  # noqa: BLE001
        raise SystemExit("imageio-ffmpeg is required: pip install imageio-ffmpeg")

    edge_exe = _find_edge(args.edge)
    port, cdp = _free_port(), _free_port()
    tmp = tempfile.mkdtemp(prefix="minibt-video-")
    env = dict(os.environ)
    env["MINIBT_DESK_PREFS"] = os.path.join(tmp, "prefs.json")
    env["MINIBT_DESK_NO_INDEX"] = "1"
    env["MINIBT_DESK_NO_BRIDGE"] = "1"
    env["MINIBT_DESK_NO_PATROL"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    fake_home = os.path.join(tmp, "home")
    os.makedirs(fake_home, exist_ok=True)
    env["HOME"] = fake_home
    env["USERPROFILE"] = fake_home

    server = subprocess.Popen(
        [sys.executable, "-u", "-m", "minibt.desk.headless", "--host", "127.0.0.1",
         "--port", str(port), "--offline", "--no-trading", "--json",
         "--token-name", "demo"],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace")
    edge = None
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

        ws = websocket.create_connection(ws_url, timeout=5, suppress_origin=True)
        seq = [0]
        frames: list[bytes] = []
        frame_dir = os.path.join(tmp, "frames")
        os.makedirs(frame_dir, exist_ok=True)
        frame_count = 0

        def send(method: str, params=None) -> None:
            seq[0] += 1
            ws.send(json.dumps({"id": seq[0], "method": method,
                                "params": params or {}}))

        def click_timeframe(label: str) -> None:
            send("Runtime.evaluate", {"expression": (
                "(function(){const b=[...document.querySelectorAll('button')]"
                f".find(e=>(e.textContent||'').trim()==='{label}');"
                "if(b) b.click();})()")})

        def open_page(label: str) -> None:
            send("Runtime.evaluate", {"expression":
                 "document.querySelector('.desk-tab-new')?.click()"})
            time.sleep(0.55)
            send("Runtime.evaluate", {"expression": (
                "(function(){const items=[...document.querySelectorAll('button,a,div,li,span')];"
                f"const el=items.find(e=>e.children.length===0 && (e.textContent||'').trim().startsWith('{label}'));"
                "if(el) el.click();})()")})

        send("Page.enable")
        send("Runtime.enable")
        print("waiting for desk UI to settle...")
        time.sleep(25)

        actions = [
            (0.0, lambda: click_timeframe("5m")),
            (3.0, lambda: click_timeframe("15m")),
            (6.0, lambda: click_timeframe("1h")),
            (9.0, lambda: click_timeframe("1m")),
        ]
        done_actions: set[int] = set()
        start = time.time()
        seq_id = seq[0]
        while True:
            elapsed = time.time() - start
            if elapsed >= args.duration:
                break
            for index, (at, action) in enumerate(actions):
                if index not in done_actions and elapsed >= at:
                    done_actions.add(index)
                    print(f"[action {index}] at {elapsed:.1f}s")
                    action()
            # synchronous screenshot at fixed wall-clock cadence
            seq_id += 1
            ws.send(json.dumps({"id": seq_id, "method": "Page.captureScreenshot",
                                "params": {"format": "png"}}))
            shot = None
            deadline = time.time() + 5
            while time.time() < deadline:
                try:
                    ws.settimeout(0.5)
                    raw = ws.recv()
                except Exception:  # noqa: BLE001
                    continue
                if not raw:
                    continue
                try:
                    data = json.loads(raw)
                except Exception:  # noqa: BLE001
                    continue
                if data.get("id") == seq_id:
                    shot = data.get("result", {})
                    break
            if shot and shot.get("data"):
                frame_count += 1
                path = os.path.join(frame_dir, f"f_{frame_count:05d}.png")
                with open(path, "wb") as handle:
                    handle.write(base64.b64decode(shot["data"]))
                frames.append(path.encode())
            target_next = start + elapsed + 1.0 / max(1, args.fps)
            pause = target_next - time.time()
            if pause > 0:
                time.sleep(min(0.5, pause))
        print(f"captured {len(frames)} frames over {args.duration:.1f}s")
        if len(frames) < 5:
            raise RuntimeError("too few frames captured")
        frame_files = [p.decode() for p in frames]
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        writer = imageio_ffmpeg.write_frames(
            args.out, (args.width, args.height), fps=args.fps,
            codec="libx264", pix_fmt_in="rgb24", pix_fmt_out="yuv420p",
            quality=6, output_params=["-movflags", "+faststart"])
        writer.send(None)
        from PIL import Image
        for path in frame_files:
            img = Image.open(path).convert("RGB")
            if img.size != (args.width, args.height):
                img = img.resize((args.width, args.height), Image.LANCZOS)
            writer.send(img.tobytes())
        writer.close()
        print(f"wrote {args.out} ({os.path.getsize(args.out)} bytes)")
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
