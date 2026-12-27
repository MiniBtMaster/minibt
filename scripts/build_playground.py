"""Build a self-contained static browser playground prototype (no install).

Reads the synthetic `sample_*_daily.csv` files in data/test/ and writes
`docs/en/playground/index.html` with inline data + a small vanilla-JS
candlestick/MA/equity chart and a moving-average crossover backtest.

The page makes no network requests and has no dependencies. It is a local
prototype for the planned hosted Playground (G7); all bundled prices are
synthetic demo data.

Usage (from the repository root)::

    python scripts/build_playground.py
"""
from __future__ import annotations

import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
DATA = os.path.join(PKG, "data", "test")
OUT = os.path.join(PKG, "docs", "en", "playground", "index.html")

SERIES = [
    ("btc", "sample_btc_daily.csv", "BTC-like (synthetic)"),
    ("eth", "sample_eth_daily.csv", "ETH-like (synthetic)"),
    ("spy", "sample_spy_daily.csv", "US-ETF-like (synthetic)"),
]


def load_csv(name: str):
    rows = []
    with open(os.path.join(DATA, name), encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows.append({
                "t": row["datetime"][:10],
                "o": float(row["open"]), "h": float(row["high"]),
                "l": float(row["low"]), "c": float(row["close"]),
                "v": float(row["volume"]),
            })
    return rows


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>minibt desk — Browser Playground (local prototype)</title>
<style>
:root{--bg:#0f1115;--panel:#161a22;--text:#e6e9ef;--muted:#9aa4b2;--border:#262c38;--green:#26a69a;--red:#ef5350;--blue:#4f8cff;--orange:#f5a623}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif}
header{padding:16px 22px;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:14px;flex-wrap:wrap}
header h1{font-size:17px;margin:0}header .tag{color:var(--muted);font-size:12.5px}
main{padding:16px 22px 40px;max-width:1280px;margin:0 auto}
.controls{display:flex;gap:12px;flex-wrap:wrap;align-items:end;margin-bottom:12px}
label{display:flex;flex-direction:column;font-size:12px;color:var(--muted);gap:4px}
select,input,button{background:var(--panel);color:var(--text);border:1px solid var(--border);border-radius:6px;padding:6px 9px;font-size:13px}
button{background:#1f3b6d;border-color:#2c5aa0;cursor:pointer}button:hover{background:#274c8a}
.grid{display:grid;grid-template-columns:2fr 1fr;gap:14px}
@media(max-width:960px){.grid{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:12px}
canvas{width:100%;height:auto;display:block}
.metrics{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}
.metric{background:#11151d;border:1px solid var(--border);border-radius:6px;padding:8px 10px}
.metric .k{color:var(--muted);font-size:11.5px}.metric .v{font-size:17px;font-weight:600;margin-top:2px}
.mono{font-family:Consolas,monospace;font-size:12px;color:var(--muted)}
.note{color:var(--muted);font-size:12px;margin-top:12px;border-left:3px solid var(--orange);padding:4px 10px;background:#141a24}
a{color:#6cb6ff}
</style></head><body>
<header><h1>minibt desk — Browser Playground</h1><span class="tag">local static prototype · vanilla JS · no install · no network</span></header>
<main>
<div class="controls">
  <label>Dataset<select id="dataset"></select></label>
  <label>Strategy<select id="strategy">
    <option value="ma">MA crossover (long-only)</option>
    <option value="breakout">Donchian breakout (long-only)</option>
    <option value="buyhold">Buy &amp; hold (benchmark)</option>
    <option value="rsi">RSI mean reversion (long-only)</option>
  </select></label>
  <label>Language<select id="lang">
    <option value="auto">Auto / 自动</option>
    <option value="en">English</option>
    <option value="zh">中文</option>
  </select></label>
  <label>Preset<select id="preset">
    <option value="default">Default</option>
    <option value="conservative">Conservative</option>
    <option value="aggressive">Aggressive</option>
    <option value="">Custom</option>
  </select></label>
  <button id="savePreset">Save preset</button>
  <button id="renamePreset">Rename preset</button>
  <button id="deletePreset">Delete preset</button>
  <button id="managePresets">Manage presets</button>
  <button id="exportPresets">Export presets</button>
  <label>Import presets<input id="presetFile" type="file" accept=".json,application/json"></label>
  <button id="clearPreset">Clear presets</button>
  <label><span id="lblFast">Fast MA</span><input id="ma1" type="number" value="10" min="2" max="120"></label>
  <label><span id="lblSlow">Slow MA</span><input id="ma2" type="number" value="20" min="3" max="200"></label>
  <label>Load local CSV<input id="csvFile" type="file" accept=".csv,text/csv"></label>
  <label>Load config JSON<input id="cfgFile" type="file" accept=".json,application/json"></label>
  <button id="run">Run backtest</button>
  <button id="optimize">Optimize</button>
  <button id="download">Download report HTML</button>
  <button id="downloadCfg">Download config JSON</button>
  <button id="copyCfg">Copy config JSON</button>
  <button id="shareLink">Copy share link</button>
  <input id="shareInput" type="text" placeholder="paste share link or #hash" style="min-width:210px">
  <button id="loadShare">Load share link</button>
  <button id="pasteShare">Paste &amp; load</button>
  <span id="shareStatus" class="mono" style="color:#26a69a;user-select:text"></span>
  <button id="copyShareError" style="display:none">Copy error</button>
  <button id="retryShare" style="display:none">Retry</button>
  <label style="flex-direction:row;align-items:center;gap:6px"><input id="showRsi" type="checkbox" checked> RSI</label>
  <label style="flex-direction:row;align-items:center;gap:6px"><input id="showMacd" type="checkbox" checked> MACD</label>
  <span class="mono" id="range"></span>
</div>
<p class="mono" id="stratHelp" style="margin:-4px 0 10px;color:#9aa4b2"></p>
<div class="grid">
  <div>
    <div class="card"><canvas id="price" width="820" height="430"></canvas></div>
    <div class="card" style="margin-top:14px"><canvas id="rsi" width="820" height="140"></canvas></div>
    <div class="card" style="margin-top:14px"><canvas id="macd" width="820" height="160"></canvas></div>
  </div>
  <div>
    <div class="card" style="margin-bottom:14px">
      <div class="metrics" id="metrics"></div>
    </div>
    <div class="card"><canvas id="equity" width="360" height="210"></canvas></div>
  </div>
</div>
<div class="card" id="sweepCard" style="margin-top:14px;display:none">
  <h3 style="margin:0 0 8px;color:var(--muted);font-size:12.5px;font-weight:500">Top parameter combinations (in-sample, sorted by total return)</h3>
  <div id="sweep"></div>
</div>
<p class="note" id="dataNote">Demo data is <strong>100% synthetic</strong> (generated by minibt's
<code>scripts/gen_global_samples.py</code>), not real market data. Long-only MA-cross
illustration, no fees/slippage; backtests are historical simulations and do not
guarantee future results — not financial advice.</p>
<p class="note">This is a local prototype of the planned hosted Playground.
Readme / docs: <a href="../index.html">English docs</a> ·
<a href="../report-example.html">Sample report</a> ·
<a href="https://github.com/MiniBtMaster/minibt">GitHub</a></p>
<div id="presetModal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:50;align-items:center;justify-content:center">
  <div style="background:#161a22;border:1px solid #262c38;border-radius:10px;padding:16px;min-width:420px;max-width:92vw">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
      <strong>Manage presets — <span id="pmStrat"></span></strong>
      <button id="pmClose">Close</button>
    </div>
    <div id="pmList" class="mono" style="display:flex;flex-direction:column;gap:6px"></div>
  </div>
</div>
</main>
<script>
const DATA = __DATA__;
const DATASETS = __LABELS__;
const $ = (id) => document.getElementById(id);
const sel = $('dataset');
DATASETS.forEach(([key, label]) => {
  const o = document.createElement('option'); o.value = key; o.textContent = label; sel.appendChild(o);
});
function sma(values, n) {
  const out = new Array(values.length).fill(null); let sum = 0;
  for (let i = 0; i < values.length; i++) {
    sum += values[i];
    if (i >= n) sum -= values[i - n];
    if (i >= n - 1) out[i] = sum / n;
  }
  return out;
}
function backtest(rows, fastN, slowN, strategy) {
  strategy = strategy || 'ma';
  const closes = rows.map(r => r.c);
  const f = sma(closes, fastN), s = sma(closes, slowN);
  // Donchian breakout: enter above prior fastN-bar high, exit below prior slowN-bar low
  let prevHigh = null, prevLow = null, rsiSeries = null;
  if (strategy === 'rsi') rsiSeries = rsiCalc(closes, fastN);
  if (strategy === 'breakout') {
    prevHigh = new Array(rows.length).fill(null);
    prevLow = new Array(rows.length).fill(null);
    for (let i = 0; i < rows.length; i++) {
      if (i >= fastN) {
        let hi = -Infinity;
        for (let j = i - fastN; j < i; j++) hi = Math.max(hi, rows[j].h);
        prevHigh[i] = hi;
      }
      if (i >= slowN) {
        let lo = Infinity;
        for (let j = i - slowN; j < i; j++) lo = Math.min(lo, rows[j].l);
        prevLow[i] = lo;
      }
    }
  }
  let cash = 100000, shares = 0, entry = 0, trades = [], tradeList = [], equity = [];
  for (let i = 0; i < rows.length; i++) {
    let pos = 0;
    if (strategy === 'ma') {
      if (f[i] !== null && s[i] !== null) pos = f[i] > s[i] ? 1 : (f[i] < s[i] ? -1 : 0);
    } else if (strategy === 'breakout') {
      if (shares === 0 && prevHigh[i] !== null && closes[i] > prevHigh[i]) pos = 1;
      else if (shares > 0 && prevLow[i] !== null && closes[i] < prevLow[i]) pos = -1;
    } else if (strategy === 'buyhold') {
      if (shares === 0) pos = 1;
    } else if (strategy === 'rsi') {
      if (rsiSeries[i] !== null) {
        if (shares === 0 && rsiSeries[i] < slowN) pos = 1;
        else if (shares > 0 && rsiSeries[i] > 100 - slowN) pos = -1;
      }
    }
    if (pos === 1 && shares === 0) {
      shares = cash / closes[i]; entry = closes[i]; cash = 0;
      tradeList.push({ entry: rows[i].t, entryPx: entry });
    } else if (pos === -1 && shares > 0) {
      const exit = closes[i]; const pnl = (exit / entry - 1);
      trades.push(pnl); cash = shares * exit; shares = 0;
      const last = tradeList[tradeList.length - 1];
      if (last) { last.exit = rows[i].t; last.exitPx = exit; last.pnl = pnl; }
    }
    equity.push(cash + shares * closes[i]);
  }
  const finalEq = equity[equity.length - 1] || 100000;
  let peak = equity[0] || 100000, maxDD = 0;
  equity.forEach(v => { peak = Math.max(peak, v); maxDD = Math.max(maxDD, (peak - v) / peak); });
  const wins = trades.filter(p => p > 0).length;
  return { f, s, equity, totalReturn: finalEq / 100000 - 1, maxDD,
           trades: trades.length, winRate: trades.length ? wins / trades.length : 0,
           tradeList };
}
function drawPrice(rows, res) {
  const cv = $('price'), ctx = cv.getContext('2d');
  const W = cv.width, H = cv.height, padL = 58, padR = 14, padT = 12, padB = 26;
  ctx.clearRect(0, 0, W, H); ctx.fillStyle = '#161a22'; ctx.fillRect(0, 0, W, H);
  let min = Infinity, max = -Infinity;
  rows.forEach(r => { min = Math.min(min, r.l); max = Math.max(max, r.h); });
  res.f.forEach(v => { if (v !== null) { min = Math.min(min, v); max = Math.max(max, v); } });
  res.s.forEach(v => { if (v !== null) { min = Math.min(min, v); max = Math.max(max, v); } });
  const span = (max - min) || 1; min -= span * 0.06; max += span * 0.06;
  const x = i => padL + (W - padL - padR) * (i + 0.5) / rows.length;
  const y = p => padT + (H - padT - padB) * (1 - (p - min) / (max - min));
  ctx.strokeStyle = '#232938'; ctx.lineWidth = 1; ctx.fillStyle = '#9aa4b2'; ctx.font = '11px monospace';
  for (let g = 0; g <= 4; g++) {
    const p = min + (max - min) * g / 4, yy = y(p);
    ctx.beginPath(); ctx.moveTo(padL, yy); ctx.lineTo(W - padR, yy); ctx.stroke();
    ctx.fillText(p.toFixed(1), 6, yy + 4);
  }
  const cw = Math.max(1.5, (W - padL - padR) / rows.length * 0.62);
  rows.forEach((r, i) => {
    const up = r.c >= r.o; ctx.strokeStyle = ctx.fillStyle = up ? '#26a69a' : '#ef5350';
    const xx = x(i);
    ctx.beginPath(); ctx.moveTo(xx, y(r.h)); ctx.lineTo(xx, y(r.l)); ctx.stroke();
    const top = y(Math.max(r.o, r.c)), bot = y(Math.min(r.o, r.c));
    ctx.fillRect(xx - cw / 2, top, cw, Math.max(1, bot - top));
  });
  const drawLine = (arr, color) => {
    ctx.strokeStyle = color; ctx.lineWidth = 1.5; ctx.beginPath(); let started = false;
    arr.forEach((v, i) => {
      if (v === null) return;
      if (!started) { ctx.moveTo(x(i), y(v)); started = true; } else ctx.lineTo(x(i), y(v));
    }); ctx.stroke();
  };
  drawLine(res.f, '#4f8cff'); drawLine(res.s, '#f5a623');
  ctx.fillStyle = '#4f8cff'; ctx.fillText('MA fast', padL + 4, padT + 12);
  ctx.fillStyle = '#f5a623'; ctx.fillText('MA slow', padL + 56, padT + 12);
  ctx.fillStyle = '#9aa4b2';
  ctx.fillText(rows[0].t, padL, H - 8);
  ctx.fillText(rows[rows.length - 1].t, W - padR - 70, H - 8);
}
function rsiCalc(closes, n) {
  n = n || 14;
  const out = new Array(closes.length).fill(null);
  if (closes.length <= n) return out;
  let gain = 0, loss = 0;
  for (let i = 1; i <= n; i++) {
    const d = closes[i] - closes[i - 1];
    if (d >= 0) gain += d; else loss -= d;
  }
  let avgG = gain / n, avgL = loss / n;
  out[n] = avgL === 0 ? 100 : 100 - 100 / (1 + avgG / avgL);
  for (let i = n + 1; i < closes.length; i++) {
    const d = closes[i] - closes[i - 1];
    const g = d > 0 ? d : 0, l = d < 0 ? -d : 0;
    avgG = (avgG * (n - 1) + g) / n;
    avgL = (avgL * (n - 1) + l) / n;
    out[i] = avgL === 0 ? 100 : 100 - 100 / (1 + avgG / avgL);
  }
  return out;
}
function drawRsi(rows) {
  const cv = $('rsi'), ctx = cv.getContext('2d');
  const W = cv.width, H = cv.height, padL = 58, padR = 14, padT = 14, padB = 20;
  ctx.clearRect(0, 0, W, H); ctx.fillStyle = '#161a22'; ctx.fillRect(0, 0, W, H);
  const series = rsiCalc(rows.map(r => r.c), 14);
  const x = i => padL + (W - padL - padR) * (i + 0.5) / rows.length;
  const y = v => padT + (H - padT - padB) * (1 - v / 100);
  ctx.font = '11px monospace'; ctx.lineWidth = 1;
  [30, 50, 70].forEach(level => {
    const yy = y(level);
    ctx.strokeStyle = level === 50 ? '#232938' : '#3a2f4a';
    ctx.setLineDash(level === 50 ? [] : [4, 4]);
    ctx.beginPath(); ctx.moveTo(padL, yy); ctx.lineTo(W - padR, yy); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = '#9aa4b2'; ctx.fillText(String(level), 14, yy + 4);
  });
  ctx.fillStyle = '#9aa4b2'; ctx.fillText('RSI(14)', padL + 4, padT + 2);
  ctx.strokeStyle = '#c084fc'; ctx.lineWidth = 1.5; ctx.beginPath();
  let started = false;
  series.forEach((v, i) => {
    if (v === null) return;
    if (!started) { ctx.moveTo(x(i), y(v)); started = true; } else ctx.lineTo(x(i), y(v));
  });
  ctx.stroke();
}
function emaCalc(values, n) {
  const out = new Array(values.length).fill(null);
  const k = 2 / (n + 1);
  let prev = null;
  for (let i = 0; i < values.length; i++) {
    if (i === n - 1) {
      let sum = 0; for (let j = 0; j < n; j++) sum += values[j];
      prev = sum / n; out[i] = prev;
    } else if (i >= n) {
      prev = values[i] * k + prev * (1 - k); out[i] = prev;
    }
  }
  return out;
}
function macdCalc(closes) {
  const e12 = emaCalc(closes, 12), e26 = emaCalc(closes, 26);
  const dif = closes.map((_, i) => (e12[i] !== null && e26[i] !== null) ? e12[i] - e26[i] : null);
  const valid = dif.filter(v => v !== null);
  const deaValid = emaCalc(valid, 9);
  const dea = new Array(closes.length).fill(null);
  let j = 0;
  for (let i = 0; i < closes.length; i++) { if (dif[i] !== null) { dea[i] = deaValid[j]; j++; } }
  const hist = closes.map((_, i) => (dif[i] !== null && dea[i] !== null) ? dif[i] - dea[i] : null);
  return { dif, dea, hist };
}
function drawMacd(rows) {
  const cv = $('macd'), ctx = cv.getContext('2d');
  const W = cv.width, H = cv.height, padL = 58, padR = 14, padT = 14, padB = 18;
  ctx.clearRect(0, 0, W, H); ctx.fillStyle = '#161a22'; ctx.fillRect(0, 0, W, H);
  const { dif, dea, hist } = macdCalc(rows.map(r => r.c));
  const vals = [...dif, ...dea, ...hist].filter(v => v !== null);
  const maxAbs = Math.max(...vals.map(Math.abs)) || 1;
  const x = i => padL + (W - padL - padR) * (i + 0.5) / rows.length;
  const y = v => padT + (H - padT - padB) * (1 - (v + maxAbs) / (2 * maxAbs));
  ctx.strokeStyle = '#232938'; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(padL, y(0)); ctx.lineTo(W - padR, y(0)); ctx.stroke();
  ctx.fillStyle = '#9aa4b2'; ctx.font = '11px monospace';
  ctx.fillText('MACD(12,26,9)', padL + 4, padT + 2);
  ctx.fillText(maxAbs.toFixed(2), 6, padT + 4); ctx.fillText((-maxAbs).toFixed(2), 6, H - padB);
  const bw = Math.max(1, (W - padL - padR) / rows.length * 0.55);
  hist.forEach((v, i) => {
    if (v === null) return;
    ctx.fillStyle = v >= 0 ? 'rgba(38,166,154,0.7)' : 'rgba(239,83,80,0.7)';
    const yy = y(v);
    ctx.fillRect(x(i) - bw / 2, Math.min(yy, y(0)), bw, Math.abs(yy - y(0)));
  });
  const line = (arr, color) => {
    ctx.strokeStyle = color; ctx.lineWidth = 1.4; ctx.beginPath(); let started = false;
    arr.forEach((v, i) => { if (v === null) return; if (!started) { ctx.moveTo(x(i), y(v)); started = true; } else ctx.lineTo(x(i), y(v)); });
    ctx.stroke();
  };
  line(dif, '#4f8cff'); line(dea, '#f5a623');
  ctx.fillStyle = '#4f8cff'; ctx.fillText('DIF', padL + 108, padT + 2);
  ctx.fillStyle = '#f5a623'; ctx.fillText('DEA', padL + 140, padT + 2);
}
function drawEquity(equity) {
  const cv = $('equity'), ctx = cv.getContext('2d');
  const W = cv.width, H = cv.height, padL = 52, padR = 10, padT = 14, padB = 18;
  ctx.clearRect(0, 0, W, H); ctx.fillStyle = '#161a22'; ctx.fillRect(0, 0, W, H);
  const min = Math.min(...equity), max = Math.max(...equity), span = (max - min) || 1;
  const x = i => padL + (W - padL - padR) * i / Math.max(1, equity.length - 1);
  const y = v => padT + (H - padT - padB) * (1 - (v - min) / span);
  ctx.strokeStyle = '#4f8cff'; ctx.lineWidth = 1.6; ctx.beginPath();
  equity.forEach((v, i) => { i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v)); }); ctx.stroke();
  ctx.fillStyle = '#9aa4b2'; ctx.font = '11px monospace';
  ctx.fillText(max.toFixed(0), 4, padT + 4); ctx.fillText(min.toFixed(0), 4, H - padB);
  ctx.fillText('Equity (initial 100,000)', padL + 4, H - 4);
}
let STATE = null;
const pctOf = v => (v * 100).toFixed(2) + '%';
function selectedLabel() {
  const opt = sel.options[sel.selectedIndex];
  return opt ? opt.textContent : sel.value;
}
function render() {
  const rows = DATA[sel.value];
  if (!rows || rows.length < 20) return;
  const strategy = $('strategy').value;
  const isBreak = strategy === 'breakout';
  const isBuyHold = strategy === 'buyhold';
  const isRsi = strategy === 'rsi';
  let fastN = parseInt($('ma1').value, 10), slowN = parseInt($('ma2').value, 10);
  if (isRsi) {
    if (!(fastN >= 2 && fastN <= 60)) fastN = 14;
    if (!(slowN >= 5 && slowN <= 45)) slowN = 30;
  } else {
    if (!(fastN >= 2)) fastN = 10; if (!(slowN > fastN)) slowN = fastN + 1;
  }
  $('ma1').value = fastN; $('ma2').value = slowN;
  $('lblFast').textContent = isBuyHold ? 'Fast (n/a)' : (isRsi ? 'RSI period' : (isBreak ? 'Entry lookback' : 'Fast MA'));
  $('lblSlow').textContent = isBuyHold ? 'Slow (n/a)' : (isRsi ? 'OS threshold' : (isBreak ? 'Exit lookback' : 'Slow MA'));
  $('stratHelp').textContent = isBuyHold
    ? 'Rule: buy at the first bar and hold to the end (benchmark). No parameters.'
    : (isRsi
      ? `Rule: buy when RSI(${fastN}) falls below ${slowN}; sell when RSI rises above ${100 - slowN}. Long-only, full allocation, close prices.`
      : (isBreak
        ? `Rule: buy when close breaks above the prior ${fastN}-bar high; sell when close breaks below the prior ${slowN}-bar low. Long-only, full allocation, close prices.`
        : `Rule: buy when MA(${fastN}) crosses above MA(${slowN}); sell when it crosses below. Long-only, full allocation, close prices.`));
  $('ma1').disabled = isBuyHold; $('ma2').disabled = isBuyHold;
  $('optimize').disabled = isBuyHold;
  const res = backtest(rows, fastN, slowN, strategy);
  STATE = { rows, res, fastN, slowN, strategy, label: selectedLabel(), key: sel.value,
            rsi: $('showRsi').checked, macd: $('showMacd').checked };
  try {
    const route = JSON.stringify({ d: sel.value, s: strategy, f: fastN, l: slowN,
                                   r: $('showRsi').checked ? 1 : 0, m: $('showMacd').checked ? 1 : 0,
                                   p: $('preset').value || '' });
    history.replaceState(null, '', '#' + encodeURIComponent(route));
  } catch (e) {}
  drawPrice(rows, res);
  const showRsi = $('showRsi').checked, showMacd = $('showMacd').checked;
  $('rsi').closest('.card').style.display = showRsi ? '' : 'none';
  $('macd').closest('.card').style.display = showMacd ? '' : 'none';
  if (showRsi) drawRsi(rows);
  if (showMacd) drawMacd(rows);
  drawEquity(res.equity);
  $('range').textContent = `${rows.length} bars · ${rows[0].t} → ${rows[rows.length - 1].t}`;
  $('metrics').innerHTML = `
    <div class="metric"><div class="k">Total return</div><div class="v" style="color:${res.totalReturn>=0?'#26a69a':'#ef5350'}">${pctOf(res.totalReturn)}</div></div>
    <div class="metric"><div class="k">Max drawdown</div><div class="v" style="color:#ef5350">${pctOf(res.maxDD)}</div></div>
    <div class="metric"><div class="k">Closed trades</div><div class="v">${res.trades}</div></div>
    <div class="metric"><div class="k">Win rate</div><div class="v">${pctOf(res.winRate)}</div></div>`;
  $('dataNote').style.borderLeftColor = sel.value === 'custom' ? '#4f8cff' : '#f5a623';
}
function parseCsv(text) {
  const lines = String(text || '').replace(/\r/g, '').split('\n').filter(l => l.trim());
  if (lines.length < 3) throw new Error('need at least a header and 2 data rows');
  const header = lines[0].split(',').map(h => h.trim().replace(/^["']|["']$/g, '').toLowerCase());
  const aliases = { datetime: ['datetime','date_time','date','time','timestamp'], open: ['open','o'], high: ['high','h'], low: ['low','l'], close: ['close','c'], volume: ['volume','vol','v'] };
  const idx = {};
  Object.keys(aliases).forEach(k => {
    idx[k] = header.findIndex(h => aliases[k].includes(h));
    if (idx[k] < 0) throw new Error('missing column: ' + k);
  });
  const rows = [];
  for (let i = 1; i < lines.length; i++) {
    const parts = lines[i].split(',');
    const v = k => parseFloat(String(parts[idx[k]] || '').trim());
    const c = v('close');
    if (!isFinite(c)) continue;
    const rawT = String(parts[idx.datetime] || '').trim().replace(/^["']|["']$/g, '');
    rows.push({ t: rawT.slice(0, 10) || String(i), o: v('open') || c, h: v('high') || c, l: v('low') || c, c, v: v('volume') || 0 });
  }
  if (rows.length < 20) throw new Error('need at least 20 valid rows');
  return rows;
}
sel.addEventListener('change', render);
const PRESETS = {
  ma: { default: [10, 20], conservative: [20, 50], aggressive: [5, 10] },
  breakout: { default: [10, 20], conservative: [20, 40], aggressive: [5, 12] },
  rsi: { default: [14, 30], conservative: [14, 25], aggressive: [14, 35] },
  buyhold: null
};
const PRESET_KEY = 'minibt-playground-custom-preset';
function savedPresets() {
  let all = {};
  try { all = JSON.parse(localStorage.getItem(PRESET_KEY) || '{}') || {}; }
  catch (e) { all = {}; }
  Object.keys(all).forEach(k => {
    if (Array.isArray(all[k])) all[k] = { 'Saved': all[k] };
  });
  return all;
}
function refreshMineOption(keepValue) {
  const selectP = $('preset');
  const strategy = $('strategy').value;
  const saved = savedPresets()[strategy] || {};
  const current = keepValue !== undefined ? keepValue : selectP.value;
  [...selectP.options].filter(o => o.value.startsWith('mine:')).forEach(o => o.remove());
  const names = Object.keys(saved);
  names.forEach(name => {
    const opt = document.createElement('option');
    opt.value = 'mine:' + name;
    opt.textContent = `Mine: ${name} (${saved[name][0]}/${saved[name][1]})`;
    selectP.appendChild(opt);
  });
  if (current && current.startsWith('mine:')) {
    const exists = [...selectP.options].some(o => o.value === current);
    selectP.value = exists ? current : (names.length ? 'mine:' + names[0] : 'default');
  }
}
function applyPreset() {
  const strategy = $('strategy').value;
  const name = $('preset').value;
  if (name.startsWith('mine:')) {
    const key = name.slice(5);
    const saved = savedPresets()[strategy] || {};
    const sp = saved[key];
    if (!sp) return;
    $('ma1').value = sp[0]; $('ma2').value = sp[1];
    return;
  }
  const table = PRESETS[strategy];
  if (!name || !table || !table[name]) return;
  $('ma1').value = table[name][0];
  $('ma2').value = table[name][1];
}
$('savePreset').addEventListener('click', () => {
  const strategy = $('strategy').value;
  if (strategy === 'buyhold') { return; }
  const fast = parseInt($('ma1').value, 10), slow = parseInt($('ma2').value, 10);
  if (!(fast >= 2) || !(slow >= 2)) { return; }
  const defaultName = `${strategy} ${fast}/${slow}`;
  let name = defaultName;
  try { name = (window.prompt('Preset name', defaultName) || '').trim(); } catch (e) { name = defaultName; }
  if (!name) return;
  const all = savedPresets();
  all[strategy] = all[strategy] || {};
  all[strategy][name] = [fast, slow];
  try { localStorage.setItem(PRESET_KEY, JSON.stringify(all)); } catch (e) {}
  refreshMineOption('mine:' + name);
  $('preset').value = 'mine:' + name;
  $('range').textContent = `${T('presetSaved')}: ${name} (${fast}/${slow})`;
});
$('preset').addEventListener('change', () => {
  if ($('strategy').value === 'buyhold') { $('preset').value = ''; return; }
  if ($('preset').value) {
    applyPreset();
    $('sweepCard').style.display = 'none';
    render();
  }
});
$('ma1').addEventListener('input', () => { $('preset').value = ''; });
$('ma2').addEventListener('input', () => { $('preset').value = ''; });
$('renamePreset').addEventListener('click', () => {
  const strategy = $('strategy').value;
  const cur = $('preset').value;
  if (!cur.startsWith('mine:')) { $('range').textContent = 'select a saved preset to rename'; return; }
  const oldName = cur.slice(5);
  const all = savedPresets();
  if (!all[strategy] || !all[strategy][oldName]) return;
  let newName = oldName;
  try { newName = (window.prompt('New preset name', oldName) || '').trim(); } catch (e) { newName = oldName; }
  if (!newName || newName === oldName) return;
  if (all[strategy][newName]) {
    let overwrite = true;
    try { overwrite = window.confirm(`Preset "${newName}" exists. Overwrite?`); } catch (e) { overwrite = true; }
    if (!overwrite) return;
  }
  all[strategy][newName] = all[strategy][oldName];
  delete all[strategy][oldName];
  try { localStorage.setItem(PRESET_KEY, JSON.stringify(all)); } catch (e) {}
  refreshMineOption('mine:' + newName);
  $('preset').value = 'mine:' + newName;
  $('range').textContent = `preset renamed: ${oldName} -> ${newName}`;
});
$('deletePreset').addEventListener('click', () => {
  const strategy = $('strategy').value;
  const cur = $('preset').value;
  if (!cur.startsWith('mine:')) { $('range').textContent = 'select a saved preset to delete'; return; }
  const name = cur.slice(5);
  const all = savedPresets();
  if (!all[strategy] || !all[strategy][name]) return;
  delete all[strategy][name];
  if (!Object.keys(all[strategy]).length) delete all[strategy];
  try { localStorage.setItem(PRESET_KEY, JSON.stringify(all)); } catch (e) {}
  refreshMineOption('default');
  $('preset').value = 'default';
  applyPreset();
  render();
  $('range').textContent = `preset deleted: ${name}`;
  setTimeout(render, 1200);
});
function openPresetManager() {
  const strategy = $('strategy').value;
  $('pmStrat').textContent = strategy;
  $('presetModal').style.display = 'flex';
  renderPresetManager();
}
function renderPresetManager() {
  const strategy = $('strategy').value;
  const saved = savedPresets()[strategy] || {};
  const names = Object.keys(saved);
  const host = $('pmList');
  if (!names.length) {
    host.innerHTML = '<div style="color:#9aa4b2">No saved presets for this strategy.</div>';
    return;
  }
  host.innerHTML = names.map((name, idx) => `
    <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
      <span style="min-width:150px">${name.replace(/[<>&]/g, c => ({'<':'&lt;','>':'&gt;','&':'&amp;'}[c]))} (${saved[name][0]}/${saved[name][1]})</span>
      <button data-pm-use="${idx}">Use</button>
      <button data-pm-rename="${idx}">Rename</button>
      <button data-pm-up="${idx}" ${idx === 0 ? 'disabled' : ''}>↑</button>
      <button data-pm-down="${idx}" ${idx === names.length - 1 ? 'disabled' : ''}>↓</button>
      <button data-pm-del="${idx}">Delete</button>
    </div>`).join('');
  host.querySelectorAll('button').forEach(btn => {
    btn.addEventListener('click', () => {
      const all = savedPresets();
      const map = all[strategy] || {};
      const order = Object.keys(map);
      if (btn.dataset.pmUse !== undefined) {
        const name = order[Number(btn.dataset.pmUse)];
        refreshMineOption('mine:' + name);
        $('preset').value = 'mine:' + name;
        applyPreset(); render();
        $('presetModal').style.display = 'none';
        return;
      }
      if (btn.dataset.pmRename !== undefined) {
        const oldName = order[Number(btn.dataset.pmRename)];
        let newName = oldName;
        try { newName = (window.prompt('New preset name', oldName) || '').trim(); } catch (e) { newName = oldName; }
        if (!newName || newName === oldName) return;
        const rebuilt = {};
        order.forEach(k => { rebuilt[k === oldName ? newName : k] = map[k]; });
        all[strategy] = rebuilt;
      } else if (btn.dataset.pmDel !== undefined) {
        const name = order[Number(btn.dataset.pmDel)];
        delete map[name];
        if (!Object.keys(map).length) delete all[strategy];
      } else if (btn.dataset.pmUp !== undefined || btn.dataset.pmDown !== undefined) {
        const delta = btn.dataset.pmUp !== undefined ? -1 : 1;
        const idx = Number(btn.dataset.pmUp !== undefined ? btn.dataset.pmUp : btn.dataset.pmDown);
        const target = idx + delta;
        if (target < 0 || target >= order.length) return;
        const swapped = [...order];
        [swapped[idx], swapped[target]] = [swapped[target], swapped[idx]];
        const rebuilt = {};
        swapped.forEach(k => { rebuilt[k] = map[k]; });
        all[strategy] = rebuilt;
      }
      try { localStorage.setItem(PRESET_KEY, JSON.stringify(all)); } catch (e) {}
      refreshMineOption();
      renderPresetManager();
    });
  });
}
$('managePresets').addEventListener('click', openPresetManager);
$('pmClose').addEventListener('click', () => { $('presetModal').style.display = 'none'; });
$('presetModal').addEventListener('click', (ev) => { if (ev.target === $('presetModal')) $('presetModal').style.display = 'none'; });
$('exportPresets').addEventListener('click', () => {
  const payload = { tool: 'minibt desk Browser Playground presets', version: 1,
                    presets: savedPresets() };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'minibt-presets.json';
  document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
});
$('presetFile').addEventListener('change', (ev) => {
  const file = ev.target.files && ev.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const data = JSON.parse(reader.result);
      const incoming = (data && typeof data === 'object' && data.presets) ? data.presets : data;
      if (!incoming || typeof incoming !== 'object') throw new Error('invalid presets JSON');
      const merged = savedPresets();
      Object.keys(incoming).forEach(stratKey => {
        const entry = incoming[stratKey];
        if (!entry || typeof entry !== 'object' || Array.isArray(entry)) return;
        Object.keys(entry).forEach(pname => {
          const pair = entry[pname];
          if (Array.isArray(pair) && pair.length === 2 && pair.every(v => Number.isFinite(Number(v)))) {
            merged[stratKey] = merged[stratKey] || {};
            merged[stratKey][pname] = [Number(pair[0]), Number(pair[1])];
          }
        });
      });
      try { localStorage.setItem(PRESET_KEY, JSON.stringify(merged)); } catch (e) {}
      refreshMineOption();
      $('range').textContent = 'presets imported';
      setTimeout(render, 1200);
    } catch (err) { alert('Preset JSON import failed: ' + err.message); }
  };
  reader.readAsText(file);
});
$('clearPreset').addEventListener('click', () => {
  try { localStorage.removeItem(PRESET_KEY); } catch (e) {}
  refreshMineOption('default');
  if ($('strategy').value === 'buyhold') { $('preset').value = ''; }
  else { $('preset').value = 'default'; applyPreset(); }
  render();
  $('range').textContent = 'saved presets cleared';
  setTimeout(render, 1200);
});
$('strategy').addEventListener('change', () => {
  $('sweepCard').style.display = 'none';
  const strategy = $('strategy').value;
  refreshMineOption('default');
  if (strategy === 'buyhold') { $('preset').value = ''; }
  else if (!$('preset').value || $('preset').value.startsWith('mine:')) { $('preset').value = 'default'; }
  if ($('preset').value) applyPreset();
  render();
});
$('showRsi').addEventListener('change', render);
$('showMacd').addEventListener('change', render);
$('run').addEventListener('click', render);
$('csvFile').addEventListener('change', (ev) => {
  const file = ev.target.files && ev.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const rows = parseCsv(reader.result);
      DATA.custom = rows;
      let opt = [...sel.options].find(o => o.value === 'custom');
      if (!opt) { opt = document.createElement('option'); opt.value = 'custom'; sel.appendChild(opt); }
      opt.textContent = `My CSV: ${file.name} (${rows.length} bars, local only)`;
      sel.value = 'custom';
      $('sweepCard').style.display = 'none';
      render();
    } catch (err) { alert('CSV parse failed: ' + err.message + '\nRequired header: datetime, open, high, low, close, volume'); }
  };
  reader.readAsText(file);
});
$('optimize').addEventListener('click', () => {
  const rows = DATA[sel.value];
  if (!rows) return;
  const strategy = $('strategy').value;
  if (strategy === 'buyhold') return;
  const isBreak = strategy === 'breakout';
  const isRsi = strategy === 'rsi';
  const results = [];
  const fastRange = isRsi ? [5, 30] : [2, 30];
  for (let fast = fastRange[0]; fast <= fastRange[1]; fast++) {
    for (let slow = (isRsi ? 10 : fast + 1); slow <= (isRsi ? 45 : 60); slow++) {
      const r = backtest(rows, fast, slow, strategy);
      if (r.trades < 1) continue;
      results.push({ fast, slow, ret: r.totalReturn, dd: r.maxDD, trades: r.trades, win: r.winRate });
    }
  }
  results.sort((a, b) => b.ret - a.ret);
  const top = results.slice(0, 5);
  if (!top.length) { alert('No combination produced a closed trade; increase data length.'); return; }
  $('sweep').innerHTML = '<table><thead><tr><th>' + (isRsi ? 'Period' : (isBreak ? 'Entry' : 'Fast')) + '</th><th>' + (isRsi ? 'OS threshold' : (isBreak ? 'Exit' : 'Slow')) + '</th><th>Total return</th><th>Max DD</th><th>Trades</th><th>Win rate</th></tr></thead><tbody>'
    + top.map(r => `<tr><td>${r.fast}</td><td>${r.slow}</td><td style="color:${r.ret>=0?'#26a69a':'#ef5350'}">${pctOf(r.ret)}</td><td>${pctOf(r.dd)}</td><td>${r.trades}</td><td>${pctOf(r.win)}</td></tr>`).join('')
    + '</tbody></table><p class="mono" style="margin-top:6px">In-sample sweep over ' + (isRsi ? 'RSI period 5–30 / OS threshold 10–45' : (isBreak ? 'entry 2–30 / exit entry+1–60' : 'fast 2–30 / slow fast+1–60')) + '; applying best combination. Beware overfitting.</p>';
  $('sweepCard').style.display = 'block';
  $('ma1').value = top[0].fast; $('ma2').value = top[0].slow;
  render();
});
$('download').addEventListener('click', () => {
  if (!STATE) return;
  const { rows, res, fastN, slowN, strategy, label, key } = STATE;
  const stratName = strategy === 'breakout' ? 'Donchian breakout (long-only)' : (strategy === 'buyhold' ? 'Buy & hold (benchmark)' : (strategy === 'rsi' ? 'RSI mean reversion (long-only)' : 'MA Crossover (long-only)'));
  const stratDesc = strategy === 'breakout'
    ? `Strategy: entry lookback ${fastN} / exit lookback ${slowN}, long-only`
    : (strategy === 'buyhold'
      ? 'Strategy: buy & hold benchmark (no parameters)'
      : (strategy === 'rsi'
        ? `Strategy: RSI(${fastN}) mean reversion, OS ${slowN} / OB ${100 - slowN}, long-only`
        : `Strategy: fast MA ${fastN} / slow MA ${slowN}, long-only`));
  const isSynthetic = key !== 'custom';
  const tradeRows = (res.tradeList || []).filter(t => t.exit).map(t =>
    `<tr><td>${t.entry}</td><td>${t.entryPx.toFixed(2)}</td><td>${t.exit}</td><td>${t.exitPx.toFixed(2)}</td><td style="color:${t.pnl>=0?'#26a69a':'#ef5350'}">${(t.pnl*100).toFixed(2)}%</td></tr>`).join('');
  const html = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>minibt desk — Backtest Report</title>
<style>body{margin:0;background:#0f1115;color:#e6e9ef;font:14px/1.6 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif}.wrap{max-width:1060px;margin:0 auto;padding:24px 22px 50px}h1{font-size:21px;margin:0 0 6px}h2{font-size:15px;margin:22px 0 8px}.tag,.meta{color:#9aa4b2;font-size:12.5px}.meta{display:flex;flex-wrap:wrap;gap:14px;margin-top:8px}.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:16px 0}.kpi{background:#161a22;border:1px solid #262c38;border-radius:8px;padding:10px 12px}.kpi .k{color:#9aa4b2;font-size:11.5px}.kpi .v{font-size:19px;font-weight:600}.cards{display:grid;grid-template-columns:1fr 1fr;gap:12px}.card{background:#161a22;border:1px solid #262c38;border-radius:8px;padding:10px}img{max-width:100%;border-radius:6px}table{border-collapse:collapse;width:100%;font-size:12.5px}th,td{border-bottom:1px solid #262c38;padding:5px 7px;text-align:left}th{color:#9aa4b2;font-weight:500}pre{background:#141923;border:1px solid #262c38;border-radius:8px;padding:12px;overflow:auto;font-size:12.5px}.note{color:#9aa4b2;font-size:12px;border-left:3px solid #f5a623;background:#141a24;padding:6px 10px;margin-top:14px}a{color:#6cb6ff}</style></head><body><div class="wrap">
<h1>Backtest Report — ${stratName}</h1>
<div class="tag">Generated locally from the minibt desk Browser Playground prototype</div>
<div class="meta"><span>${stratDesc}</span><span>Dataset: ${label}</span><span>Range: ${rows[0].t} → ${rows[rows.length-1].t} (${rows.length} bars)</span><span>Initial capital: 100,000</span></div>
<div class="kpis"><div class="kpi"><div class="k">Total return</div><div class="v" style="color:${res.totalReturn>=0?'#26a69a':'#ef5350'}">${pctOf(res.totalReturn)}</div></div><div class="kpi"><div class="k">Max drawdown</div><div class="v" style="color:#ef5350">${pctOf(res.maxDD)}</div></div><div class="kpi"><div class="k">Closed trades</div><div class="v">${res.trades}</div></div><div class="kpi"><div class="k">Win rate</div><div class="v">${pctOf(res.winRate)}</div></div></div>
<div class="cards"><div class="card"><h2>Price chart</h2><img src="${$('price').toDataURL('image/png')}" alt="price chart"></div><div class="card"><h2>Equity curve</h2><img src="${$('equity').toDataURL('image/png')}" alt="equity curve"></div></div>
<h2>Trade list</h2><table><thead><tr><th>Entry</th><th>Entry px</th><th>Exit</th><th>Exit px</th><th>Return</th></tr></thead><tbody>${tradeRows || '<tr><td colspan="5">No closed trades</td></tr>'}</tbody></table>
<h2>Reproduce with minibt desk</h2><pre><code>pip install minibt
# Use sample_${key === 'btc' ? 'btc' : key === 'eth' ? 'eth' : key === 'spy' ? 'spy' : 'your_dataset'}_daily in LocalDatas (or your own CSV) and run Bt(...).run(isplot=False)
# with the same strategy: ${stratName} (params ${fastN}/${slowN})</code></pre>
<p class="note">${isSynthetic ? 'Dataset is synthetic demo data bundled with minibt — not real market data.' : 'Dataset was loaded locally from a user CSV; this report was generated in your browser and no data was uploaded.'} No fees/slippage; long-only illustration. Backtests are historical simulations and do not guarantee future results — not financial advice.</p>
<p class="tag">minibt desk — local-first quant workbench · shareable report prototype (G8) · <a href="https://github.com/MiniBtMaster/minibt">GitHub</a></p>
</div></body></html>`;
  const blob = new Blob([html], { type: 'text/html' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `minibt-report-${key}-${fastN}-${slowN}.html`;
  document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
});
function exportConfig() {
  if (!STATE) return null;
  const { rows, res, fastN, slowN, strategy, label, key } = STATE;
  return {
    tool: 'minibt desk Browser Playground (local static prototype)',
    version: '1.4.0',
    generated: new Date().toISOString(),
    dataset: key,
    dataset_label: label,
    bars: rows.length,
    data_range: [rows[0].t, rows[rows.length - 1].t],
    strategy,
    params: { fast: fastN, slow: slowN },
    indicators: { rsi: STATE.rsi, macd: STATE.macd },
    presets: savedPresets(),
    metrics: {
      total_return: res.totalReturn,
      max_drawdown: res.maxDD,
      closed_trades: res.trades,
      win_rate: res.winRate
    },
    caveats: [
      'Client-side illustrative backtest; no fees/slippage/position sizing.',
      'Synthetic demo data unless dataset is custom; not financial advice.'
    ],
    reproduce: 'Use the same synthetic CSV or your own CSV in minibt desk; strategy params as above.'
  };
}
$('downloadCfg').addEventListener('click', () => {
  const cfg = exportConfig();
  if (!cfg) return;
  const blob = new Blob([JSON.stringify(cfg, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `minibt-config-${cfg.dataset}-${cfg.strategy}-${cfg.params.fast}-${cfg.params.slow}.json`;
  document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
});
const LANG_KEY = 'minibt-playground-lang';
function currentLang() {
  try {
    const v = localStorage.getItem(LANG_KEY);
    if (v === 'en' || v === 'zh') return v;
  } catch (e) {}
  return ((navigator.language || 'en').toLowerCase().startsWith('zh')) ? 'zh' : 'en';
}
const SHARE_I18N = {
  en: { empty: 'paste a share link or #hash first', badJson: 'invalid share link: not valid JSON/hash',
        badObj: 'invalid share link: expected JSON object', badDataset: 'unknown dataset: ',
        badStrategy: 'unknown strategy: ', badFast: 'invalid fast/period parameter',
        badSlow: 'invalid slow/threshold parameter', clipboardNA: 'clipboard read not available — paste manually into the box',
        clipboardEmpty: 'clipboard is empty', clipboardDenied: 'clipboard permission denied — paste manually into the box',
        linkCopied: '✓ link copied', hashOnly: 'hash updated — copy URL from address bar',
        loadOk: '✓ view loaded from link', configCopied: '✓ config JSON copied',
        configPrompt: 'config JSON shown in prompt', errorCopied: '✓ error copied',
        presetSaved: 'preset saved' },
  zh: { empty: '请先粘贴分享链接或 #hash', badJson: '分享链接无效：不是合法 JSON/hash',
        badObj: '分享链接无效：需要 JSON 对象', badDataset: '未知数据集：',
        badStrategy: '未知策略：', badFast: 'fast/周期参数无效',
        badSlow: 'slow/阈值参数无效', clipboardNA: '无法读取剪贴板，请手动粘贴到输入框',
        clipboardEmpty: '剪贴板为空', clipboardDenied: '剪贴板权限被拒绝，请手动粘贴到输入框',
        linkCopied: '✓ 已复制链接', hashOnly: 'hash 已更新——请从地址栏复制 URL',
        loadOk: '✓ 已从链接加载视图', configCopied: '✓ 已复制配置 JSON',
        configPrompt: '配置 JSON 已在弹窗中显示', errorCopied: '✓ 已复制错误信息',
        presetSaved: '预设已保存' }
};
const T = (key) => { const lang = currentLang(); return (SHARE_I18N[lang] && SHARE_I18N[lang][key]) || SHARE_I18N.en[key] || key; };
const langSel = $('lang');
try {
  const savedLang = localStorage.getItem(LANG_KEY);
  langSel.value = (savedLang === 'en' || savedLang === 'zh') ? savedLang : 'auto';
} catch (e) {}
langSel.addEventListener('change', () => {
  try {
    if (langSel.value === 'auto') localStorage.removeItem(LANG_KEY);
    else localStorage.setItem(LANG_KEY, langSel.value);
  } catch (e) {}
});
function shareError(msg) {
  const status = $('shareStatus');
  status.textContent = '✗ ' + msg;
  status.style.color = '#ef5350';
  status.style.border = '1px solid #ef5350';
  status.style.borderRadius = '6px';
  status.style.padding = '3px 6px';
  status.style.background = 'rgba(239,83,80,.12)';
  status.title = msg;
  $('shareInput').style.borderColor = '#ef5350';
  $('copyShareError').style.display = '';
  $('retryShare').style.display = '';
  try { $('shareInput').focus(); } catch (e) {}
}
$('pasteShare').addEventListener('click', () => {
  if (!navigator.clipboard || !navigator.clipboard.readText) {
    shareError(T('clipboardNA'));
    return;
  }
  navigator.clipboard.readText().then(text => {
    if (!text) { shareError(T('clipboardEmpty')); return; }
    $('shareInput').value = text;
    $('loadShare').click();
  }).catch(() => {
    shareError(T('clipboardDenied'));
  });
});
$('loadShare').addEventListener('click', () => {
  let raw = ($('shareInput').value || '').trim();
  if (!raw) { shareError(T('empty')); return; }
  const idx = raw.indexOf('#');
  let hashPart = idx >= 0 ? raw.slice(idx + 1) : (raw.startsWith('{') ? raw : raw);
  let payload;
  try {
    const decoded = decodeURIComponent(hashPart);
    payload = JSON.parse(decoded);
  } catch (e) {
    shareError(T('badJson'));
    return;
  }
  if (!payload || typeof payload !== 'object') { shareError(T('badObj')); return; }
  if (payload.d && !DATA[payload.d]) { shareError(T('badDataset') + payload.d); return; }
  if (payload.s && !['ma','breakout','buyhold','rsi'].includes(payload.s)) {
    shareError(T('badStrategy') + payload.s); return;
  }
  const f = parseInt(payload.f, 10), l = parseInt(payload.l, 10);
  if (payload.f !== undefined && !(f >= 2)) { shareError(T('badFast')); return; }
  if (payload.l !== undefined && !(l >= 2)) { shareError(T('badSlow')); return; }
  location.hash = '#' + encodeURIComponent(JSON.stringify(payload));
  applyHashConfig();
  refreshMineOption();
  render();
  $('shareInput').value = '';
  const status = $('shareStatus');
  status.textContent = '✓ view loaded from link';
  status.style.color = '#26a69a';
  status.style.border = '';
  status.style.padding = '';
  status.style.background = '';
  status.title = '';
  $('shareInput').style.borderColor = '';
  $('copyShareError').style.display = 'none';
  $('retryShare').style.display = 'none';
  setTimeout(() => { status.textContent = ''; }, 3000);
});
$('retryShare').addEventListener('click', () => { $('loadShare').click(); });
$('copyShareError').addEventListener('click', () => {
  const status = $('shareStatus');
  const text = status.textContent;
  const originalColor = status.style.color;
  const done = () => {
    status.textContent = T('errorCopied');
    status.style.color = '#26a69a';
    setTimeout(() => {
      status.textContent = text;
      status.style.color = originalColor || '#ef5350';
    }, 1500);
  };
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(() => { window.prompt('Copy error:', text); done(); });
    } else { window.prompt('Copy error:', text); done(); }
  } catch (e) { window.prompt('Copy error:', text); done(); }
});
$('shareLink').addEventListener('click', () => {
  render();
  const url = location.href;
  const status = $('shareStatus');
  const done = (copied) => {
    status.textContent = copied ? T('linkCopied') : T('hashOnly');
    status.style.color = copied ? '#26a69a' : '#f5a623';
    setTimeout(() => { status.textContent = ''; }, 3000);
  };
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(() => done(true)).catch(() => { window.prompt('Copy share link:', url); done(false); });
    } else { window.prompt('Copy share link:', url); done(false); }
  } catch (e) { window.prompt('Copy share link:', url); done(false); }
});
function applyHashConfig() {
  try {
    const raw = decodeURIComponent((location.hash || '').replace(/^#/, ''));
    if (!raw) return;
    const cfg = JSON.parse(raw);
    if (!cfg || typeof cfg !== 'object') return;
    if (cfg.d && DATA[cfg.d]) sel.value = cfg.d;
    if (cfg.s === 'breakout' || cfg.s === 'buyhold' || cfg.s === 'rsi' || cfg.s === 'ma') $('strategy').value = cfg.s;
    const f = parseInt(cfg.f, 10), l = parseInt(cfg.l, 10);
    if (f >= 2) $('ma1').value = f;
    if (cfg.s === 'rsi' ? (l >= 5 && l <= 45) : (l > f)) $('ma2').value = l;
    if (cfg.r !== undefined) $('showRsi').checked = !!cfg.r;
    if (cfg.m !== undefined) $('showMacd').checked = !!cfg.m;
    refreshMineOption();
    if (cfg.p && [...$('preset').options].some(o => o.value === cfg.p)) {
      $('preset').value = cfg.p;
    }
  } catch (e) {}
}
$('copyCfg').addEventListener('click', () => {
  const cfg = exportConfig();
  if (!cfg) return;
  const text = JSON.stringify(cfg, null, 2);
  const status = $('shareStatus');
  const done = (copied) => {
    status.textContent = copied ? T('configCopied') : T('configPrompt');
    status.style.color = copied ? '#26a69a' : '#f5a623';
    setTimeout(() => { status.textContent = ''; }, 2500);
  };
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(() => done(true)).catch(() => { window.prompt('Config JSON:', text); done(false); });
    } else { window.prompt('Config JSON:', text); done(false); }
  } catch (e) { window.prompt('Config JSON:', text); done(false); }
});
$('cfgFile').addEventListener('change', (ev) => {
  const file = ev.target.files && ev.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const cfg = JSON.parse(reader.result);
      if (!cfg || typeof cfg !== 'object') throw new Error('invalid JSON object');
      const strat = (cfg.strategy === 'breakout' || cfg.strategy === 'buyhold' || cfg.strategy === 'rsi') ? cfg.strategy : 'ma';
      const fast = parseInt((cfg.params || {}).fast, 10);
      const slow = parseInt((cfg.params || {}).slow, 10);
      if (strat === 'rsi') { if (!(fast >= 2 && fast <= 60) || !(slow >= 5 && slow <= 45)) throw new Error('invalid RSI params: period 2-60 / threshold 5-45'); }
      else if (!(fast >= 2) || !(slow > fast)) throw new Error('invalid params.fast / params.slow');
      if (cfg.dataset && DATA[cfg.dataset]) {
        sel.value = cfg.dataset;
      } else if (cfg.dataset && cfg.dataset !== 'custom') {
        throw new Error('unknown dataset key: ' + cfg.dataset);
      }
      $('strategy').value = strat;
      $('ma1').value = fast;
      $('ma2').value = slow;
      if (cfg.indicators) {
        $('showRsi').checked = cfg.indicators.rsi !== false;
        $('showMacd').checked = cfg.indicators.macd !== false;
      }
      if (cfg.presets && typeof cfg.presets === 'object') {
        const merged = savedPresets();
        Object.keys(cfg.presets).forEach(stratKey => {
          const entry = cfg.presets[stratKey];
          if (!entry || typeof entry !== 'object' || Array.isArray(entry)) return;
          Object.keys(entry).forEach(pname => {
            const pair = entry[pname];
            if (Array.isArray(pair) && pair.length === 2 && pair.every(v => Number.isFinite(Number(v)))) {
              merged[stratKey] = merged[stratKey] || {};
              merged[stratKey][pname] = [Number(pair[0]), Number(pair[1])];
            }
          });
        });
        try { localStorage.setItem(PRESET_KEY, JSON.stringify(merged)); } catch (e) {}
        refreshMineOption();
      }
      $('sweepCard').style.display = 'none';
      render();
    } catch (err) { alert('Config JSON load failed: ' + err.message); }
  };
  reader.readAsText(file);
});
applyHashConfig();
refreshMineOption();
render();
</script></body></html>
"""


def main() -> int:
    data = {}
    labels = []
    for key, filename, label in SERIES:
        data[key] = load_csv(filename)
        labels.append([key, label])
    html = TEMPLATE.replace("__DATA__", json.dumps(data, separators=(",", ":")))
    html = html.replace("__LABELS__", json.dumps(labels))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(html)
    print(f"wrote {os.path.relpath(OUT, PKG)} ({os.path.getsize(OUT)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
