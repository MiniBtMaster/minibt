"""Build a small static English docs site from docs/en/*.md (stdlib + markdown).

Usage (from the repository root)::

    python scripts/build_en_docs.py
    # output: docs/en/site/index.html + quickstart-*.html + global-preview.html

Requires: ``pip install markdown``. The generated site is a local preview /
deployment skeleton; GitHub remains the canonical markdown source.
"""
from __future__ import annotations

import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
EN_DIR = os.path.join(PKG, "docs", "en")
SITE_DIR = os.path.join(EN_DIR, "site")
ASSETS_DIR = os.path.join(PKG, "docs", "assets")
REPO_BLOB = "https://github.com/MiniBtMaster/minibt/blob/main/"

PAGE_ORDER = [
    ("README.md", "index.html", "Home"),
    ("quickstart-backtest.md", "quickstart-backtest.html", "Backtest (5 min)"),
    ("quickstart-csv.md", "quickstart-csv.html", "CSV data (5 min)"),
    ("quickstart-mcp.md", "quickstart-mcp.html", "MCP / Agent (5 min)"),
    ("quickstart-docker.md", "quickstart-docker.html", "Docker / headless (5 min)"),
    ("demo-60s.md", "demo-60s.html", "60s demo script"),
    ("tutorial-crypto.md", "tutorial-crypto.html", "Crypto 5 min"),
    ("tutorial-us-stocks.md", "tutorial-us-stocks.html", "US stocks 5 min"),
    ("tutorial-csv-desk.md", "tutorial-csv-desk.html", "CSV desk 5 min"),
    ("benchmark.md", "benchmark.html", "Benchmark"),
    ("compare/minibt-desk-vs-talyxterminal.md",
     "compare/minibt-desk-vs-talyxterminal.html", "vs TalyxTerminal"),
    ("compare/minibt-desk-vs-tradingview.md",
     "compare/minibt-desk-vs-tradingview.html", "vs TradingView"),
    ("compare/minibt-desk-vs-freqtrade.md",
     "compare/minibt-desk-vs-freqtrade.html", "vs Freqtrade"),
    ("compare/minibt-desk-vs-vectorbt.md",
     "compare/minibt-desk-vs-vectorbt.html", "vs vectorbt"),
    ("plugin-templates.md", "plugin-templates.html", "Plugin templates"),
    ("global-preview.md", "global-preview.html", "Global Preview notes"),
]

CSS = """
:root{--bg:#0f1115;--panel:#161a22;--text:#e6e9ef;--muted:#9aa4b2;--link:#6cb6ff;--border:#262c38}
*{box-sizing:border-box}body{margin:0;font:15px/1.65 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text)}
.wrap{display:flex;min-height:100vh;max-width:1180px;margin:0 auto}
nav{width:230px;flex:0 0 230px;padding:24px 18px;border-right:1px solid var(--border);background:var(--panel)}
nav .brand{font-weight:700;font-size:17px;margin-bottom:18px}nav a{display:block;color:var(--muted);text-decoration:none;padding:5px 0}
nav a:hover{color:var(--text)}nav a.on{color:var(--link);font-weight:600}
main{flex:1;min-width:0;padding:28px 34px 60px}
h1,h2,h3{line-height:1.3}h1{border-bottom:1px solid var(--border);padding-bottom:10px}
.toc{border:1px solid var(--border);background:var(--panel);border-radius:8px;padding:8px 12px;margin:0 0 16px}.toc summary{cursor:pointer;color:var(--link)}.toc ul{margin:8px 0 0 18px;padding:0}.toc li{margin:2px 0}mark{background:rgba(245,166,35,.25);color:#f5c542;padding:0 2px;border-radius:3px}.searchbox{width:100%;padding:6px 8px;background:#11151d;border:1px solid var(--border);border-radius:6px;color:var(--text);margin:8px 0}.search-item.sel{background:#1c2330}.search-item{cursor:pointer}.search-item{border-bottom:1px solid var(--border);padding:10px 0}.search-item h3{margin:0 0 4px;font-size:15px}.search-item p{margin:0;color:var(--muted);font-size:12.5px}
a{color:var(--link)}code{background:#1d2330;padding:1px 5px;border-radius:4px;font-size:13px}
pre{background:#141923;border:1px solid var(--border);border-radius:8px;padding:14px;overflow:auto}
pre code{background:transparent;padding:0}table{border-collapse:collapse;width:100%;margin:14px 0}
th,td{border:1px solid var(--border);padding:7px 10px;text-align:left;font-size:13.5px}th{background:#1a202b}
blockquote{border-left:3px solid var(--link);margin:14px 0;padding:4px 14px;color:var(--muted);background:#141a24}
img{max-width:100%;border-radius:8px;border:1px solid var(--border)}footer{margin-top:40px;color:var(--muted);font-size:12.5px}
@media(max-width:760px){.wrap{flex-direction:column}nav{width:auto;border-right:0;border-bottom:1px solid var(--border);display:flex;flex-wrap:wrap;gap:6px;padding:14px}nav .brand{width:100%;margin-bottom:6px}nav a{display:inline-block;padding:2px 8px;border:1px solid var(--border);border-radius:6px}nav div{width:100%}main{padding:18px 14px 40px}table{display:block;overflow-x:auto;white-space:nowrap}pre{max-width:100%}}
"""


def _page_shell(title: str, body: str, current: str, toc: str = "",
                out_name: str = "") -> str:
    depth = str(out_name or current).count("/")
    up = "../" * depth
    links = []
    for _src, out, label in PAGE_ORDER:
        cls = ' class="on"' if out == current else ""
        links.append(f'<a href="{up}{out}"{cls}>{label}</a>')
    cls = ' class="on"' if current == "search.html" else ""
    links.append(f'<a href="{up}search.html"{cls}>Search</a>')
    hero = ""
    if current == "index.html":
        hero = (f'<p><img src="{up}../../assets/desk-demo.gif" alt="minibt desk offline demo">'
                '</p>')
    nav = "\n".join(links) + (
        '<div style="margin-top:14px;padding-top:12px;border-top:1px solid #262c38;font-size:12.5px;color:#9aa4b2">Prototypes</div>'
        f'<a href="{up}../playground/index.html">Browser Playground</a>'
        f'<a href="{up}../report-example.html">Sample report</a>'
        f'<a href="{up}../lab-factor-demo.html">Lab factor demo</a>'
        f'<a href="{up}../../assets/desk-demo.gif">Demo GIF</a>'
        f'<a href="{up}../../assets/desk-demo.mp4">Demo MP4</a>')
    toc_html = (f'<details class="toc"><summary>On this page</summary>{toc}</details>'
                if toc and current != "index.html" else "")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · minibt desk</title><style>{CSS}</style></head>
<body><div class="wrap"><nav><div class="brand">minibt desk</div>{nav}</nav>
<main>{hero}{toc_html}{body}<footer>Generated from docs/en/*.md — canonical source:
<a href="{REPO_BLOB}docs/en/">GitHub</a>. Apache-2.0 licensed.</footer></main></div></body></html>
"""


def _rewrite_links(html: str, source_path: str, out_name: str = "") -> str:
    out_dir = os.path.dirname(os.path.join(SITE_DIR, out_name or "index.html"))

    def rel(target: str) -> str:
        return os.path.relpath(target, out_dir).replace(os.sep, "/")

    def repl(match: re.Match) -> str:
        attr, target = match.group(1), match.group(2)
        if target.startswith(("http://", "https://", "mailto:", "#")):
            return match.group(0)
        raw = target.split("#", 1)[0]
        anchor = target[len(raw):]
        if raw.endswith(".md"):
            resolved = os.path.normpath(os.path.join(os.path.dirname(source_path), raw))
            if resolved.startswith(EN_DIR + os.sep):
                rel_md = os.path.relpath(resolved, EN_DIR).replace(os.sep, "/")
                target_out = ("index.html" if rel_md == "README.md"
                              else rel_md[:-3] + ".html")
                return f'{attr}="{rel(os.path.join(SITE_DIR, target_out))}{anchor}"'
            rel_repo = os.path.relpath(resolved, PKG).replace(os.sep, "/")
            if rel_repo.startswith("../"):
                rel_repo = rel_repo[3:]
            return f'{attr}="{REPO_BLOB}{rel_repo}{anchor}"'
        resolved = os.path.normpath(os.path.join(os.path.dirname(source_path), raw))
        if os.path.isfile(resolved) and resolved.startswith(ASSETS_DIR):
            return f'{attr}="{rel(resolved)}{anchor}"'
        rel_repo = os.path.relpath(resolved, PKG).replace(os.sep, "/")
        if rel_repo.startswith("../"):
            rel_repo = rel_repo[3:]
        return f'{attr}="{REPO_BLOB}{rel_repo}{anchor}"'

    return re.sub(r'\b(href|src)="([^"]+)"', repl, html)


def main() -> int:
    try:
        import markdown
    except Exception:  # noqa: BLE001
        raise SystemExit("markdown is required: pip install markdown")
    os.makedirs(SITE_DIR, exist_ok=True)
    search_index = []
    for src_name, out_name, label in PAGE_ORDER:
        src = os.path.join(EN_DIR, src_name)
        with open(src, encoding="utf-8") as handle:
            text = handle.read()
        md = markdown.Markdown(
            extensions=["tables", "fenced_code", "sane_lists", "toc"])
        body = md.convert(text)
        toc = getattr(md, "toc", "")
        body = _rewrite_links(body, src, out_name)
        plain = re.sub(r"<[^>]+>", " ", body)
        plain = re.sub(r"\s+", " ", plain).strip()
        search_index.append({"title": label, "url": out_name, "text": plain[:20000]})
        html = _page_shell(label, body, out_name, toc, out_name)
        out_path = os.path.join(SITE_DIR, out_name)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(html)
        print(f"wrote {os.path.relpath(out_path, PKG)} ({os.path.getsize(out_path)} bytes)")
    search_body = (
        '<h1>Search</h1>'
        '<input id="q" class="searchbox" placeholder="Search guides, playground, reports..." autofocus>'
        '<div id="results"></div>')
    search_html = _page_shell("Search", search_body, "search.html")
    index_js = """const IDX=__IDX__;
const q=document.getElementById('q'),res=document.getElementById('results');
function esc(s){return s.replace(/[<>&]/g,c=>({'<':'&lt;','>':'&gt;','&':'&amp;'}[c]));}
function hl(text,term){const lower=text.toLowerCase();const i=lower.indexOf(term);if(i<0)return esc(text);
return esc(text.slice(0,i))+'<mark>'+esc(text.slice(i,i+term.length))+'</mark>'+esc(text.slice(i+term.length));}
function run(){const term=(q.value||'').trim().toLowerCase();
if(!term){res.innerHTML='<p style="color:#9aa4b2">Type to search '+IDX.length+' pages.</p>';return;}
const hits=[];IDX.forEach(p=>{const text=p.text;const lower=text.toLowerCase();
const i=lower.indexOf(term);if(i>=0||p.title.toLowerCase().includes(term)){
let snip=p.text;if(i>=0){const start=Math.max(0,i-60);snip=text.slice(start,i+160);}
hits.push({title:p.title,url:p.url,text:snip});}});
if(!hits.length){res.innerHTML='<p style="color:#9aa4b2">No matches. Try:</p><div class="search-item"><h3><a href="index.html">Home / Guides</a></h3><p>Quick-start guides and platform notes</p></div><div class="search-item"><h3><a href="../playground/index.html">Browser Playground</a></h3><p>MA / Donchian / RSI / buy&hold demo with synthetic data</p></div><div class="search-item"><h3><a href="global-preview.html">Global Preview notes</a></h3><p>Platform matrix and known limits</p></div>';return;}
res.innerHTML='<p style="color:#9aa4b2;font-size:12.5px">'+hits.length+' match'+(hits.length===1?'':'es')+'</p>'+
hits.map(h=>'<div class="search-item"><h3><a href="'+h.url+'">'+hl(h.title,term)+'</a></h3><p>'+hl(h.text,term)+'</p></div>').join('');}
let sel=0;function renderSel(){const items=[...res.querySelectorAll('.search-item')];items.forEach((el,i)=>el.classList.toggle('sel',i===sel));}
q.addEventListener('keydown',e=>{const items=[...res.querySelectorAll('.search-item')];if(!items.length)return;
if(e.key==='ArrowDown'){e.preventDefault();sel=(sel+1)%items.length;renderSel();}
else if(e.key==='ArrowUp'){e.preventDefault();sel=(sel-1+items.length)%items.length;renderSel();}
else if(e.key==='Enter'){e.preventDefault();const item=items[sel]||items[0];const a=item&&item.querySelector('a');if(a)location.href=a.getAttribute('href');}});
q.addEventListener('input',()=>{sel=0;run();renderSel();});
[...res.querySelectorAll('.search-item')];
const origRun=run;run();renderSel();"""
    index_js = index_js.replace("__IDX__", json.dumps(search_index, ensure_ascii=False))
    search_html = search_html.replace("</body></html>", "<script>" + index_js + "</script></body></html>")
    search_path = os.path.join(SITE_DIR, "search.html")
    with open(search_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(search_html)
    print(f"wrote {os.path.relpath(search_path, PKG)} ({os.path.getsize(search_path)} bytes)")
    llms = os.path.join(EN_DIR, "llms.txt")
    if os.path.isfile(llms):
        from shutil import copyfile
        copyfile(llms, os.path.join(SITE_DIR, "llms.txt"))
        print("wrote docs/en/site/llms.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
