"""Batch-generate static reports from a folder of Playground config JSON files.

Each ``*.json`` file in ``--config-dir`` is passed to
``scripts/build_report_prototype.py --config`` and written to
``--out-dir/<stem>.html``.

Usage (from the repository root)::

    python scripts/build_reports_batch.py --config-dir my-configs --out-dir reports
"""
from __future__ import annotations

import argparse
import csv
import html
import os
import json
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SINGLE = os.path.join(HERE, "build_report_prototype.py")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-dir", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--csv", default=None,
                        help="optional local CSV passed to every report")
    args = parser.parse_args()
    config_dir = os.path.abspath(args.config_dir)
    out_dir = os.path.abspath(args.out_dir)
    if not os.path.isdir(config_dir):
        raise SystemExit(f"config dir not found: {config_dir}")
    files = sorted(name for name in os.listdir(config_dir)
                   if name.lower().endswith(".json"))
    if not files:
        raise SystemExit(f"no .json config files in {config_dir}")
    os.makedirs(out_dir, exist_ok=True)
    done = 0
    errors = []
    for name in files:
        src = os.path.join(config_dir, name)
        out = os.path.join(out_dir, os.path.splitext(name)[0] + ".html")
        meta_out = os.path.join(out_dir, os.path.splitext(name)[0] + ".meta.json")
        cmd = [sys.executable, SINGLE, "--config", src, "--out", out,
               "--meta-out", meta_out]
        if args.csv:
            cmd += ["--csv", args.csv]
        result = subprocess.run(cmd, capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        if result.returncode == 0:
            done += 1
            print(f"[ok] {name} -> {os.path.relpath(out, os.getcwd())}")
        else:
            errors.append((name, result.stdout + result.stderr))
            print(f"[fail] {name}: {result.stdout.strip()} {result.stderr.strip()}")
    index_rows = []
    summary_rows = []
    for name in files:
        stem = os.path.splitext(name)[0]
        out = os.path.join(out_dir, stem + ".html")
        if not os.path.isfile(out):
            continue
        try:
            with open(os.path.join(config_dir, name), encoding="utf-8") as fh:
                cfg = json.load(fh)
        except Exception:  # noqa: BLE001
            cfg = {}
        params = cfg.get("params") or {}
        meta = {}
        meta_path = os.path.join(out_dir, stem + ".meta.json")
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, encoding="utf-8") as fh:
                    meta = json.load(fh)
            except Exception:  # noqa: BLE001
                meta = {}
        m = meta.get("metrics") or {}
        pct = lambda v: (f"{float(v) * 100:.2f}%" if isinstance(v, (int, float)) else "—")  # noqa: E731
        summary_rows.append({
            "report": stem + ".html",
            "dataset": meta.get("dataset", cfg.get("dataset", "btc")),
            "strategy": meta.get("strategy", cfg.get("strategy", "ma")),
            "fast": params.get("fast", ""), "slow": params.get("slow", ""),
            "total_return": m.get("total_return", ""),
            "max_drawdown": m.get("max_drawdown", ""),
            "closed_trades": m.get("closed_trades", ""),
            "win_rate": m.get("win_rate", ""),
        })
        ret_value = float(m["total_return"]) if isinstance(m.get("total_return"), (int, float)) else 0.0
        dd_value = float(m["max_drawdown"]) if isinstance(m.get("max_drawdown"), (int, float)) else 0.0
        trades_value = m.get("closed_trades", 0) if isinstance(m.get("closed_trades"), (int, float)) else 0
        win_value = float(m["win_rate"]) if isinstance(m.get("win_rate"), (int, float)) else 0.0
        spark = meta.get("equity_spark") or []
        spark_svg = "—"
        if len(spark) >= 2:
            lo, hi = min(spark), max(spark)
            span = (hi - lo) or 1.0
            pts = " ".join(
                f"{i * 70 / (len(spark) - 1):.1f},{22 - (v - lo) / span * 20:.1f}"
                for i, v in enumerate(spark))
            color = "#26a69a" if spark[-1] >= spark[0] else "#ef5350"
            spark_svg = (f'<svg width="76" height="26" viewBox="0 0 76 26">'
                         f'<polyline fill="none" stroke="{color}" stroke-width="1.5" '
                         f'points="{pts}"/></svg>')
        row_strategy = str(meta.get("strategy", cfg.get("strategy", "ma")))
        row_dataset = str(meta.get("dataset", cfg.get("dataset", "btc")))
        cell_report = (f'<a href="{stem}.html" title="Open report">{spark_svg}</a>'
                       if spark_svg != "—" else "—")
        index_rows.append(
            f'<tr data-strategy="{html.escape(row_strategy)}" data-dataset="{html.escape(row_dataset)}" '
            f'data-ret="{ret_value*100:.4f}" data-dd="{dd_value*100:.4f}" '
            f'data-date="{html.escape(str(meta.get("generated", "")))}">'
            f'<td><a href="{stem}.html">{stem}.html</a></td>'
            f'<td>{meta.get("dataset", cfg.get("dataset", "btc"))}</td>'
            f'<td>{meta.get("strategy_name", cfg.get("strategy", "ma"))}</td>'
            f'<td>{params.get("fast", "")}/{params.get("slow", "")}</td>'
            f'<td data-sort="{ret_value:.6f}" style="color:{"#26a69a" if ret_value >= 0 else "#ef5350"}">'
            f'{pct(m.get("total_return"))} <span class="bar"><i style="width:{min(100, abs(ret_value) * 100):.1f}%;'
            f'background:{"#26a69a" if ret_value >= 0 else "#ef5350"}"></i></span></td>'
            f'<td data-sort="{dd_value:.6f}">{pct(m.get("max_drawdown"))}</td>'
            f'<td data-sort="{trades_value}">{m.get("closed_trades", "—")}</td>'
            f'<td data-sort="{win_value:.6f}">{pct(m.get("win_rate"))}</td>'
            f'<td>{cell_report}</td></tr>')
    if summary_rows:
        with open(os.path.join(out_dir, "summary.csv"), "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(summary_rows[0].keys()))
            writer.writeheader()
            writer.writerows(summary_rows)
    strategies = sorted({row["strategy"] for row in summary_rows})
    datasets = sorted({row["dataset"] for row in summary_rows})
    groups = {}
    for row in summary_rows:
        strat = row["strategy"]
        ret = row["total_return"]
        groups.setdefault(strat, []).append(float(ret) if isinstance(ret, (int, float)) else 0.0)
    groups_ds = {}
    for row in summary_rows:
        ds = row["dataset"]
        ret = row["total_return"]
        groups_ds.setdefault(ds, []).append(float(ret) if isinstance(ret, (int, float)) else 0.0)
    group_ds_rows = "".join(
        f'<tr><td>{html.escape(ds)}</td><td>{len(vals)}</td>'
        f'<td style="color:{"#26a69a" if sum(vals)/len(vals) >= 0 else "#ef5350"}">'
        f'{sum(vals)/len(vals)*100:+.2f}%</td>'
        f'<td>{max(vals)*100:+.2f}%</td></tr>'
        for ds, vals in sorted(groups_ds.items()))
    group_rows = "".join(
        f'<tr><td>{html.escape(strat)}</td><td>{len(vals)}</td>'
        f'<td style="color:{"#26a69a" if sum(vals)/len(vals) >= 0 else "#ef5350"}">'
        f'{sum(vals)/len(vals)*100:+.2f}%</td>'
        f'<td>{max(vals)*100:+.2f}%</td></tr>'
        for strat, vals in sorted(groups.items()))
    opt_strategy = "".join(f'<option value="{html.escape(x)}">{html.escape(x)}</option>' for x in strategies)
    opt_dataset = "".join(f'<option value="{html.escape(x)}">{html.escape(x)}</option>' for x in datasets)
    index_html = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<title>minibt desk — batch reports</title><style>'
        'body{margin:0;background:#0f1115;color:#e6e9ef;font:14px/1.6 '
        '-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif}'
        '.wrap{max-width:900px;margin:0 auto;padding:24px 22px}'
        'h1{font-size:20px}a{color:#6cb6ff}table{border-collapse:collapse;width:100%;margin-top:14px}'
        'th,td{border-bottom:1px solid #262c38;padding:7px 8px;text-align:left;font-size:13px}'
        'th{color:#9aa4b2;font-weight:500}'
        '.bar{display:inline-block;width:56px;height:6px;background:#222936;border-radius:3px;'
        'vertical-align:middle;overflow:hidden}.bar i{display:block;height:100%}'
        '</style></head><body><div class="wrap">'
        '<h1>minibt desk — batch backtest reports</h1>'
        '<p style="color:#9aa4b2;font-size:12.5px">Generated by '
        '<code>scripts/build_reports_batch.py</code>. Synthetic/illustrative '
        'reports — not financial advice. Click numeric headers to sort. '
        '<a href="summary.csv">Download summary.csv</a></p>'
        '<p style="color:#9aa4b2;font-size:12.5px">Filter: Strategy '
        '<select id="fStrategy" onchange="filterRows()"><option value="">All</option>'
        + opt_strategy +
        '</select> Dataset <select id="fDataset" onchange="filterRows()"><option value="">All</option>'
        + opt_dataset +
        '</select> Return ≥% <input id="fRetMin" type="number" step="0.1" style="width:64px;background:#161a22;color:#e6e9ef;border:1px solid #262c38;border-radius:4px;padding:3px 5px" oninput="filterRows()">'
        ' ≤% <input id="fRetMax" type="number" step="0.1" style="width:64px;background:#161a22;color:#e6e9ef;border:1px solid #262c38;border-radius:4px;padding:3px 5px" oninput="filterRows()">'
        ' Max DD ≤% <input id="fDdMax" type="number" step="0.1" style="width:64px;background:#161a22;color:#e6e9ef;border:1px solid #262c38;border-radius:4px;padding:3px 5px" oninput="filterRows()">'
        ' Search <input id="fSearch" type="text" placeholder="file / strategy / dataset" style="width:150px;background:#161a22;color:#e6e9ef;border:1px solid #262c38;border-radius:4px;padding:3px 5px" oninput="filterRows()">'
        ' Date <input id="fDateFrom" type="date" style="background:#161a22;color:#e6e9ef;border:1px solid #262c38;border-radius:4px;padding:2px 4px" onchange="filterRows()">'
        ' – <input id="fDateTo" type="date" style="background:#161a22;color:#e6e9ef;border:1px solid #262c38;border-radius:4px;padding:2px 4px" onchange="filterRows()">'
        ' <button onclick="resetFilters()" style="background:#1f3b6d;border:1px solid #2c3a52;color:#e6e9ef;border-radius:4px;padding:3px 8px;cursor:pointer">Reset filters</button>'
        ' <button onclick="downloadFiltered()" style="background:#1f3b6d;border:1px solid #2c3a52;color:#e6e9ef;border-radius:4px;padding:3px 8px;cursor:pointer">Download filtered CSV</button>'
        ' <span id="fCount" style="color:#9aa4b2"></span> <span id="fChips" style="color:#6cb6ff"></span></p>'
        '<h2 style="font-size:15px;margin:18px 0 6px">Summary by strategy</h2>'
        '<table><thead><tr><th>Strategy</th><th>Reports</th><th>Avg total return</th>'
        '<th>Best total return</th></tr></thead><tbody>' + group_rows + '</tbody></table>'
        '<h2 style="font-size:15px;margin:18px 0 6px">Summary by dataset</h2>'
        '<table><thead><tr><th>Dataset</th><th>Reports</th><th>Avg total return</th>'
        '<th>Best total return</th></tr></thead><tbody>' + group_ds_rows + '</tbody></table>'
        '<h2 style="font-size:15px;margin:18px 0 6px">Reports</h2>'
        '<table id="tbl"><thead><tr><th onclick="sortBy(0,false)">Report</th>'
        '<th onclick="sortBy(1,false)">Dataset</th>'
        '<th onclick="sortBy(2,false)">Strategy</th>'
        '<th onclick="sortBy(3,true)">Params (fast/slow)</th>'
        '<th onclick="sortBy(4,true)">Total return</th>'
        '<th onclick="sortBy(5,true)">Max DD</th>'
        '<th onclick="sortBy(6,true)">Trades</th>'
        '<th onclick="sortBy(7,true)">Win rate</th><th>Equity</th></tr></thead><tbody>'
        + "".join(index_rows) + '</tbody></table>'
        '<script>let sortDir={};function sortBy(col,numeric){'
        'const tb=document.querySelector("#tbl tbody");const rows=[...tb.rows];'
        'sortDir[col]=!sortDir[col];const sign=sortDir[col]?1:-1;'
        'rows.sort((a,b)=>{const av=a.cells[col].dataset.sort||a.cells[col].textContent;'
        'const bv=b.cells[col].dataset.sort||b.cells[col].textContent;'
        'if(numeric){const an=parseFloat(av),bn=parseFloat(bv);'
        'return (isNaN(an)?0:an)-(isNaN(bn)?0:bn)?sign*((isNaN(an)?0:an)-(isNaN(bn)?0:bn)):0;}'
        'return sign*String(av).localeCompare(String(bv));});'
        'rows.forEach(r=>tb.appendChild(r));}'
        'function filterRows(){const s=document.getElementById("fStrategy").value;'
        'const d=document.getElementById("fDataset").value;'
        'const rmin=parseFloat(document.getElementById("fRetMin").value);'
        'const rmax=parseFloat(document.getElementById("fRetMax").value);'
        'const ddmax=parseFloat(document.getElementById("fDdMax").value);'
        'const q=(document.getElementById("fSearch").value||"").toLowerCase();'
        'const df=document.getElementById("fDateFrom").value;'
        'const dt=document.getElementById("fDateTo").value;'
        'document.querySelectorAll("#tbl tbody tr").forEach(tr=>{'
        'const ret=parseFloat(tr.dataset.ret);const dd=parseFloat(tr.dataset.dd);'
        'const date=tr.dataset.date||"";'
        'const okS=!s||tr.dataset.strategy===s;const okD=!d||tr.dataset.dataset===d;'
        'const okR=(isNaN(rmin)||ret>=rmin)&&(isNaN(rmax)||ret<=rmax);'
        'const okDD=isNaN(ddmax)||dd<=ddmax;'
        'const okQ=!q||tr.textContent.toLowerCase().includes(q);'
        'const okDF=!df||date>=df;const okDT=!dt||date<=dt;'
        'tr.style.display=(okS&&okD&&okR&&okDD&&okQ&&okDF&&okDT)?"":"none";});'
        'const rows=document.querySelectorAll("#tbl tbody tr");'
        'const visible=[...rows].filter(tr=>tr.style.display!=="none").length;'
        'const c=document.getElementById("fCount");if(c)c.textContent=visible+" / "+rows.length+" reports";'
        'const chips=[];if(s)chips.push("strategy="+s);if(d)chips.push("dataset="+d);'
        'if(!isNaN(rmin))chips.push("return>="+rmin);if(!isNaN(rmax))chips.push("return<="+rmax);'
        'if(!isNaN(ddmax))chips.push("maxDD<="+ddmax);if(q)chips.push("search="+q);'
        'if(df)chips.push("from="+df);if(dt)chips.push("to="+dt);'
        'const ch=document.getElementById("fChips");if(ch)ch.textContent=chips.length?("Filters: "+chips.join(" · ")):"";'
        'try{history.replaceState(null,"","#"+(chips.length?encodeURIComponent(JSON.stringify({s:s,d:d,rmin:document.getElementById("fRetMin").value,rmax:document.getElementById("fRetMax").value,dd:document.getElementById("fDdMax").value,q:q,df:df,dt:dt})):""));}catch(e){}}'
        'function resetFilters(){["fStrategy","fDataset","fSearch"].forEach(id=>{const el=document.getElementById(id);if(el)el.value="";});'
        '["fRetMin","fRetMax","fDdMax","fDateFrom","fDateTo"].forEach(id=>{const el=document.getElementById(id);if(el)el.value="";});filterRows();}'
        'try{const raw=decodeURIComponent((location.hash||"").replace(/^#/,""));if(raw){const h=JSON.parse(raw);'
        'if(h.s)document.getElementById("fStrategy").value=h.s;if(h.d)document.getElementById("fDataset").value=h.d;'
        'if(h.rmin)document.getElementById("fRetMin").value=h.rmin;if(h.rmax)document.getElementById("fRetMax").value=h.rmax;'
        'if(h.dd)document.getElementById("fDdMax").value=h.dd;if(h.q)document.getElementById("fSearch").value=h.q;'
        'if(h.df)document.getElementById("fDateFrom").value=h.df;if(h.dt)document.getElementById("fDateTo").value=h.dt;}}catch(e){}'
        'function downloadFiltered(){const rows=[...document.querySelectorAll("#tbl tbody tr")].filter(tr=>tr.style.display!=="none");'
        'const header=["report","dataset","strategy","fast","slow","total_return","max_drawdown","closed_trades","win_rate","equity_spark"];'
        'const lines=[header.join(",")];rows.forEach(tr=>{const cells=[...tr.cells].map(td=>td.querySelector("svg")?"sparkline":td.textContent.trim().replace(/\\s+/g," "));'
        'lines.push(cells.map(v=>"\""+String(v).replace(/"/g,"\"\"")+"\"").join(","));});'
        'const blob=new Blob([lines.join("\n")],{type:"text/csv;charset=utf-8"});const a=document.createElement("a");'
        'a.href=URL.createObjectURL(blob);a.download="summary-filtered.csv";document.body.appendChild(a);a.click();'
        'setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove();},400);}'
        'filterRows();</script>'
        '</div></body></html>\n')
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(index_html)
    print(f"generated {done}/{len(files)} reports in {out_dir} (index.html)")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
