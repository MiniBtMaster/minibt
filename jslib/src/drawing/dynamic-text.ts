/** 第 6 轮 Item 8 + 最后一轮 Item 7：动态文本变量（格式化 / 指标绑定 / 公式）✓ */
import { evaluatePropFormula } from './prop-expression';
export interface DynamicTextVars {
    symbol?: string;
    price?: number;
    open?: number;
    high?: number;
    low?: number;
    close?: number;
    change?: number;
    changePct?: number;
    volume?: number;
    time?: number | string;
    date?: string;
    dateTime?: string;
    interval?: string;
    indicator?: Record<string, number>;
    vars?: Record<string, number | string>;
    decimals?: number;
    [key: string]: any;
}

let currentVars: DynamicTextVars = {};

export function setDynamicTextVars(vars: DynamicTextVars | null | undefined): void {
    currentVars = vars && typeof vars === 'object'
        ? { ...vars, indicator: { ...(vars.indicator || {}) },
            vars: { ...(vars.vars || {}) } }
        : {};
}

export function getDynamicTextVars(): DynamicTextVars {
    return {
        ...currentVars,
        indicator: { ...(currentVars.indicator || {}) },
        vars: { ...(currentVars.vars || {}) },
    };
}

function formatNumber(value: unknown, decimals = 2,
                      modifier = ''): string {
    const n = Number(value);
    if (!Number.isFinite(n)) return '--';
    const mod = String(modifier || '').trim().toLowerCase();
    let d = decimals;
    if (/^\d+$/.test(mod)) d = Number(mod);
    if (mod === 'compact' || mod === 'cn') {
        const abs = Math.abs(n);
        let scaled = n, unit = '';
        if (mod === 'cn') {
            if (abs >= 1e8) { scaled = n / 1e8; unit = '亿'; }
            else if (abs >= 1e4) { scaled = n / 1e4; unit = '万'; }
        } else {
            if (abs >= 1e9) { scaled = n / 1e9; unit = 'B'; }
            else if (abs >= 1e6) { scaled = n / 1e6; unit = 'M'; }
            else if (abs >= 1e3) { scaled = n / 1e3; unit = 'K'; }
        }
        const dec = unit ? 2 : d;
        return `${scaled.toLocaleString('en-US', {
            minimumFractionDigits: 0, maximumFractionDigits: dec,
        })}${unit}`;
    }
    const digits = Math.max(0, Math.min(8, Math.round(d)));
    return n.toLocaleString('en-US', { minimumFractionDigits: digits,
        maximumFractionDigits: digits });
}

/** 指标绑定：支持 `MA5@5m` / `MA5#2@5m` / 忽略大小写 / 退化到基础名 ✓ */
export function lookupIndicatorValue(
    indicators: Record<string, number> | undefined, rawName: string,
): number | undefined {
    const map = indicators || {};
    const name = String(rawName || '').trim();
    if (!name) return undefined;
    const candidates = [name, name.toLowerCase()];
    const at = name.indexOf('@');
    const base = at >= 0 ? name.slice(0, at) : name;
    if (base !== name) candidates.push(base, base.toLowerCase());
    const hash = base.indexOf('#');
    if (hash >= 0) {
        const root = base.slice(0, hash);
        candidates.push(root, root.toLowerCase());
    }
    for (const key of candidates) {
        const direct = map[key];
        if (direct !== undefined && direct !== null
                && Number.isFinite(Number(direct))) {
            return Number(direct);
        }
        const lowerKey = Object.keys(map).find((item) =>
            item.toLowerCase() === key.toLowerCase());
        if (lowerKey !== undefined && Number.isFinite(Number(map[lowerKey]))) {
            return Number(map[lowerKey]);
        }
    }
    return undefined;
}

function formatTime(value: unknown): { date: string; dateTime: string } {
    const n = Number(value);
    if (!Number.isFinite(n) || n <= 0) return { date: '', dateTime: '' };
    const ms = n > 1e12 ? n : n * 1000;
    const dt = new Date(ms);
    if (Number.isNaN(dt.getTime())) return { date: '', dateTime: '' };
    const pad = (part: number) => String(part).padStart(2, '0');
    const date = `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}`;
    return { date, dateTime: `${date} ${pad(dt.getHours())}:${pad(dt.getMinutes())}` };
}

export function resolveDynamicToken(
    token: string, vars: DynamicTextVars = getDynamicTextVars(),
    decimals?: number,
): string {
    const rawToken = String(token || '').trim();
    if (!rawToken) return '';
    const pipe = rawToken.indexOf('|');
    const key = (pipe >= 0 ? rawToken.slice(0, pipe) : rawToken).trim();
    const modifier = pipe >= 0 ? rawToken.slice(pipe + 1).trim() : '';
    const d = decimals ?? (Number(vars.decimals) || 2);
    const lower = key.toLowerCase();
    if (lower === 'symbol' || lower === 'ticker') {
        return String(vars.symbol || '');
    }
    if (lower === 'price' || lower === 'close') {
        return formatNumber(vars.price ?? vars.close, d, modifier);
    }
    if (lower === 'open') return formatNumber(vars.open, d, modifier);
    if (lower === 'high') return formatNumber(vars.high, d, modifier);
    if (lower === 'low') return formatNumber(vars.low, d, modifier);
    if (lower === 'volume' || lower === 'vol') {
        return formatNumber(vars.volume, Number(vars.volumePrecision) || 0, modifier);
    }
    if (lower === 'change') return formatNumber(vars.change, d, modifier);
    if (lower === 'changepct' || lower === 'change_pct') {
        const pct = Number(vars.changePct);
        return `${Number.isFinite(pct) ? (pct >= 0 ? '+' : '') : ''}${formatNumber(pct, 2, modifier)}%`;
    }
    if (lower === 'time' || lower === 'date' || lower === 'datetime') {
        const formatted = formatTime(vars.time ?? vars.dateTime);
        if (lower === 'date') return vars.date || formatted.date;
        if (lower === 'datetime') return vars.dateTime || formatted.dateTime;
        return vars.dateTime || formatted.dateTime || String(vars.time ?? '');
    }
    if (lower === 'interval' || lower === 'cycle') {
        return String(vars.interval || '');
    }
    if (lower.startsWith('indicator:') || lower.startsWith('ind:')) {
        const name = key.slice(key.indexOf(':') + 1);
        const value = lookupIndicatorValue(vars.indicator, name);
        return formatNumber(value, d, modifier);
    }
    if (lower.startsWith('formula:')) {
        const expr = key.slice(key.indexOf(':') + 1);
        const formulaVars: Record<string, number> = {
            price: Number(vars.price ?? vars.close ?? 0),
            close: Number(vars.close ?? vars.price ?? 0),
            open: Number(vars.open ?? 0),
            high: Number(vars.high ?? 0),
            low: Number(vars.low ?? 0),
            change: Number(vars.change ?? 0),
            changePct: Number(vars.changePct ?? 0),
            volume: Number(vars.volume ?? 0),
        };
        for (const [name, value] of Object.entries(vars.indicator || {})) {
            const cleanName = String(name).replace(/[^A-Za-z0-9_]/g, '_');
            if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(cleanName)
                    && Number.isFinite(Number(value))) {
                formulaVars[cleanName] = Number(value);
            }
        }
        const result = evaluatePropFormula(expr,
            Number(vars.price ?? vars.close ?? 0), formulaVars);
        return result === null ? `{${rawToken}}`
            : formatNumber(result, d, modifier);
    }
    if (lower.startsWith('var:')) {
        const name = key.slice(4);
        const value = vars.vars?.[name] ?? (vars as any)[name];
        if (typeof value === 'number') return formatNumber(value, d, modifier);
        return String(value ?? '');
    }
    const direct = vars.vars?.[key] ?? (vars as any)[key];
    if (typeof direct === 'number') return formatNumber(direct, d, modifier);
    return direct === undefined || direct === null ? `{${token}}`
        : String(direct);
}

/** 展开动态变量：支持 {price} / {indicator:MA} / {var:x} / {{escape}} ✓ */
export function expandDynamicText(
    text: string, vars: DynamicTextVars = getDynamicTextVars(),
): string {
    const source = String(text ?? '');
    if (!source.includes('{')) return source;
    return source.replace(/\{\{([^{}]+)\}\}|\{([^{}]+)\}/g,
        (full, escaped, token) => {
            if (escaped !== undefined) return `{${escaped}}`;
            return resolveDynamicToken(String(token || ''), vars);
        });
}

export function computeDynamicVarsFromBars(
    bars: Array<Record<string, any>>, symbol = '',
    indicators: Record<string, number> = {}, interval = '',
): DynamicTextVars {
    const rows = Array.isArray(bars) ? bars : [];
    const last = rows[rows.length - 1] || {};
    const prev = rows[rows.length - 2] || last;
    const close = Number(last.close);
    const prevClose = Number(prev.close);
    const change = Number.isFinite(close) && Number.isFinite(prevClose)
        ? close - prevClose : 0;
    const changePct = Number.isFinite(prevClose) && prevClose !== 0
        ? change / Math.abs(prevClose) * 100 : 0;
    const formatted = formatTime(last.time);
    return {
        symbol,
        price: close,
        open: Number(last.open),
        high: Number(last.high),
        low: Number(last.low),
        close,
        change,
        changePct,
        volume: Number(last.volume),
        time: last.time,
        date: formatted.date,
        dateTime: formatted.dateTime,
        interval,
        indicator: { ...indicators },
    };
}
