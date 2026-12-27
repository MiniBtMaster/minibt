"""Capture screenshots of key minibt desk pages via headless + Edge CDP.

Local helper for README / release assets. Requires Pillow-less setup:
only ``websocket-client`` plus Microsoft Edge (or pass ``--edge``).

Usage (from the repository root)::

    python scripts/capture_desk_screens.py
    python scripts/capture_desk_screens.py --only desk-pi-assistant desk-strategy-lab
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

# (file stem, menu label in the "+" new-page menu, wait seconds after click)
PAGES = [
    ("desk-indicators-strategies", "指标和策略", 6.0),
    ("desk-pi-assistant", "PI 助手", 6.0),
    ("desk-strategy-lab", "策略实验室", 8.0),
    ("desk-quote-board", "行情报价", 6.0),
    ("desk-optimize", None, 26.0,
     "(function(){const b=[...document.querySelectorAll('button')].find("
     "e=>(e.title||'').includes('显示 / 隐藏下方'));if(!b) return false;b.click();"
     "setTimeout(function(){const tabs=[...document.querySelectorAll('button,div,span')]"
     ".filter(e=>e.children.length===0 && (e.textContent||'').trim()==='编辑器');"
     "if(tabs[0]) tabs[0].click();"
     "setTimeout(function(){const folder=[...document.querySelectorAll('.desk-editor-node')]"
     ".find(e=>(e.textContent||'').includes('strategies')); if(folder) folder.click();"
     "setTimeout(function(){const file=[...document.querySelectorAll('*')]"
     ".find(e=>e.children.length===0 && (e.textContent||'').trim()==='sample_ma.py');"
     "if(file) file.click();"
     "setTimeout(function(){const opt=[...document.querySelectorAll('button')]"
     ".find(e=>(e.textContent||'').trim()==='参数优化'); if(opt) opt.click();"
     "}, 900);}, 700);}, 500);}, 600); return true;})()"),
    ("desk-indicator-detail", "指标和策略", 14.0,
     "(function(){setTimeout(function(){const cards=[...document.querySelectorAll("
     "'[class*=card],[class*=tv-card],.desk-card,[data-key]')].filter(e=>{const r=e.getBoundingClientRect();"
     "return r.width>180 && r.height>140 && r.top>40;}); if(cards[0]) cards[0].click();}, 4000);"
     "return true;})()"),
    ("desk-code-panel", None, 10.0,
     "(function(){const b=[...document.querySelectorAll('button')].find("
     "e=>(e.title||'').includes('显示 / 隐藏下方'));if(!b) return false;"
     "b.click(); setTimeout(function(){const tabs=[...document.querySelectorAll("
     "'button,div,span')].filter(e=>e.children.length===0 && "
     "(e.textContent||'').trim()==='编辑器'); if(tabs[0]) tabs[0].click();"
     "setTimeout(function(){const folder=[...document.querySelectorAll('.desk-editor-node')]"
     ".find(e=>(e.textContent||'').includes('strategies')); if(folder) folder.click();"
     "setTimeout(function(){const file=[...document.querySelectorAll('*')]"
     ".find(e=>e.children.length===0 && (e.textContent||'').trim()==='sample_ma.py');"
     "if(file) file.click();}, 600);}, 700);}, 700); return true;})()"),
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
    parser.add_argument("--out-dir", default=os.path.join(PKG, "docs", "assets"))
    parser.add_argument("--only", nargs="*", default=None,
                        help="only capture these file stems")
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=1000)
    parser.add_argument("--edge", default=None)
    args = parser.parse_args()

    try:
        import websocket
    except Exception:  # noqa: BLE001
        raise SystemExit("websocket-client is required: pip install websocket-client")

    edge_exe = _find_edge(args.edge)
    port, cdp = _free_port(), _free_port()
    tmp = tempfile.mkdtemp(prefix="minibt-shots-")
    env = dict(os.environ)
    env["MINIBT_DESK_PREFS"] = os.path.join(tmp, "prefs.json")
    env["MINIBT_DESK_NO_INDEX"] = "1"
    env["MINIBT_DESK_NO_BRIDGE"] = "1"
    env["MINIBT_DESK_NO_PATROL"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    # isolate user profile so screenshots never show real personal paths/sessions
    fake_home = os.path.join(tmp, "home")
    os.makedirs(fake_home, exist_ok=True)
    env["HOME"] = fake_home
    env["USERPROFILE"] = fake_home
    # seed a demo strategy into the isolated personal dir so the editor has a file
    seed_dir = os.path.join(fake_home, ".minibt", "personal", "strategies")
    os.makedirs(seed_dir, exist_ok=True)
    with open(os.path.join(seed_dir, "sample_ma.py"), "w", encoding="utf-8") as _fh:
        _fh.write(
            "from minibt import *\n\n\n"
            "class SampleMA(Strategy):\n"
            "    params = dict(length1=10, length2=20)\n"
            "    op_config = OpConfig(\n"
            "        target=['profit'], weights=(1.,),\n"
            "        opconfig=OptunaConfig(n_trials=8), op_method='optuna',\n"
            "        params=dict(length1=(5, 15, 1), length2=(10, 30, 1)))\n\n"
            "    def __init__(self):\n"
            "        self.kline = self.get_kline(LocalDatas.sample_btc_daily)\n"
            "        self.ma1 = self.kline.close.sma(self.params.length1)\n"
            "        self.ma2 = self.kline.close.sma(self.params.length2)\n"
            "        self.long_signal = self.ma1.cross_up(self.ma2)\n"
            "        self.short_signal = self.ma1.cross_down(self.ma2)\n\n"
            "    def next(self):\n"
            "        if not self.kline.position and self.long_signal.new:\n"
            "            self.kline.buy()\n"
            "        elif self.kline.position > 0 and self.short_signal.new:\n"
            "            self.kline.sell()\n")

    server = subprocess.Popen(
        [sys.executable, "-u", "-m", "minibt.desk.headless", "--host", "127.0.0.1",
         "--port", str(port), "--offline", "--no-trading", "--json",
         "--token-name", "shots"],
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

        ws = websocket.create_connection(ws_url, timeout=10, suppress_origin=True)
        seq = [0]

        def call(method: str, params=None, timeout: float = 25):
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
        time.sleep(26)

        def js(expr: str):
            return call("Runtime.evaluate", {
                "expression": expr, "returnByValue": True}).get("result", {})

        os.makedirs(args.out_dir, exist_ok=True)
        wanted = set(args.only or [])
        captured = []
        for entry in PAGES:
            stem, label, wait = entry[0], entry[1], entry[2]
            extra_js = entry[3] if len(entry) > 3 else None
            if wanted and stem not in wanted:
                continue
            clicked = False
            if label is not None:
                js("document.querySelector('.desk-tab-new')?.click()")
                time.sleep(0.6)
                clicked = js(
                    "(function(){const items=[...document.querySelectorAll('button,a,div,li,span')];"
                    f"const el=items.find(e=>e.children.length===0 && (e.textContent||'').trim().startsWith('{label}'));"
                    "if(el){el.click();return true;}return false;})()")
            if extra_js:
                clicked = js(extra_js)
            time.sleep(wait)
            shot = call("Page.captureScreenshot", {"format": "png"})
            data = shot.get("data")
            if not data:
                print(f"[warn] no screenshot for {stem}")
                continue
            path = os.path.join(args.out_dir, f"{stem}.png")
            with open(path, "wb") as handle:
                handle.write(base64.b64decode(data))
            captured.append(path)
            print(f"wrote {path} ({os.path.getsize(path)} bytes, clicked={clicked})")
        if not captured:
            raise RuntimeError("no screenshots captured")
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
