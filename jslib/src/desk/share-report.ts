/**
 * Shareable static HTML report (G8).
 *
 * Self-contained, offline, no external assets — adapted from
 * `docs/en/report-example.html` / `scripts/build_report_prototype.py`.
 * Used by chart pages (screenshot + indicators + drawings) and the strategy
 * lab (backtest result metrics / equity / trades).
 */
import { getAppLanguage } from './app-language';

export interface ShareReportMetric {
    label: string;
    value: string;
    tone?: 'good' | 'bad' | '';
}

export interface ShareReportTable {
    title: string;
    columns: string[];
    rows: Array<Array<string | number>>;
    note?: string;
}

export interface ShareReportInput {
    kind?: string;
    subject?: string;
    title: string;
    subtitle?: string;
    metrics?: ShareReportMetric[];
    meta?: Array<[string, string]>;
    company?: string;
    imageDataUrl?: string;
    equity?: number[];
    drawdown?: number[];
    tables?: ShareReportTable[];
    notes?: string[];
    dataSource?: string;
    config?: Record<string, unknown>;
    language?: 'zh' | 'en';
    generatedAt?: string;
    version?: string;
}

export function escapeReportHtml(value: unknown): string {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;',
        '"': '&quot;', "'": '&#39;',
    }[ch] || ch));
}

function safeJson(value: unknown): string {
    return JSON.stringify(value ?? {}, null, 2)
        .replace(/</g, '\\u003c')
        .replace(/>/g, '\\u003e')
        .replace(/&/g, '\\u0026');
}

function fmtNumber(value: number): string {
    if (!Number.isFinite(value)) return '--';
    const abs = Math.abs(value);
    if (abs >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
    if (abs >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
    if (abs >= 1e4) return value.toLocaleString('en-US', {
        maximumFractionDigits: 0,
    });
    return value.toLocaleString('en-US', { maximumFractionDigits: 2 });
}

function svgSeries(values: number[], color: string,
                   width = 640, height = 220): string {
    const clean = (values || []).map(Number).filter(Number.isFinite);
    if (clean.length < 2) return '';
    // Downsample very long series so the HTML report stays small.
    let points = clean;
    const maxPoints = 600;
    if (points.length > maxPoints) {
        const step = (points.length - 1) / (maxPoints - 1);
        points = Array.from({ length: maxPoints },
            (_, i) => clean[Math.round(i * step)]);
    }
    const lo = Math.min(...points);
    const hi = Math.max(...points);
    const span = (hi - lo) || 1;
    const left = 54;
    const right = 14;
    const top = 12;
    const bottom = 24;
    const coords = points.map((value, index) => {
        const x = left + (width - left - right) * index
            / Math.max(1, points.length - 1);
        const y = top + (height - top - bottom) * (1 - (value - lo) / span);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(' ');
    return `<svg viewBox="0 0 ${width} ${height}" `
        + `style="width:100%;height:auto;display:block" `
        + `role="img" aria-label="series chart">`
        + `<path d="M ${coords}" fill="none" stroke="${color}" `
        + `stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>`
        + `<text x="4" y="${top + 4}" fill="#9aa4b2" font-size="11">`
        + `${escapeReportHtml(fmtNumber(hi))}</text>`
        + `<text x="4" y="${height - bottom + 4}" fill="#9aa4b2" `
        + `font-size="11">${escapeReportHtml(fmtNumber(lo))}</text>`
        + `</svg>`;
}

export function shareReportFileName(subject: string,
                                   kind = 'chart'): string {
    const cleanKind = String(kind || 'chart').toLowerCase()
        .replace(/[^a-z0-9_-]+/g, '') || 'chart';
    const cleanSubject = String(subject || 'minibt')
        .replace(/[\\/:*?"<>|\s]+/g, '-')
        .replace(/^-+|-+$/g, '')
        .slice(0, 48) || 'minibt';
    return `minibt-report-${cleanKind}-${cleanSubject}.html`;
}

export function buildShareReportHtml(input: ShareReportInput): string {
    // 未显式指定语言时跟随界面语言（Phase 2：en 界面导出的报告也是英文）
    const language = input.language
        || (getAppLanguage() === 'en' ? 'en' : 'zh');
    const lang = language === 'en' ? 'en' : 'zh';
    const zh = lang === 'zh';
    const version = String(input.version || '1.4.0');
    const generated = String(input.generatedAt
        || new Date().toISOString().replace('T', ' ').slice(0, 16));
    const title = String(input.title || (zh ? 'minibt desk 分享报告'
        : 'minibt desk share report'));
    const metrics = (input.metrics || []).filter((item) => item
        && item.label);
    const meta = (input.meta || []).filter((pair) => pair
        && pair[0] && pair[1] !== undefined && pair[1] !== '');
    const notes = (input.notes || []).filter(Boolean);
    const tables = (input.tables || []).filter((table) => table
        && table.columns?.length);
    const image = String(input.imageDataUrl || '');
    const equitySvg = svgSeries(input.equity || [], '#4f8cff');
    const drawdownSvg = svgSeries(input.drawdown || [], '#ef5350');
    const reproduce = `pip install minibt\nminibt desk --offline\n`
        + `# ${zh ? '打开对应图表 / 回测，或参考 docs/en/quickstart-backtest.md'
            : 'Open the chart / backtest, or see docs/en/quickstart-backtest.md'}`;
    const subject = String(input.subject || '').trim();
    const subtitle = String(input.subtitle || '').trim();

    const metaHtml = meta.map(([key, value]) => (
        `<span>${escapeReportHtml(key)}: <code>`
        + `${escapeReportHtml(value)}</code></span>`
    )).join('');
    const metricsHtml = metrics.length
        ? `<div class="kpis">${metrics.slice(0, 8).map((metric) => {
            const tone = metric.tone === 'good' ? 'up'
                : (metric.tone === 'bad' ? 'down' : '');
            return `<div class="kpi"><div class="k">`
                + `${escapeReportHtml(metric.label)}</div>`
                + `<div class="v ${tone}">${escapeReportHtml(metric.value)}</div>`
                + `</div>`;
        }).join('')}</div>`
        : '';
    const imageHtml = image.startsWith('data:image/')
        ? `<h2>${zh ? '图表快照' : 'Chart snapshot'}</h2>`
            + `<div class="card"><img src="${escapeReportHtml(image)}" `
            + `alt="chart snapshot" style="width:100%;height:auto;display:block;`
            + `border-radius:4px"></div>`
        : '';
    const chartsHtml = (equitySvg || drawdownSvg)
        ? `<h2>${zh ? '曲线' : 'Curves'}</h2><div class="cards">`
            + (equitySvg ? `<div class="card"><h3>`
                + `${zh ? '权益曲线' : 'Equity curve'}</h3>${equitySvg}</div>` : '')
            + (drawdownSvg ? `<div class="card"><h3>`
                + `${zh ? '回撤' : 'Drawdown'}</h3>${drawdownSvg}</div>` : '')
            + `</div>`
        : '';
    const tablesHtml = tables.map((table) => {
        const head = table.columns.map((col) =>
            `<th>${escapeReportHtml(col)}</th>`).join('');
        const rows = (table.rows || []).slice(0, 500).map((row) => (
            `<tr>${(row || []).map((cell) =>
                `<td>${escapeReportHtml(cell)}</td>`).join('')}</tr>`
        )).join('');
        const body = rows
            || `<tr><td colspan="${table.columns.length}">--</td></tr>`;
        const note = table.note
            ? `<p class="sub">${escapeReportHtml(table.note)}</p>` : '';
        return `<h2>${escapeReportHtml(table.title)}</h2>`
            + `<div class="card"><div style="overflow:auto"><table>`
            + `<thead><tr>${head}</tr></thead><tbody>${body}</tbody>`
            + `</table></div>${note}</div>`;
    }).join('');
    const notesHtml = notes.map((note) =>
        `<p class="note">${escapeReportHtml(note)}</p>`).join('');
    const sourceNote = input.dataSource
        ? `<p class="sub">${zh ? '数据来源' : 'Data source'}: `
            + `<code>${escapeReportHtml(input.dataSource)}</code></p>`
        : '';
    const configHtml = input.config
        ? `<details style="margin-top:18px"><summary style="cursor:pointer;`
            + `color:#6cb6ff">${zh ? '可复现配置 JSON' : 'Reproducible config JSON'}`
            + `</summary><p><button id="dlCfg" type="button" `
            + `style="background:#1f3b6d;border:1px solid #2c5aa0;`
            + `color:#e6e9ef;border-radius:6px;padding:6px 10px;`
            + `cursor:pointer">Download config JSON</button></p>`
            + `<pre><code>${escapeReportHtml(safeJson(input.config))}</code></pre>`
            + `</details><script type="application/json" id="cfgData">`
            + `${safeJson(input.config)}</script><script>`
            + `(function(){var b=document.getElementById('dlCfg');`
            + `if(!b)return;b.addEventListener('click',function(){`
            + `var t=document.getElementById('cfgData').textContent;`
            + `var blob=new Blob([t],{type:'application/json'});`
            + `var a=document.createElement('a');`
            + `a.href=URL.createObjectURL(blob);`
            + `a.download='minibt-report-config.json';`
            + `document.body.appendChild(a);a.click();`
            + `setTimeout(function(){URL.revokeObjectURL(a.href);`
            + `a.remove();},400);});})();</script>`
        : '';
    const subjectHtml = subject
        ? ` — <span style="color:#6cb6ff">${escapeReportHtml(subject)}</span>`
        : '';
    const subtitleHtml = subtitle
        ? `<div class="sub" style="margin-top:4px">`
            + `${escapeReportHtml(subtitle)}</div>`
        : '';
    const disclaimer = zh
        ? '本报告由 minibt desk 在本地生成，数据未上传。回测与历史数据仅用于研究与演示，'
            + '不构成投资建议，也不保证未来收益。分享前请检查是否包含敏感信息。'
        : 'Generated locally by minibt desk; no data was uploaded. '
            + 'Backtests and historical data are for research/illustration only, '
            + 'not financial advice and not a guarantee of future results. '
            + 'Review the file before sharing.';

    return `<!DOCTYPE html>
<html lang="${lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${escapeReportHtml(title)}</title>
<style>
:root{--bg:#0f1115;--panel:#161a22;--text:#e6e9ef;--muted:#9aa4b2;--border:#262c38;--link:#6cb6ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.6 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:24px 22px 60px}
header{border-bottom:1px solid var(--border);padding-bottom:14px;margin-bottom:18px}
h1{margin:0 0 4px;font-size:22px}h2{font-size:15px;margin:24px 0 10px}
.tag{color:var(--muted);font-size:12.5px}
.meta{display:flex;gap:18px;flex-wrap:wrap;margin-top:10px;color:var(--muted);font-size:12.5px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:16px 0}
.kpi{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:10px 12px}
.kpi .k{color:var(--muted);font-size:11.5px}.kpi .v{font-size:20px;font-weight:600;margin-top:2px}
.up{color:#26a69a}.down{color:#ef5350}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:860px){.cards{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,1fr)}}
.card{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:10px}
.card h3{margin:0 0 6px;font-size:12.5px;color:var(--muted);font-weight:500}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{border-bottom:1px solid var(--border);padding:6px 8px;text-align:left}
th{color:var(--muted);font-weight:500}
pre{background:#141923;border:1px solid var(--border);border-radius:8px;padding:12px;overflow:auto;font-size:12.5px}
code{background:#1d2330;padding:1px 5px;border-radius:4px}
.sub{color:var(--muted);font-size:12px}
.note{color:var(--muted);font-size:12px;border-left:3px solid #f5a623;background:#141a24;padding:6px 10px;margin-top:16px}
footer{margin-top:30px;border-top:1px solid var(--border);padding-top:12px;color:var(--muted);font-size:12px}
a{color:var(--link)}
</style></head><body><div class="wrap">
<header>
  <h1>${escapeReportHtml(title)}${subjectHtml}</h1>
  <div class="tag">minibt desk shareable report · minibt ${escapeReportHtml(version)} · generated ${escapeReportHtml(generated)}</div>
  ${subtitleHtml}
  <div class="meta">${metaHtml}</div>
</header>
${metricsHtml}
${imageHtml}
${chartsHtml}
${tablesHtml}
${notesHtml}
<h2>${zh ? '复现方式（Reproduce with minibt desk）' : 'Reproduce with minibt desk'}</h2>
<pre><code>${escapeReportHtml(reproduce)}</code></pre>
${sourceNote}
<p class="note">${escapeReportHtml(disclaimer)}</p>
${configHtml}
<footer>minibt desk — local-first quant workbench · MIT licensed · ${zh ? '本文件为自包含静态 HTML，无外部资源' : 'self-contained static HTML with no external assets'}</footer>
</div></body></html>
`;
}
