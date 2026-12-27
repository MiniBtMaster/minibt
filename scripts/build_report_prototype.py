"""Build a static, shareable backtest report prototype (G8) from sample data.

Runs a long-only MA-cross illustration on the synthetic sample_btc_daily data
and writes a self-contained HTML report:

    docs/en/report-example.html

Includes: strategy summary, key metrics, inline SVG equity/drawdown charts,
trade list, data range, reproducibility snippet, and the
"Reproduce with minibt desk" context. No network / no external assets.

Usage (from the repository root)::

    python scripts/build_report_prototype.py
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import os
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
DATA = os.path.join(PKG, "data", "test", "sample_btc_daily.csv")
OUT = os.path.join(PKG, "docs", "en", "report-example.html")

FAST, SLOW = 10, 20
INIT_CAPITAL = 100_000.0


def load_rows(filename="sample_btc_daily.csv"):
    rows = []
    path = filename if os.path.isabs(filename) else os.path.join(os.path.dirname(DATA), filename)
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows.append({
                "t": row["datetime"][:10],
                "o": float(row["open"]), "h": float(row["high"]),
                "l": float(row["low"]), "c": float(row["close"]),
                "v": float(row["volume"]),
            })
    return rows


def sma(values, n):
    out = [None] * len(values)
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= n:
            total -= values[i - n]
        if i >= n - 1:
            out[i] = total / n
    return out


def run_backtest(rows, strategy="ma", fast_n=FAST, slow_n=SLOW):
    closes = [r["c"] for r in rows]
    fast, slow = sma(closes, fast_n), sma(closes, slow_n)
    prev_high, prev_low = [None] * len(rows), [None] * len(rows)
    rsi_series = rsi_calc(closes, fast_n) if strategy == "rsi" else None
    if strategy == "breakout":
        for i in range(len(rows)):
            if i >= fast_n:
                prev_high[i] = max(rows[j]["h"] for j in range(i - fast_n, i))
            if i >= slow_n:
                prev_low[i] = min(rows[j]["l"] for j in range(i - slow_n, i))
    cash, shares, entry = INIT_CAPITAL, 0.0, 0.0
    trades, equity = [], []
    for i, row in enumerate(rows):
        pos = 0
        price = row["c"]
        if strategy == "ma":
            if fast[i] is not None and slow[i] is not None:
                pos = 1 if fast[i] > slow[i] else (-1 if fast[i] < slow[i] else 0)
        elif strategy == "breakout":
            if shares == 0 and prev_high[i] is not None and price > prev_high[i]:
                pos = 1
            elif shares > 0 and prev_low[i] is not None and price < prev_low[i]:
                pos = -1
        elif strategy == "buyhold":
            if shares == 0:
                pos = 1
        elif strategy == "rsi":
            rv = rsi_series[i]
            if rv is not None:
                if shares == 0 and rv < slow_n:
                    pos = 1
                elif shares > 0 and rv > 100 - slow_n:
                    pos = -1
        if pos == 1 and shares == 0:
            shares = cash / price
            cash = 0.0
            entry = price
            trades.append({"entry": row["t"], "entry_px": price})
        elif pos == -1 and shares > 0:
            exit_px = price
            ret = exit_px / entry - 1.0
            cash = shares * exit_px
            shares = 0.0
            trades[-1].update({"exit": row["t"], "exit_px": exit_px,
                               "return": ret})
        equity.append(cash + shares * price)
    peak, max_dd, dd_series = equity[0], 0.0, []
    for value in equity:
        peak = max(peak, value)
        dd = (peak - value) / peak
        dd_series.append(-dd)
        max_dd = max(max_dd, dd)
    closed = [t for t in trades if "exit" in t]
    wins = len([t for t in closed if t["return"] > 0])
    metrics = {
        "total_return": equity[-1] / INIT_CAPITAL - 1.0,
        "max_drawdown": max_dd,
        "trades": len(closed),
        "win_rate": wins / len(closed) if closed else 0.0,
        "final_equity": equity[-1],
    }
    return fast, slow, equity, dd_series, closed, metrics


def compare_runs():
    specs = [
        ("BTC-like", "sample_btc_daily.csv", "ma", 10, 20, "MA crossover"),
        ("BTC-like", "sample_btc_daily.csv", "breakout", 20, 10, "Donchian breakout"),
        ("BTC-like", "sample_btc_daily.csv", "rsi", 14, 30, "RSI mean reversion"),
        ("ETH-like", "sample_eth_daily.csv", "ma", 10, 20, "MA crossover"),
        ("US-ETF-like", "sample_spy_daily.csv", "ma", 10, 20, "MA crossover"),
    ]
    out = []
    for label, filename, strategy, fast_n, slow_n, name in specs:
        rows = load_rows(filename)
        _f, _s, eq, _dd, _closed, m = run_backtest(rows, strategy, fast_n, slow_n)
        out.append({
            "dataset": label, "filename": filename, "strategy": strategy,
            "strategy_name": name, "fast": fast_n, "slow": slow_n,
            "bars": len(rows), "metrics": m,
            "equity": [100.0 * v / INIT_CAPITAL for v in eq],
        })
    return out


def rsi_calc(closes, n):
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    gain = loss = 0.0
    for i in range(1, n + 1):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gain += diff
        else:
            loss -= diff
    avg_g, avg_l = gain / n, loss / n
    out[n] = 100.0 if avg_l == 0 else 100 - 100 / (1 + avg_g / avg_l)
    for i in range(n + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        g = diff if diff > 0 else 0.0
        l = -diff if diff < 0 else 0.0
        avg_g = (avg_g * (n - 1) + g) / n
        avg_l = (avg_l * (n - 1) + l) / n
        out[i] = 100.0 if avg_l == 0 else 100 - 100 / (1 + avg_g / avg_l)
    return out


def svg_line(series, width=640, height=220, color="#4f8cff", fmt="{:.1f}"):
    pts = [v for v in series if v is not None]
    lo, hi = min(pts), max(pts)
    span = (hi - lo) or 1.0
    n = len(series)
    coords = []
    for i, value in enumerate(series):
        if value is None:
            continue
        x = 54 + (width - 68) * i / max(1, n - 1)
        y = 12 + (height - 36) * (1 - (value - lo) / span)
        coords.append(f"{x:.1f},{y:.1f}")
    poly = " ".join(coords)
    grid = []
    for g in range(5):
        yy = 12 + (height - 36) * g / 4
        val = hi - (hi - lo) * g / 4
        grid.append(f'<line x1="54" y1="{yy:.1f}" x2="{width-14}" y2="{yy:.1f}" '
                    f'stroke="#242b3a" stroke-width="1"/>')
        grid.append(f'<text x="6" y="{yy+4:.1f}" fill="#9aa4b2" font-size="10">'
                    f'{fmt.format(val)}</text>')
    return (f'<svg viewBox="0 0 {width} {height}" width="100%" '
            f'preserveAspectRatio="xMidYMid meet" role="img">'
            + "".join(grid)
            + f'<polyline fill="none" stroke="{color}" stroke-width="1.8" '
              f'points="{poly}"/></svg>')


def svg_multi(runs, width=1060, height=260):
    colors = ["#4f8cff", "#ef5350", "#26a69a", "#f5a623"]
    all_vals = [v for r in runs for v in r["equity"]]
    lo, hi = min(all_vals), max(all_vals)
    span = (hi - lo) or 1.0
    pad_l, pad_r, pad_t, pad_b = 54, 14, 14, 22
    grid = []
    for g in range(5):
        yy = pad_t + (height - pad_t - pad_b) * g / 4
        val = hi - (hi - lo) * g / 4
        grid.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width-pad_r}" y2="{yy:.1f}" stroke="#242b3a" stroke-width="1"/>')
        grid.append(f'<text x="6" y="{yy+4:.1f}" fill="#9aa4b2" font-size="10">{val:.0f}</text>')
    lines = []
    for idx, run in enumerate(runs):
        n = len(run["equity"])
        pts = []
        for i, v in enumerate(run["equity"]):
            x = pad_l + (width - pad_l - pad_r) * i / max(1, n - 1)
            y = pad_t + (height - pad_t - pad_b) * (1 - (v - lo) / span)
            pts.append(f"{x:.1f},{y:.1f}")
        lines.append(f'<polyline fill="none" stroke="{colors[idx % len(colors)]}" stroke-width="1.8" points="{" ".join(pts)}"/>')
        lx = pad_l + 6 + idx * 220
        lines.append(f'<line x1="{lx}" y1="10" x2="{lx+16}" y2="10" stroke="{colors[idx % len(colors)]}" stroke-width="3"/>')
        lines.append(f'<text x="{lx+22}" y="13" fill="#e6e9ef" font-size="11">{html.escape(run["dataset"])} · {html.escape(run["strategy_name"])} {run["fast"]}/{run["slow"]}</text>')
    return (f'<svg viewBox="0 0 {width} {height}" width="100%" preserveAspectRatio="xMidYMid meet" role="img">'
            + "".join(grid) + "".join(lines) + '</svg>')


DATASET_FILES = {
    "btc": "sample_btc_daily.csv", "eth": "sample_eth_daily.csv",
    "spy": "sample_spy_daily.csv", "sample_btc_daily": "sample_btc_daily.csv",
    "sample_eth_daily": "sample_eth_daily.csv", "sample_spy_daily": "sample_spy_daily.csv",
}
STRATEGY_NAMES = {
    "ma": "MA crossover", "breakout": "Donchian breakout",
    "buyhold": "Buy & hold benchmark", "rsi": "RSI mean reversion",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=None,
                        help="optional Playground config JSON to reproduce")
    parser.add_argument("--csv", default=None,
                        help="optional local CSV path to use instead of a bundled sample")
    parser.add_argument("--out", default=OUT)
    parser.add_argument("--meta-out", default=None,
                        help="optional JSON file to write metrics metadata")
    args = parser.parse_args()
    cfg = {}
    if args.config:
        with open(args.config, encoding="utf-8") as handle:
            cfg = json.load(handle)
    dataset_key = str(cfg.get("dataset") or "btc")
    csv_path = args.csv or cfg.get("csv_path")
    if csv_path:
        csv_path = os.path.abspath(os.path.expanduser(str(csv_path)))
        if not os.path.isfile(csv_path):
            raise SystemExit(f"CSV not found: {csv_path}")
        filename = csv_path
        dataset_key = "custom"
    else:
        filename = DATASET_FILES.get(dataset_key, "sample_btc_daily.csv")
    strategy = str(cfg.get("strategy") or "ma")
    if strategy not in STRATEGY_NAMES:
        strategy = "ma"
    params = cfg.get("params") or {}
    fast_p = int(params.get("fast", FAST) or FAST)
    slow_p = int(params.get("slow", SLOW) or SLOW)
    rows = load_rows(filename)
    _fast_arr, _slow_arr, equity, dd_series, trades, metrics = run_backtest(
        rows, strategy, fast_p, slow_p)
    strategy_label = STRATEGY_NAMES[strategy]
    dataset_display = os.path.basename(filename)[:-4] if filename.lower().endswith(".csv") else os.path.basename(filename)
    is_custom_csv = dataset_key == "custom"
    comparisons = compare_runs()
    if is_custom_csv:
        comparisons.insert(0, {
            "dataset": dataset_display, "filename": os.path.basename(filename),
            "strategy": strategy, "strategy_name": strategy_label,
            "fast": fast_p, "slow": slow_p, "bars": len(rows),
            "metrics": metrics,
            "equity": [100.0 * v / INIT_CAPITAL for v in equity],
        })
    generated = date.today().isoformat()
    config_obj = {
        "tool": "minibt desk Browser Playground (local static prototype)",
        "version": "1.4.0",
        "generated": generated,
        "dataset": dataset_display,
        "bars": len(rows),
        "data_range": [rows[0]["t"], rows[-1]["t"]],
        "strategy": strategy,
        "params": {"fast": fast_p, "slow": slow_p},
        "metrics": {
            "total_return": round(metrics["total_return"], 6),
            "max_drawdown": round(metrics["max_drawdown"], 6),
            "closed_trades": metrics["trades"],
            "win_rate": round(metrics["win_rate"], 6),
        },
        "caveats": [
            "Synthetic demo data; no fees/slippage/position sizing.",
            "Backtests are historical simulations; not financial advice.",
        ],
        "comparison": [
            {
                "dataset": c["filename"], "strategy": c["strategy"],
                "params": {"fast": c["fast"], "slow": c["slow"]},
                "total_return": round(c["metrics"]["total_return"], 6),
                "max_drawdown": round(c["metrics"]["max_drawdown"], 6),
                "closed_trades": c["metrics"]["trades"],
                "win_rate": round(c["metrics"]["win_rate"], 6),
            } for c in comparisons
        ],
        "reproduce": f"Use {dataset_display} in minibt desk with strategy {strategy} ({fast_p}/{slow_p}).",
    }
    config_raw = json.dumps(config_obj, indent=2)
    config_json = html.escape(config_raw)
    pct = lambda v: f"{v * 100:.2f}%"  # noqa: E731
    trade_rows = "".join(
        f"<tr><td>{html.escape(t['entry'])}</td><td>{t['entry_px']:.2f}</td>"
        f"<td>{html.escape(t.get('exit', 'open'))}</td>"
        f"<td>{t['exit_px']:.2f}" if 'exit_px' in t else
        f"<tr><td>{html.escape(t['entry'])}</td><td>{t['entry_px']:.2f}</td>"
        f"<td>open</td><td>—</td><td>—</td></tr>"
        for t in trades)
    comp_rows = "".join(
        f"<tr><td>{html.escape(c['dataset'])}</td>"
        f"<td>{html.escape(c['strategy_name'])}</td>"
        f"<td>{c['fast']}/{c['slow']}</td>"
        f"<td style=\"color:{'#26a69a' if c['metrics']['total_return'] >= 0 else '#ef5350'}\">"
        f"{pct(c['metrics']['total_return'])}</td>"
        f"<td>{pct(c['metrics']['max_drawdown'])}</td>"
        f"<td>{c['metrics']['trades']}</td>"
        f"<td>{pct(c['metrics']['win_rate'])}</td></tr>"
        for c in comparisons)
    equity_svg = svg_line(equity, color="#4f8cff", fmt="{:,.0f}")
    multi_svg = svg_multi(comparisons)
    dd_svg = svg_line(dd_series, color="#ef5350", fmt="{:.0%}")
    price_svg = svg_line([r["c"] for r in rows], color="#26a69a", fmt="{:.0f}")
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>minibt desk — Backtest Report (sample)</title>
<style>
:root{{--bg:#0f1115;--panel:#161a22;--text:#e6e9ef;--muted:#9aa4b2;--border:#262c38;--link:#6cb6ff}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:14px/1.6 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif}}
.wrap{{max-width:1080px;margin:0 auto;padding:24px 22px 60px}}
header{{border-bottom:1px solid var(--border);padding-bottom:14px;margin-bottom:18px}}
h1{{margin:0 0 4px;font-size:22px}}h2{{font-size:15px;margin:24px 0 10px}}
.tag{{color:var(--muted);font-size:12.5px}}
.meta{{display:flex;gap:18px;flex-wrap:wrap;margin-top:10px;color:var(--muted);font-size:12.5px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:16px 0}}
.kpi{{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:10px 12px}}
.kpi .k{{color:var(--muted);font-size:11.5px}}.kpi .v{{font-size:20px;font-weight:600;margin-top:2px}}
.cards{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
@media(max-width:860px){{.cards{{grid-template-columns:1fr}}.kpis{{grid-template-columns:repeat(2,1fr)}}}}
.card{{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:10px}}
.card h3{{margin:0 0 6px;font-size:12.5px;color:var(--muted);font-weight:500}}
table{{border-collapse:collapse;width:100%;font-size:12.5px}}
th,td{{border-bottom:1px solid var(--border);padding:6px 8px;text-align:left}}
th{{color:var(--muted);font-weight:500}}
pre{{background:#141923;border:1px solid var(--border);border-radius:8px;padding:12px;overflow:auto;font-size:12.5px}}
code{{background:#1d2330;padding:1px 5px;border-radius:4px}}
.note{{color:var(--muted);font-size:12px;border-left:3px solid #f5a623;background:#141a24;padding:6px 10px;margin-top:16px}}
footer{{margin-top:30px;border-top:1px solid var(--border);padding-top:12px;color:var(--muted);font-size:12px}}
a{{color:var(--link)}}
</style></head><body><div class="wrap">
<header>
  <h1>Backtest Report — <span style="color:#6cb6ff">{strategy_label}</span></h1>
  <div class="tag">minibt desk shareable-report prototype · minibt 1.4.0 · generated {generated}</div>
  <div class="meta">
    <span>Strategy: {strategy_label} ({fast_p}/{slow_p})</span>
    <span>Dataset: <code>{dataset_display}</code> ({'local CSV — user provided' if is_custom_csv else 'synthetic'})</span>
    <span>Range: {rows[0]['t']} → {rows[-1]['t']} ({len(rows)} bars)</span>
    <span>Initial capital: {INIT_CAPITAL:,.0f}</span>
  </div>
</header>

<div class="kpis">
  <div class="kpi"><div class="k">Total return</div><div class="v" style="color:{'#26a69a' if metrics['total_return'] >= 0 else '#ef5350'}">{pct(metrics['total_return'])}</div></div>
  <div class="kpi"><div class="k">Max drawdown</div><div class="v" style="color:#ef5350">{pct(metrics['max_drawdown'])}</div></div>
  <div class="kpi"><div class="k">Closed trades</div><div class="v">{metrics['trades']}</div></div>
  <div class="kpi"><div class="k">Win rate</div><div class="v">{pct(metrics['win_rate'])}</div></div>
</div>

<h2>Strategy comparison — synthetic sample pack</h2>
<div class="card">
<table><thead><tr><th>Dataset</th><th>Strategy</th><th>Fast/Entry · Slow/Exit</th>
<th>Total return</th><th>Max DD</th><th>Trades</th><th>Win rate</th></tr></thead>
<tbody>{comp_rows}</tbody></table>
<p style="color:#9aa4b2;font-size:12px;margin:8px 0 0">Same engine, no fees/slippage; in-sample illustration only — not a performance claim or financial advice.</p>
</div>
<div class="card" style="margin-top:14px"><h3>Normalized equity (initial = 100)</h3>{multi_svg}</div>

<div class="cards" style="margin-top:14px">
  <div class="card"><h3>Equity curve</h3>{equity_svg}</div>
  <div class="card"><h3>Drawdown</h3>{dd_svg}</div>
  <div class="card"><h3>Price (close) + synthetic data</h3>{price_svg}</div>
  <div class="card"><h3>Trade list</h3>
    <table><thead><tr><th>Entry</th><th>Entry px</th><th>Exit</th><th>Exit px</th><th>Return</th></tr></thead>
    <tbody>{trade_rows}</tbody></table>
  </div>
</div>

<h2>Reproduce</h2>
<pre><code>pip install minibt
python - &lt;&lt;'PY'
from minibt import *

class MA(Strategy):
    params = dict(length1={FAST}, length2={SLOW})

    def __init__(self):
        self.kline = self.get_kline(LocalDatas.sample_btc_daily)
        self.ma1 = self.kline.close.sma(self.params.length1)
        self.ma2 = self.kline.close.sma(self.params.length2)
        self.long_signal = self.ma1.cross_up(self.ma2)
        self.short_signal = self.ma1.cross_down(self.ma2)

    def next(self):
        if not self.kline.position and self.long_signal.new:
            self.kline.buy()
        elif self.kline.position &gt; 0 and self.short_signal.new:
            self.kline.sell()

Bt(MA).run(isplot=False)
PY</code></pre>

<p class="note"><strong>{'Local CSV data:' if is_custom_csv else 'Synthetic data:'}</strong>
{f'<code>{dataset_display}</code> was provided by the user as a local CSV; this report was generated locally and no data was uploaded.' if is_custom_csv else '<code>' + dataset_display + '</code> is a 100% synthetic demo series generated by minibt (<code>scripts/gen_global_samples.py</code>), not real market data.'} Illustration only: no fees/slippage, no position sizing,
no dividends; backtests are historical simulations and do not guarantee future
results — not financial advice.</p>

<details style="margin-top:18px">
  <summary style="cursor:pointer;color:#6cb6ff">Reproducible config JSON</summary>
  <p><button id="dlCfg" type="button" style="background:#1f3b6d;border:1px solid #2c5aa0;color:#e6e9ef;border-radius:6px;padding:6px 10px;cursor:pointer">Download config JSON</button></p>
  <pre><code>{config_json}</code></pre>
</details>
<script type="application/json" id="cfgData">{config_raw}</script>
<script>
(function(){{
  const btn=document.getElementById('dlCfg');
  if(!btn) return;
  btn.addEventListener('click', function(){{
    const text=document.getElementById('cfgData').textContent;
    const blob=new Blob([text],{{type:'application/json'}});
    const a=document.createElement('a');
    a.href=URL.createObjectURL(blob);
    a.download='minibt-report-config.json';
    document.body.appendChild(a); a.click();
    setTimeout(function(){{URL.revokeObjectURL(a.href); a.remove();}},400);
  }});
}})();
</script>

<footer>
  Repro context: <strong>minibt desk</strong> — local-first quant workbench
  (charts, backtests, strategy lab, auditable AI agent). Shareable static HTML
  report prototype (G8). Desk chart pages and Strategy Lab also export
  self-contained shareable HTML reports.
  Site / docs: <a href="index.html">English docs</a> ·
  <a href="https://github.com/MiniBtMaster/minibt">GitHub</a>
</footer>
</div></body></html>
"""
    out_path = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(page)
    print(f"wrote {out_path} ({os.path.getsize(out_path)} bytes)")
    if args.meta_out:
        meta_path = os.path.abspath(args.meta_out)
        os.makedirs(os.path.dirname(meta_path), exist_ok=True)
        meta = {
            "generated": generated,
            "dataset": dataset_display, "strategy": strategy,
            "strategy_name": strategy_label,
            "params": {"fast": fast_p, "slow": slow_p},
            "bars": len(rows),
            "data_range": [rows[0]["t"], rows[-1]["t"]],
            "equity_spark": [round(100.0 * v / INIT_CAPITAL, 2)
                             for v in equity[::max(1, len(equity) // 40)]],
            "metrics": {
                "total_return": round(metrics["total_return"], 6),
                "max_drawdown": round(metrics["max_drawdown"], 6),
                "closed_trades": metrics["trades"],
                "win_rate": round(metrics["win_rate"], 6),
            },
        }
        with open(meta_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(meta, fh, indent=2)
        print(f"wrote {meta_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
