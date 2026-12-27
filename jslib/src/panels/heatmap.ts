/**
 * Heatmap — a treemap of tiles sized by one metric and coloured by another
 * (Stock / Crypto / ETF / Forex heatmaps).
 *
 * Layout is the **squarified treemap** (Bruls, Huizing & van Wijk): items are
 * sorted by weight, greedily grouped into rows that keep the worst aspect ratio
 * low, and each row is laid along the shorter side of the remaining rectangle.
 * The result is much closer to square tiles than a naive binary split.
 *
 * Items can be **grouped** (by sector / exchange): the groups are squarified
 * first, each reserves a label strip, and the tiles are squarified inside.
 *
 * Colours interpolate between the theme's negative and positive colours around a
 * neutral, saturating at `±maxShock` percent; a floating tooltip shows the full
 * symbol / name / weight / change, and a small gradient legend shows the scale.
 */

import { emitCallback, ensureStyle } from './emit';
import { getAppLanguage } from '../desk/app-language';
import { registerUiEnBundle } from '../desk/ui-i18n-client';
import { HEATMAP_EN, heatmapT } from '../desk/i18n/heatmap-dict';

registerUiEnBundle(HEATMAP_EN);

export type HeatColorScheme = 'cn' | 'tv';

export interface HeatItem {
    symbol: string;
    name?: string;
    /** size weight (volume, market cap, ...); defaults to 1 */
    value?: number;
    /** colour metric (percent change); defaults to 0 */
    chg_pct?: number;
    /** limit_up / limit_down / suspended markers */
    flags?: string[];
    /** latest price (for context menu / alert actions) */
    last?: number;
    /** held position overlay */
    pos?: {
        qty?: number;
        cost?: number;
        side?: string;
        pnl_pct?: number;
        profit?: number;
    };
    /** 命中区间规则时的来源 / key / 阈值（tooltip 展示 + 定位审计） */
    rule?: {
        source?: string;
        key?: string;
        name?: string;
        count?: number;
        pct?: number;
        ratio?: number;
        highlighted?: boolean;
        filtered?: boolean;
    };
}

export interface HeatGroup {
    name: string;
    items: HeatItem[];
    /** optional pre-computed group stats (weighted chg_pct, total weight, count) */
    value?: number;
    chg_pct?: number;
    count?: number;
}

export interface HeatmapTheme {
    background?: string;
    border?: string;
    text?: string;
    muted?: string;
    positive?: string;
    negative?: string;
    neutral?: string;
    legendBackground?: string;
}

export interface HeatmapOptions {
    items?: HeatItem[];
    groups?: HeatGroup[];
    colorScheme?: HeatColorScheme;
    /** |chg_pct| at which the colour is fully saturated (default 5) */
    maxShock?: number;
    /** gap in pixels between tiles (default 1) */
    padding?: number;
    showLabels?: boolean;
    showGroupLabels?: boolean;
    showLegend?: boolean;
    /** reserve pixels at the top of each group for its label (default 16) */
    groupLabelHeight?: number;
    tooltip?: boolean;
    labelMinWidth?: number;
    labelMinHeight?: number;
    /** compress tile area: value ** areaPower (1 = raw, 0.65 = temper outliers) */
    areaPower?: number;
    /** text shown when there is no data */
    emptyText?: string;
    /** switch to Canvas when tile count >= threshold (default 600) */
    canvasThreshold?: number;
    /** search text: matching tiles are outlined, others dimmed */
    query?: string;
    /** symbols to outline (favorites / holdings) */
    marked?: string[];
    /** selected symbol (table ↔ heatmap sync) */
    selected?: string | null;
    /** multi-selected symbols (Ctrl/Shift 多选同步) */
    multiSelected?: string[];
    /** symbols that triggered an alert (flashing ring) */
    alerted?: string[];
    /** weight metric for tooltip formatting (amount/volume/cap/equal) */
    metric?: string;
    theme?: HeatmapTheme;
    onItemClick?: (symbol: string, event?: MouseEvent) => void;
    onItemDoubleClick?: (symbol: string) => void;
    onItemContextMenu?: (symbol: string, event: MouseEvent) => void;
    /** 点击 tooltip 里的规则行 → 定位审计记录 ✓ */
    onRuleClick?: (symbol: string,
        rule: NonNullable<HeatItem['rule']>, event?: MouseEvent) => void;
    /** 点击 tooltip 里的「命中 N 个」→ 查看同规则标的列表 ✓ */
    onRuleListClick?: (symbol: string,
        rule: NonNullable<HeatItem['rule']>) => void;
    /** click a group label to drill down */
    onGroupClick?: (name: string) => void;
    /** right-click a group label (screener / watch group actions) */
    onGroupContextMenu?: (name: string, event: MouseEvent) => void;
}

interface ResolvedTheme {
    background: string;
    border: string;
    text: string;
    muted: string;
    positive: string;
    negative: string;
    neutral: string;
    legendBackground: string;
}

interface Node {
    symbol: string;
    name?: string;
    value: number;
    rawValue?: number;
    chg: number;
    flags?: string[];
    pos?: HeatItem['pos'];
    rule?: HeatItem['rule'];
}

interface Rect {
    node: Node;
    x: number;
    y: number;
    w: number;
    h: number;
}

interface GroupModel {
    name: string;
    nodes: Node[];
    total: number;
    chg: number;
    count: number;
    up: number;
    down: number;
    flat: number;
    limitUp: number;
    limitDown: number;
    strong: Node | null;
    weak: Node | null;
}

interface Child {
    node: Node;
    area: number;
}

const STYLE_ID = 'pylightcharts-heatmap-style';
const CSS = `
.pylc-heatmap{position:relative;width:100%;height:100%;overflow:hidden;
  background:var(--hm-bg);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",Roboto,Arial,sans-serif}
.pylc-heat-stage{position:absolute;inset:0}
.pylc-heat-canvas{position:absolute;left:0;top:0;display:block}
.pylc-heat-tile{position:absolute;box-sizing:border-box;overflow:hidden;cursor:pointer;
  display:flex;flex-direction:column;align-items:center;justify-content:center;
  color:#fff;text-shadow:0 1px 2px rgba(0,0,0,.55);border:1px solid var(--hm-border);
  transition:filter .1s ease}
.pylc-heat-tile:hover{filter:brightness(1.18)}
.pylc-heat-tile.match{box-shadow:0 0 0 2px #ffd54f,inset 0 0 0 1px #ffd54f}
.pylc-heat-tile.dim{opacity:.32}
.pylc-heat-tile.marked{outline:2px solid var(--hm-marked,#42a5f5);outline-offset:-4px}
.pylc-heat-tile.held{outline:2px solid #ffb74d;outline-offset:-4px}
.pylc-heat-tile.selected{outline:3px solid #ffffff;outline-offset:-5px;z-index:1}
.pylc-heat-tile.alerted{animation:pylc-heat-flash 1.4s ease-in-out infinite}
@keyframes pylc-heat-flash{0%,100%{box-shadow:inset 0 0 0 2px #ffca28}50%{box-shadow:inset 0 0 0 4px #ff7043}}
.pylc-heat-name{font-weight:700;line-height:1.1;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis;max-width:100%;padding:0 2px;box-sizing:border-box}
.pylc-heat-held{position:absolute;left:2px;top:2px;font-size:9px;font-weight:700;line-height:1;
  padding:1px 3px;border-radius:3px;background:#ffb74d;color:#1a1a1a;z-index:1}
.pylc-heat-posline{position:absolute;left:0;bottom:0;height:3px;opacity:.9}
.pylc-heat-tile.flag-limit-up,.pylc-heat-tile.flag-limit-down{box-shadow:inset 0 0 0 2px rgba(255,255,255,.85)}
.pylc-heat-badge{position:absolute;right:2px;top:2px;font-size:9px;font-weight:700;line-height:1;
  padding:1px 3px;border-radius:3px;background:rgba(0,0,0,.35);color:#fff}
.pylc-heat-sym{font-weight:700;line-height:1.1;white-space:nowrap}
.pylc-heat-chg{font-size:.85em;opacity:.95}
.pylc-heat-group{position:absolute;box-sizing:border-box;border:1px solid var(--hm-group-border);
  pointer-events:none}
.pylc-heat-glabel{position:absolute;left:0;top:0;padding:1px 5px;font-size:10px;font-weight:600;
  color:var(--hm-muted);background:var(--hm-bg);white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis;max-width:100%;pointer-events:auto;z-index:2}
.pylc-heat-glabel.clickable{cursor:pointer;text-decoration:underline dotted}
.pylc-heat-glabel .pylc-heat-gchg{margin-left:4px;font-weight:600}
.pylc-heat-glabel .pylc-heat-gchg.up{color:var(--hm-up)}
.pylc-heat-glabel .pylc-heat-gchg.down{color:var(--hm-down)}
.pylc-heat-gbreadth{display:inline-flex;vertical-align:middle;width:34px;height:4px;
  margin-left:4px;border-radius:2px;overflow:hidden;background:rgba(128,128,128,.28)}
.pylc-heat-gbreadth i{display:block;height:100%}
.pylc-heat-gbreadth .up{background:var(--hm-up)}
.pylc-heat-gbreadth .down{background:var(--hm-down)}
.pylc-heat-empty{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
  color:var(--hm-muted);font-size:13px;pointer-events:none}
.pylc-heat-tip{position:fixed;z-index:9999;pointer-events:none;display:none;
  background:rgba(20,22,28,.96);border:1px solid var(--hm-group-border);border-radius:5px;
  padding:6px 9px;color:#d1d4dc;font:12px/1.5 -apple-system,"Microsoft YaHei",Arial,sans-serif;
  box-shadow:0 6px 18px rgba(0,0,0,.5);white-space:nowrap}
.pylc-heat-tip b{color:#fff}
.pylc-heat-tip .up{color:var(--hm-up)}
.pylc-heat-tip .down{color:var(--hm-down)}
.pylc-heat-tip .rule-line{color:#9ecbff;margin-top:2px}
.pylc-heat-legend{position:absolute;left:8px;bottom:6px;z-index:5;display:none;
  align-items:center;gap:6px;pointer-events:none;font-size:10px;color:var(--hm-muted);
  background:var(--hm-legend-bg);padding:2px 6px;border-radius:4px}
.pylc-heat-legend-bar{display:inline-block;width:92px;height:8px;border-radius:2px}
.pylc-stack>.pylc-heatmap{height:auto;flex:1 1 auto;min-height:0}
`;

function defaultContainer(): HTMLElement {
    const host = window as unknown as { containerDiv?: HTMLElement };
    return host.containerDiv ?? document.body;
}

function parseHex(color: string): [number, number, number] | null {
    const match = /^#([0-9a-f]{6})$/i.exec(color.trim());
    if (!match) {
        return null;
    }
    const value = parseInt(match[1], 16);
    return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

function mix(a: [number, number, number], b: [number, number, number], t: number): string {
    const ratio = Math.max(0, Math.min(1, t));
    const r = Math.round(a[0] + (b[0] - a[0]) * ratio);
    const g = Math.round(a[1] + (b[1] - a[1]) * ratio);
    const bl = Math.round(a[2] + (b[2] - a[2]) * ratio);
    return `rgb(${r}, ${g}, ${bl})`;
}

function escapeHtml(value: unknown): string {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;',
        '"': '&quot;', "'": '&#39;',
    }[ch] as string));
}

export class Heatmap {
    public callbackName: string | null = null;
    public readonly element: HTMLDivElement;

    private _items: HeatItem[] = [];
    private _groups: HeatGroup[] = [];
    private _scheme: HeatColorScheme;
    private _maxShock: number;
    private _padding: number;
    private _showLabels: boolean;
    private _showGroupLabels: boolean;
    private _showLegend: boolean;
    private _groupLabelHeight: number;
    private _tooltip: boolean;
    private _labelMinWidth: number;
    private _labelMinHeight: number;
    private _areaPower: number;
    private _emptyText: string;
    private _canvasThreshold: number;
    private _query = '';
    private _marked = new Set<string>();
    private _selected: string | null = null;
    private _multiSelected = new Set<string>();
    private _alerted = new Set<string>();
    private _metric = 'amount';
    private _theme: ResolvedTheme;
    private _themeInput: HeatmapTheme = {};
    private _onItemClick?: (symbol: string, event?: MouseEvent) => void;
    private _onItemDoubleClick?: (symbol: string) => void;
    private _onItemContextMenu?: (symbol: string, event: MouseEvent) => void;
    private _onRuleClick?: (symbol: string,
        rule: NonNullable<HeatItem['rule']>, event?: MouseEvent) => void;
    private _onRuleListClick?: (symbol: string,
        rule: NonNullable<HeatItem['rule']>) => void;
    private _onGroupClick?: (name: string) => void;
    private _onGroupContextMenu?: (name: string, event: MouseEvent) => void;
    private _stage: HTMLDivElement;
    private _tip: HTMLDivElement;
    private _tipHover = false;
    private _tipHideTimer: number | undefined;
    private _legend: HTMLDivElement;
    private _resizeTimer: number | undefined;
    private _canvas: HTMLCanvasElement | null = null;
    private _canvasGeo = '';
    private _canvasGlobal = '';
    private _canvasWidth = 0;
    private _canvasHeight = 0;
    private _canvasTiles: Array<{ key: string; rect: Rect; node: Node; state: string }> = [];
    private _canvasGroups: Array<{ group: GroupModel; rect: Rect; labelHeight: number }> = [];
    private _canvasTileState = new Map<string, string>();

    constructor(options: HeatmapOptions = {}, parent?: HTMLElement | null) {
        ensureStyle(STYLE_ID, CSS);
        this._scheme = options.colorScheme ?? 'cn';
        this._maxShock = options.maxShock ?? 5;
        this._padding = options.padding ?? 1;
        this._showLabels = options.showLabels ?? true;
        this._showGroupLabels = options.showGroupLabels ?? true;
        this._showLegend = options.showLegend ?? true;
        this._groupLabelHeight = options.groupLabelHeight ?? 16;
        this._tooltip = options.tooltip ?? true;
        this._labelMinWidth = options.labelMinWidth ?? 26;
        this._labelMinHeight = options.labelMinHeight ?? 20;
        this._areaPower = options.areaPower ?? 1;
        this._emptyText = options.emptyText ?? '';
        this._canvasThreshold = Math.max(1, Number(options.canvasThreshold ?? 600) || 600);
        this._query = String(options.query ?? '');
        this._marked = new Set((options.marked ?? []).map((item) => String(item)));
        this._selected = options.selected ? String(options.selected) : null;
        this._multiSelected = new Set((options.multiSelected ?? [])
            .map((item) => String(item)));
        this._alerted = new Set((options.alerted ?? []).map((item) => String(item)));
        this._metric = String(options.metric ?? 'amount');
        this._themeInput = { ...(options.theme ?? {}) };
        this._theme = this._resolveTheme(this._themeInput);
        this._onItemClick = options.onItemClick;
        this._onItemDoubleClick = options.onItemDoubleClick;
        this._onItemContextMenu = options.onItemContextMenu;
        this._onRuleClick = options.onRuleClick;
        this._onRuleListClick = options.onRuleListClick;
        this._onGroupClick = options.onGroupClick;
        this._onGroupContextMenu = options.onGroupContextMenu;

        this.element = document.createElement('div');
        this.element.className = 'pylc-heatmap';
        this._applyThemeVars();
        (parent ?? defaultContainer()).appendChild(this.element);

        this._stage = document.createElement('div');
        this._stage.className = 'pylc-heat-stage';
        this.element.appendChild(this._stage);
        this._tip = document.createElement('div');
        this._tip.className = 'pylc-heat-tip';
        this._tip.addEventListener('mouseenter', () => {
            this._tipHover = true;
            if (this._tipHideTimer !== undefined) {
                window.clearTimeout(this._tipHideTimer);
                this._tipHideTimer = undefined;
            }
        });
        this._tip.addEventListener('mouseleave', () => {
            this._tipHover = false;
            this._hideTip();
        });
        this._legend = document.createElement('div');
        this._legend.className = 'pylc-heat-legend';
        this.element.appendChild(this._legend);
        this.element.appendChild(this._tip);

        if (typeof ResizeObserver !== 'undefined') {
            new ResizeObserver(() => this._scheduleResize()).observe(this.element);
        }
        if (options.groups) {
            this.setGroups(options.groups);
        } else if (options.items) {
            this.setItems(options.items);
        } else {
            this._render();
        }
    }

    setItems(items: HeatItem[]): void {
        this._items = (items ?? []).filter((item) => item && item.symbol);
        this._groups = [];
        this._render();
    }

    setGroups(groups: HeatGroup[]): void {
        this._groups = (groups ?? [])
            .filter((group) => group && group.name)
            .map((group) => ({
                name: group.name,
                items: (group.items ?? []).filter((item) => item && item.symbol),
                value: group.value,
                chg_pct: group.chg_pct,
                count: group.count,
            }));
        this._items = [];
        this._render();
    }

    setOptions(options: Partial<HeatmapOptions>): void {
        if (options.colorScheme && options.colorScheme !== this._scheme) {
            this._scheme = options.colorScheme;
            this._theme = this._resolveTheme(this._themeInput);
            this._applyThemeVars();
        }
        if (options.maxShock !== undefined) this._maxShock = options.maxShock;
        if (options.padding !== undefined) this._padding = options.padding;
        if (options.showLabels !== undefined) this._showLabels = options.showLabels;
        if (options.showGroupLabels !== undefined) this._showGroupLabels = options.showGroupLabels;
        if (options.showLegend !== undefined) this._showLegend = options.showLegend;
        if (options.groupLabelHeight !== undefined) this._groupLabelHeight = options.groupLabelHeight;
        if (options.tooltip !== undefined) this._tooltip = options.tooltip;
        if (options.labelMinWidth !== undefined) this._labelMinWidth = options.labelMinWidth;
        if (options.labelMinHeight !== undefined) this._labelMinHeight = options.labelMinHeight;
        if (options.areaPower !== undefined) this._areaPower = options.areaPower;
        if (options.emptyText !== undefined) this._emptyText = options.emptyText;
        if (options.canvasThreshold !== undefined) {
            this._canvasThreshold = Math.max(1, Number(options.canvasThreshold) || 600);
            this._resetCanvas();
        }
        if (options.query !== undefined) this._query = String(options.query ?? '');
        if (options.marked !== undefined) {
            this._marked = new Set((options.marked ?? []).map((item) => String(item)));
        }
        if (options.selected !== undefined) {
            this._selected = options.selected ? String(options.selected) : null;
        }
        if (options.multiSelected !== undefined) {
            this._multiSelected = new Set((options.multiSelected ?? [])
                .map((item) => String(item)));
        }
        if (options.alerted !== undefined) {
            this._alerted = new Set((options.alerted ?? []).map((item) => String(item)));
        }
        if (options.metric !== undefined) {
            this._metric = String(options.metric || 'amount');
        }
        if (options.onItemDoubleClick !== undefined) {
            this._onItemDoubleClick = options.onItemDoubleClick;
        }
        if (options.onGroupClick !== undefined) {
            this._onGroupClick = options.onGroupClick;
        }
        if (options.onGroupContextMenu !== undefined) {
            this._onGroupContextMenu = options.onGroupContextMenu;
        }
        if (options.onItemContextMenu !== undefined) {
            this._onItemContextMenu = options.onItemContextMenu;
        }
        if (options.theme) {
            this._themeInput = { ...this._themeInput, ...options.theme };
            this._theme = this._resolveTheme(this._themeInput);
            this._applyThemeVars();
        }
        this._render();
    }

    reSize(): void {
        this._render();
    }

    private _scheduleResize(): void {
        if (this._resizeTimer !== undefined) return;
        this._resizeTimer = window.setTimeout(() => {
            this._resizeTimer = undefined;
            this._render();
        }, 60);
    }

    destroy(): void {
        if (this._resizeTimer !== undefined) {
            window.clearTimeout(this._resizeTimer);
            this._resizeTimer = undefined;
        }
        this.element.remove();
    }

    /** Render the current heatmap to a PNG data URL for export ✓ */
    toPngDataUrl(options?: {
        width?: number;
        height?: number;
        title?: string;
    }): string {
        const width = Math.max(160, Math.round(
            options?.width ?? (this.element.clientWidth || 960)));
        const height = Math.max(120, Math.round(
            options?.height ?? (this.element.clientHeight || 600)));
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        if (!ctx) return '';
        ctx.fillStyle = this._theme.background;
        ctx.fillRect(0, 0, width, height);
        let top = 0;
        if (options?.title) {
            ctx.fillStyle = this._theme.text;
            ctx.font = '600 14px -apple-system,"Segoe UI","Microsoft YaHei",Arial,sans-serif';
            ctx.textAlign = 'left';
            ctx.textBaseline = 'middle';
            ctx.fillText(options.title, 10, 16);
            top = 30;
        }
        const legendHeight = this._showLegend ? 20 : 0;
        const areaH = Math.max(40, height - top - legendHeight);
        const pad = this._padding;
        if (this._groups.length > 0) {
            const groups = this._groupModels();
            const groupRects: Rect[] = [];
            this._layout(
                groups.map((group) => ({
                    symbol: group.name, value: group.total,
                    rawValue: group.total, chg: group.chg,
                })), 0, top, width, areaH, groupRects);
            const byName = new Map<string, Rect>();
            for (const rect of groupRects) byName.set(rect.node.symbol, rect);
            const labelHeight = this._showGroupLabels ? this._groupLabelHeight : 0;
            for (const group of groups) {
                const rect = byName.get(group.name);
                if (!rect) continue;
                ctx.strokeStyle = 'rgba(128,128,128,0.45)';
                ctx.lineWidth = 1;
                ctx.strokeRect(rect.x + 0.5, rect.y + 0.5,
                    Math.max(0, rect.w - 1), Math.max(0, rect.h - 1));
                if (labelHeight > 0) {
                    ctx.fillStyle = this._theme.muted;
                    ctx.font = '600 10px -apple-system,"Segoe UI","Microsoft YaHei",Arial,sans-serif';
                    ctx.textAlign = 'left';
                    ctx.textBaseline = 'top';
                    const label = heatmapT('{v1} {v2}{v3}% {v4}只', {
                        v1: group.name,
                        v2: group.chg >= 0 ? '+' : '',
                        v3: group.chg.toFixed(2),
                        v4: group.count,
                    });
                    ctx.fillText(label, rect.x + 5, rect.y + 2, Math.max(10, rect.w - 8));
                }
                const inner: Rect[] = [];
                this._layout(group.nodes,
                    rect.x + 1, rect.y + labelHeight + 1,
                    Math.max(1, rect.w - 2),
                    Math.max(1, rect.h - labelHeight - 2), inner);
                this._drawCanvasTiles(ctx, inner, pad);
            }
        } else if (this._items.length > 0) {
            const rects: Rect[] = [];
            this._layout(this._items.map((item) => this._toNode(item)),
                0, top, width, areaH, rects);
            this._drawCanvasTiles(ctx, rects, pad);
        }
        if (this._showLegend) {
            const y = height - 14;
            ctx.fillStyle = this._theme.muted;
            ctx.font = '10px -apple-system,"Segoe UI","Microsoft YaHei",Arial,sans-serif';
            ctx.textAlign = 'left';
            ctx.textBaseline = 'middle';
            ctx.fillText(`-${this._maxShock}%`, 10, y);
            const barX = 46;
            const barW = 92;
            const gradient = ctx.createLinearGradient(barX, 0, barX + barW, 0);
            gradient.addColorStop(0, this._theme.negative);
            gradient.addColorStop(0.5, this._theme.neutral);
            gradient.addColorStop(1, this._theme.positive);
            ctx.fillStyle = gradient;
            ctx.fillRect(barX, y - 4, barW, 8);
            ctx.fillStyle = this._theme.muted;
            ctx.fillText(`+${this._maxShock}%`, barX + barW + 6, y);
        }
        return canvas.toDataURL('image/png');
    }

    private _drawCanvasTiles(ctx: CanvasRenderingContext2D,
                              rects: Rect[], pad: number): void {
        for (const rect of rects) {
            this._drawCanvasTile(ctx, rect, rect.node, pad);
        }
    }

    private _drawCanvasTile(ctx: CanvasRenderingContext2D,
                            rect: Rect, node: Node, pad: number): void {
        const w = Math.max(0, rect.w - pad);
        const h = Math.max(0, rect.h - pad);
        const query = this._query.trim().toLowerCase();
        let match: boolean | null = null;
        if (query) {
            const hay = `${node.symbol} ${node.name || ''}`.toLowerCase();
            match = hay.includes(query);
        }
        ctx.save();
        if (match === false) ctx.globalAlpha = 0.32;
        ctx.fillStyle = this._heatColor(node.chg);
        ctx.fillRect(rect.x, rect.y, w, h);
        ctx.strokeStyle = this._theme.border;
        ctx.lineWidth = 1;
        ctx.strokeRect(rect.x + 0.5, rect.y + 0.5,
            Math.max(0, w - 1), Math.max(0, h - 1));
        if (this._marked.has(node.symbol) && w > 8 && h > 8) {
            ctx.save();
            ctx.strokeStyle = '#42a5f5';
            ctx.lineWidth = 2;
            ctx.strokeRect(rect.x + 2, rect.y + 2,
                Math.max(0, w - 4), Math.max(0, h - 4));
            ctx.restore();
        }
        if (node.pos && w > 8 && h > 8) {
            ctx.save();
            ctx.strokeStyle = '#ffb74d';
            ctx.lineWidth = 2;
            ctx.strokeRect(rect.x + 2, rect.y + 2,
                Math.max(0, w - 4), Math.max(0, h - 4));
            const pnl = Number(node.pos.pnl_pct);
            if (Number.isFinite(pnl) && node.pos.cost) {
                ctx.fillStyle = pnl >= 0
                    ? this._theme.positive : this._theme.negative;
                const lineW = w * Math.min(1,
                    Math.max(0.08, Math.abs(pnl) / 10));
                ctx.fillRect(rect.x, rect.y + h - 3, lineW, 3);
            }
            ctx.restore();
        }
        if (match && w > 8 && h > 8) {
            ctx.save();
            ctx.strokeStyle = '#ffd54f';
            ctx.lineWidth = 2;
            ctx.strokeRect(rect.x + 2, rect.y + 2,
                Math.max(0, w - 4), Math.max(0, h - 4));
            ctx.restore();
        }
        if (this._alerted.has(node.symbol) && w > 8 && h > 8) {
            ctx.save();
            ctx.strokeStyle = '#ff7043';
            ctx.lineWidth = 3;
            ctx.strokeRect(rect.x + 1, rect.y + 1,
                Math.max(0, w - 2), Math.max(0, h - 2));
            ctx.restore();
        }
        if (this._isSelected(node.symbol) && w > 8 && h > 8) {
            ctx.save();
            ctx.strokeStyle = '#ffffff';
            ctx.lineWidth = 3;
            ctx.strokeRect(rect.x + 1, rect.y + 1,
                Math.max(0, w - 2), Math.max(0, h - 2));
            ctx.restore();
        }
        if (this._showLabels
            && w >= this._labelMinWidth && h >= this._labelMinHeight) {
            const showChange = h >= this._labelMinHeight * 1.9;
            const fontSize = Math.max(9, Math.min(16,
                Math.round(Math.min(w / 6, h / 3.2))));
            ctx.fillStyle = '#ffffff';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.font = `700 ${fontSize}px -apple-system,"Segoe UI","Microsoft YaHei",Arial,sans-serif`;
            const cx = rect.x + w / 2;
            const cy = rect.y + h / 2 + (showChange ? -fontSize * 0.45 : 0);
            const showName = w >= 64 && h >= 34
                && !!node.name && node.name !== node.symbol;
            ctx.fillText(showName ? String(node.name) : node.symbol,
                cx, cy, Math.max(8, w - 4));
            if (showChange) {
                ctx.font = `${Math.max(8, fontSize - 3)}px -apple-system,"Segoe UI","Microsoft YaHei",Arial,sans-serif`;
                const sign = node.chg >= 0 ? '+' : '';
                ctx.fillText(`${sign}${node.chg.toFixed(2)}%`, cx,
                    cy + fontSize * 0.95);
            }
        }
        const flags = node.flags || [];
        const badge = flags.includes('suspended') ? heatmapT('停')
            : flags.includes('limit_up') ? heatmapT('涨')
                : flags.includes('limit_down') ? heatmapT('跌') : '';
        if (badge && w > 20 && h > 16) {
            ctx.fillStyle = 'rgba(0,0,0,0.45)';
            ctx.fillRect(rect.x + w - 15, rect.y + 2, 13, 12);
            ctx.fillStyle = '#ffffff';
            ctx.font = '9px -apple-system,"Segoe UI","Microsoft YaHei",Arial,sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(badge, rect.x + w - 8.5, rect.y + 8.5);
        }
        if (node.pos && w > 18 && h > 14) {
            ctx.fillStyle = '#ffb74d';
            ctx.fillRect(rect.x + 2, rect.y + 2, 13, 12);
            ctx.fillStyle = '#1a1a1a';
            ctx.font = '9px -apple-system,"Segoe UI","Microsoft YaHei",Arial,sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(heatmapT('持'), rect.x + 8.5, rect.y + 8.5);
        }
        ctx.restore();
    }

    // --------------------------------------------------------------- internal
    private _resolveTheme(theme: HeatmapTheme): ResolvedTheme {
        const cn = this._scheme === 'cn';
        return {
            background: theme.background ?? '#131722',
            border: theme.border ?? 'rgba(0,0,0,0.35)',
            text: theme.text ?? '#ffffff',
            muted: theme.muted ?? '#787b86',
            positive: theme.positive ?? (cn ? '#ef5350' : '#26a69a'),
            negative: theme.negative ?? (cn ? '#26a69a' : '#ef5350'),
            neutral: theme.neutral ?? '#3a3f4b',
            legendBackground: theme.legendBackground ?? 'rgba(19,23,34,.72)',
        };
    }

    private _applyThemeVars(): void {
        const style = this.element.style;
        style.setProperty('--hm-bg', this._theme.background);
        style.setProperty('--hm-border', this._theme.border);
        style.setProperty('--hm-group-border', 'rgba(128,128,128,0.35)');
        style.setProperty('--hm-legend-bg', this._theme.legendBackground);
        style.setProperty('--hm-muted', this._theme.muted);
        style.setProperty('--hm-up', this._theme.positive);
        style.setProperty('--hm-down', this._theme.negative);
    }

    private _formatWeight(value: number): string {
        const number = Number(value) || 0;
        if (this._metric === 'equal') return number.toFixed(0);
        if (getAppLanguage() === 'en') {
            if (number >= 1e12) return `${(number / 1e12).toFixed(2)}T`;
            if (number >= 1e9) return `${(number / 1e9).toFixed(2)}B`;
            if (number >= 1e6) return `${(number / 1e6).toFixed(2)}M`;
            if (number >= 1e3) return `${(number / 1e3).toFixed(2)}K`;
            return number.toLocaleString('en-US');
        }
        if (number >= 1e12) return heatmapT('{v1}万亿', { v1: (number / 1e12).toFixed(2) });
        if (number >= 1e8) return heatmapT('{v1}亿', { v1: (number / 1e8).toFixed(2) });
        if (number >= 1e4) return heatmapT('{v1}万', { v1: (number / 1e4).toFixed(2) });
        return number.toLocaleString('en-US');
    }

    private _weightLabel(): string {
        if (this._metric === 'cap') return heatmapT('市值');
        if (this._metric === 'volume') return heatmapT('成交量');
        if (this._metric === 'equal') return heatmapT('等权');
        if (this._metric === 'amount_delta') return heatmapT('区间成交额');
        return heatmapT('成交额');
    }

    private _toNode(item: HeatItem): Node {
        const raw = Math.max(0.0001, Number(item.value ?? 1) || 1);
        const power = Number.isFinite(this._areaPower) ? this._areaPower : 1;
        return {
            symbol: item.symbol,
            name: item.name,
            value: power === 1 ? raw : Math.pow(raw, power),
            rawValue: raw,
            chg: Number(item.chg_pct ?? 0) || 0,
            flags: Array.isArray(item.flags) ? item.flags.map(String) : [],
            pos: item.pos,
            rule: item.rule,
        };
    }

    private _heatColor(chg: number): string {
        const neutral = parseHex(this._theme.neutral) ?? [58, 63, 75];
        const target = parseHex(chg >= 0 ? this._theme.positive : this._theme.negative);
        if (target === null) {
            return chg >= 0 ? this._theme.positive : this._theme.negative;
        }
        const raw = this._maxShock > 0 ? Math.min(1, Math.abs(chg) / this._maxShock) : 1;
        // gamma + floor: small moves still read as a solid colour instead of
        // washing out towards the neutral (which looked "transparent" on light)
        const t = Math.min(1, 0.15 + 0.85 * Math.pow(raw, 0.55));
        return mix(neutral, target, t);
    }

    private _render(): void {
        this._renderLegend();
        const width = this.element.clientWidth;
        const height = this.element.clientHeight;
        if (width <= 0 || height <= 0) {
            return;
        }
        const groups = this._groups.length > 0 ? this._groupModels() : null;
        if (groups && groups.length === 0) {
            this._resetCanvas();
            this._stage.textContent = '';
            this._showEmpty();
            return;
        }
        const tileCount = groups
            ? groups.reduce((sum, group) => sum + group.nodes.length, 0)
            : this._items.length;
        if (tileCount >= this._canvasThreshold) {
            this._renderCanvas(width, height, groups);
            return;
        }
        this._resetCanvas();
        this._stage.textContent = '';
        if (groups) {
            this._renderGroups(width, height, groups);
        } else if (this._items.length > 0) {
            const rects: Rect[] = [];
            this._layout(this._items.map((item) => this._toNode(item)),
                         0, 0, width, height, rects);
            this._drawTiles(rects);
        } else {
            this._showEmpty();
        }
    }

    private _showEmpty(): void {
        if (!this._emptyText) return;
        const empty = document.createElement('div');
        empty.className = 'pylc-heat-empty';
        empty.textContent = this._emptyText;
        this._stage.appendChild(empty);
    }

    private _resetCanvas(): void {
        if (this._canvas) {
            this._canvas.remove();
            this._canvas = null;
        }
        this._canvasGeo = '';
        this._canvasGlobal = '';
        this._canvasTiles = [];
        this._canvasGroups = [];
        this._canvasTileState.clear();
    }

    private _isSelected(symbol: string): boolean {
        return this._selected === symbol || this._multiSelected.has(symbol);
    }

    private _tileState(node: Node): string {
        const query = this._query.trim().toLowerCase();
        let match = '';
        if (query) {
            const hay = `${node.symbol} ${node.name || ''}`.toLowerCase();
            match = hay.includes(query) ? 'm' : 'd';
        }
        return [
            node.chg,
            (node.flags || []).join(','),
            this._marked.has(node.symbol) ? '1' : '0',
            this._isSelected(node.symbol) ? 's' : '',
            this._alerted.has(node.symbol) ? 'a' : '',
            match,
            node.pos ? JSON.stringify(node.pos) : '',
        ].join('|');
    }

    private _bindCanvas(canvas: HTMLCanvasElement): void {
        canvas.addEventListener('mousemove', (event) => {
            if (!this._tooltip) return;
            const hit = this._canvasHit(event);
            if (!hit) {
                this._hideTip();
                canvas.style.cursor = 'default';
                return;
            }
            if (hit.kind === 'tile') {
                canvas.style.cursor = 'pointer';
                this._showTip(hit.node, event);
            } else {
                canvas.style.cursor = this._onGroupClick ? 'pointer' : 'default';
                this._showGroupTip(hit.group, event);
            }
        });
        canvas.addEventListener('mouseleave', () => {
            this._scheduleHideTip();
            canvas.style.cursor = 'default';
        });
        canvas.addEventListener('click', (event) => {
            const hit = this._canvasHit(event);
            if (!hit) return;
            if (hit.kind === 'tile') this._select(hit.node.symbol, event);
            else if (this._onGroupClick) this._onGroupClick(hit.group.name);
        });
        canvas.addEventListener('dblclick', (event) => {
            const hit = this._canvasHit(event);
            if (!hit || hit.kind !== 'tile') return;
            this._onItemDoubleClick?.(hit.node.symbol);
        });
        canvas.addEventListener('contextmenu', (event) => {
            const hit = this._canvasHit(event);
            if (!hit) return;
            if (hit.kind === 'tile' && this._onItemContextMenu) {
                event.preventDefault();
                this._hideTip();
                this._onItemContextMenu(hit.node.symbol, event);
                return;
            }
            if (hit.kind === 'group' && this._onGroupContextMenu) {
                event.preventDefault();
                this._hideTip();
                this._onGroupContextMenu(hit.group.name, event);
            }
        });
    }

    private _canvasHit(event: MouseEvent):
        { kind: 'tile'; node: Node } |
        { kind: 'group'; group: GroupModel } | null {
        if (!this._canvas) return null;
        const box = this._canvas.getBoundingClientRect();
        const x = event.clientX - box.left;
        const y = event.clientY - box.top;
        for (const tile of this._canvasTiles) {
            const rect = tile.rect;
            if (x >= rect.x && x < rect.x + rect.w
                && y >= rect.y && y < rect.y + rect.h) {
                return { kind: 'tile', node: tile.node };
            }
        }
        for (const entry of this._canvasGroups) {
            const rect = entry.rect;
            if (entry.labelHeight > 0
                && x >= rect.x && x < rect.x + rect.w
                && y >= rect.y && y < rect.y + entry.labelHeight) {
                return { kind: 'group', group: entry.group };
            }
        }
        return null;
    }

    private _renderCanvas(width: number, height: number,
                          groups: GroupModel[] | null): void {
        let canvas = this._canvas;
        if (!canvas) {
            canvas = document.createElement('canvas');
            canvas.className = 'pylc-heat-canvas';
            this._stage.textContent = '';
            this._stage.appendChild(canvas);
            this._canvas = canvas;
            this._canvasGeo = '';
            this._canvasGlobal = '';
            this._canvasWidth = 0;
            this._canvasHeight = 0;
            this._canvasTileState.clear();
            this._bindCanvas(canvas);
        } else if (!canvas.isConnected) {
            this._stage.textContent = '';
            this._stage.appendChild(canvas);
        }
        const dpr = Math.min(2, window.devicePixelRatio || 1);
        const pxWidth = Math.max(1, Math.round(width * dpr));
        const pxHeight = Math.max(1, Math.round(height * dpr));
        if (canvas.width !== pxWidth || canvas.height !== pxHeight) {
            canvas.width = pxWidth;
            canvas.height = pxHeight;
        }
        canvas.style.width = `${width}px`;
        canvas.style.height = `${height}px`;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

        const pad = this._padding;
        const tiles: Array<{ key: string; rect: Rect; node: Node; state: string }> = [];
        const groupEntries: Array<{ group: GroupModel; rect: Rect; labelHeight: number }> = [];
        const labelStrips: Array<{ x: number; y: number; w: number; h: number }> = [];
        let geoParts: unknown;
        if (groups) {
            const groupRects: Rect[] = [];
            this._layout(
                groups.map((group) => ({
                    symbol: group.name, value: group.total,
                    rawValue: group.total, chg: group.chg,
                })), 0, 0, width, height, groupRects);
            const byName = new Map<string, Rect>();
            for (const rect of groupRects) byName.set(rect.node.symbol, rect);
            const labelHeight = this._showGroupLabels ? this._groupLabelHeight : 0;
            geoParts = [];
            for (const group of groups) {
                const rect = byName.get(group.name);
                if (!rect) continue;
                groupEntries.push({ group, rect, labelHeight });
                if (labelHeight > 0) {
                    labelStrips.push({ x: rect.x, y: rect.y,
                                       w: rect.w, h: labelHeight });
                }
                const inner: Rect[] = [];
                this._layout(group.nodes,
                    rect.x + 1, rect.y + labelHeight + 1,
                    Math.max(1, rect.w - 2),
                    Math.max(1, rect.h - labelHeight - 2), inner);
                for (const tileRect of inner) {
                    tiles.push({
                        key: tileRect.node.symbol,
                        rect: tileRect,
                        node: tileRect.node,
                        state: this._tileState(tileRect.node),
                    });
                }
                (geoParts as unknown[]).push({
                    name: group.name, total: group.total,
                    nodes: group.nodes.map((node) => [node.symbol, node.value]),
                });
            }
        } else {
            const rects: Rect[] = [];
            this._layout(this._items.map((item) => this._toNode(item)),
                         0, 0, width, height, rects);
            for (const rect of rects) {
                tiles.push({
                    key: rect.node.symbol,
                    rect,
                    node: rect.node,
                    state: this._tileState(rect.node),
                });
            }
            geoParts = this._items.map((item) => [item.symbol, item.value]);
        }
        const geo = JSON.stringify({
            w: width, h: height, pad, power: this._areaPower,
            gl: this._showGroupLabels, lh: this._groupLabelHeight,
            parts: geoParts,
        });
        const globalSig = JSON.stringify({
            scheme: this._scheme, maxShock: this._maxShock,
            theme: this._theme, labels: this._showLabels,
            minW: this._labelMinWidth, minH: this._labelMinHeight,
        });
        const sameGeo = geo === this._canvasGeo
            && width === this._canvasWidth && height === this._canvasHeight;
        const sameGlobal = globalSig === this._canvasGlobal;
        if (sameGeo && sameGlobal) {
            for (const strip of labelStrips) {
                ctx.fillStyle = this._theme.background;
                ctx.fillRect(strip.x, strip.y, strip.w, strip.h);
            }
            for (const entry of groupEntries) {
                const rect = entry.rect;
                ctx.strokeStyle = 'rgba(128,128,128,0.45)';
                ctx.lineWidth = 1;
                ctx.strokeRect(rect.x + 0.5, rect.y + 0.5,
                    Math.max(0, rect.w - 1), Math.max(0, rect.h - 1));
                if (entry.labelHeight > 0) {
                    this._drawCanvasGroupLabel(ctx, entry.group,
                        entry.rect, entry.labelHeight);
                }
            }
            this._canvasGroups = groupEntries;
            const changed = tiles.filter((tile) =>
                this._canvasTileState.get(tile.key) !== tile.state);
            if (changed.length === 0) {
                this._canvasTiles = tiles;
                return;
            }
            for (const tile of changed) {
                ctx.fillStyle = this._theme.background;
                ctx.fillRect(tile.rect.x, tile.rect.y, tile.rect.w, tile.rect.h);
                this._drawCanvasTile(ctx, tile.rect, tile.node, pad);
            }
            this._canvasTiles = tiles;
            this._canvasTileState = new Map(
                tiles.map((tile) => [tile.key, tile.state]));
            return;
        }
        ctx.fillStyle = this._theme.background;
        ctx.fillRect(0, 0, width, height);
        for (const entry of groupEntries) {
            const rect = entry.rect;
            ctx.strokeStyle = 'rgba(128,128,128,0.45)';
            ctx.lineWidth = 1;
            ctx.strokeRect(rect.x + 0.5, rect.y + 0.5,
                Math.max(0, rect.w - 1), Math.max(0, rect.h - 1));
            if (entry.labelHeight > 0) {
                this._drawCanvasGroupLabel(ctx, entry.group,
                    entry.rect, entry.labelHeight);
            }
        }
        for (const tile of tiles) {
            this._drawCanvasTile(ctx, tile.rect, tile.node, pad);
        }
        this._canvasGeo = geo;
        this._canvasGlobal = globalSig;
        this._canvasWidth = width;
        this._canvasHeight = height;
        this._canvasTiles = tiles;
        this._canvasGroups = groupEntries;
        this._canvasTileState = new Map(
            tiles.map((tile) => [tile.key, tile.state]));
    }

    private _drawCanvasGroupLabel(ctx: CanvasRenderingContext2D,
                                  group: GroupModel, rect: Rect,
                                  _labelHeight: number): void {
        const total = Math.max(1, group.up + group.down + group.flat);
        const barW = rect.w > 150 ? Math.min(40, rect.w * 0.2) : 0;
        const barX = rect.x + rect.w - barW - 6;
        ctx.fillStyle = this._theme.muted;
        ctx.font = '600 10px -apple-system,"Segoe UI","Microsoft YaHei",Arial,sans-serif';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'top';
        const label = heatmapT('{v1} {v2}{v3}% {v4}只', {
            v1: group.name,
            v2: group.chg >= 0 ? '+' : '',
            v3: group.chg.toFixed(2),
            v4: group.count,
        });
        ctx.fillText(label, rect.x + 5, rect.y + 2,
            Math.max(10, rect.w - 8 - (barW ? barW + 6 : 0)));
        if (barW > 0) {
            const y = rect.y + 6;
            ctx.fillStyle = 'rgba(128,128,128,.28)';
            ctx.fillRect(barX, y, barW, 4);
            const upW = barW * group.up / total;
            const downW = barW * group.down / total;
            ctx.fillStyle = this._theme.positive;
            ctx.fillRect(barX, y, upW, 4);
            ctx.fillStyle = this._theme.negative;
            ctx.fillRect(barX + upW, y, downW, 4);
        }
    }

    private _renderLegend(): void {
        this._legend.textContent = '';
        if (!this._showLegend) {
            this._legend.style.display = 'none';
            return;
        }
        this._legend.style.display = 'flex';
        const lo = document.createElement('span');
        lo.textContent = `-${this._maxShock}%`;
        const bar = document.createElement('span');
        bar.className = 'pylc-heat-legend-bar';
        bar.style.background =
            `linear-gradient(to right, ${this._theme.negative}, ${this._theme.neutral}, ${this._theme.positive})`;
        const hi = document.createElement('span');
        hi.textContent = `+${this._maxShock}%`;
        this._legend.appendChild(lo);
        this._legend.appendChild(bar);
        this._legend.appendChild(hi);
    }

    private _groupModels(): GroupModel[] {
        return this._groups
            .map((group) => ({
                name: group.name,
                nodes: group.items.map((item) => this._toNode(item)),
                metaChg: group.chg_pct,
                metaCount: group.count,
            }))
            .filter((group) => group.nodes.length > 0)
            .map((group) => {
                const total = group.nodes.reduce((sum, node) => sum + node.value, 0);
                const rawTotal = group.nodes.reduce(
                    (sum, node) => sum + (node.rawValue ?? node.value), 0);
                const weighted = rawTotal > 0
                    ? group.nodes.reduce(
                        (sum, node) => sum + node.chg * (node.rawValue ?? node.value), 0)
                        / rawTotal
                    : 0;
                let up = 0;
                let down = 0;
                let flat = 0;
                let limitUp = 0;
                let limitDown = 0;
                let strong: Node | null = null;
                let weak: Node | null = null;
                for (const node of group.nodes) {
                    if (node.chg > 0) up += 1;
                    else if (node.chg < 0) down += 1;
                    else flat += 1;
                    const flags = node.flags || [];
                    if (flags.includes('limit_up')) limitUp += 1;
                    if (flags.includes('limit_down')) limitDown += 1;
                    if (!strong || node.chg > strong.chg) strong = node;
                    if (!weak || node.chg < weak.chg) weak = node;
                }
                return {
                    name: group.name,
                    nodes: group.nodes,
                    total,
                    chg: group.metaChg !== undefined && group.metaChg !== null
                        ? Number(group.metaChg) || 0 : weighted,
                    count: group.metaCount !== undefined && group.metaCount !== null
                        ? Number(group.metaCount) || group.nodes.length
                        : group.nodes.length,
                    up, down, flat, limitUp, limitDown, strong, weak,
                };
            })
            .sort((a, b) => b.total - a.total);
    }

    private _renderGroups(width: number, height: number,
                          groups: GroupModel[] = this._groupModels()): void {
        if (groups.length === 0) {
            return;
        }

        const groupRects: Rect[] = [];
        this._layout(
            groups.map((group) => ({
                symbol: group.name, value: group.total,
                rawValue: group.total, chg: group.chg,
            })),
            0, 0, width, height, groupRects,
        );
        const byName = new Map<string, Rect>();
        for (const rect of groupRects) {
            byName.set(rect.node.symbol, rect);
        }

        const labelHeight = this._showGroupLabels ? this._groupLabelHeight : 0;
        for (const group of groups) {
            const rect = byName.get(group.name);
            if (!rect) {
                continue;
            }
            const box = document.createElement('div');
            box.className = 'pylc-heat-group';
            box.style.left = `${rect.x}px`;
            box.style.top = `${rect.y}px`;
            box.style.width = `${rect.w}px`;
            box.style.height = `${rect.h}px`;
            this._stage.appendChild(box);

            if (labelHeight > 0) {
                const label = document.createElement('div');
                label.className = 'pylc-heat-glabel'
                    + (this._onGroupClick ? ' clickable' : '');
                const nameSpan = document.createElement('span');
                nameSpan.textContent = group.name;
                label.appendChild(nameSpan);
                const chgSpan = document.createElement('span');
                chgSpan.className = `pylc-heat-gchg ${group.chg >= 0 ? 'up' : 'down'}`;
                chgSpan.textContent = `${group.chg >= 0 ? '+' : ''}${group.chg.toFixed(2)}%`;
                label.appendChild(chgSpan);
                if (group.count > 0) {
                    const countSpan = document.createElement('span');
                    countSpan.style.marginLeft = '4px';
                    countSpan.textContent = heatmapT('{v1}只', { v1: group.count });
                    label.appendChild(countSpan);
                    const breadth = document.createElement('span');
                    breadth.className = 'pylc-heat-gbreadth';
                    breadth.title = heatmapT('涨 {v1} · 跌 {v2} · 平 {v3}', {
                        v1: group.up, v2: group.down, v3: group.flat,
                    });
                    const total = Math.max(1, group.up + group.down + group.flat);
                    const up = document.createElement('i');
                    up.className = 'up';
                    up.style.width = `${group.up / total * 100}%`;
                    const down = document.createElement('i');
                    down.className = 'down';
                    down.style.width = `${group.down / total * 100}%`;
                    breadth.append(up, down);
                    label.appendChild(breadth);
                }
                if (this._tooltip) {
                    label.addEventListener('mouseenter', (event) =>
                        this._showGroupTip(group, event));
                    label.addEventListener('mousemove', (event) => this._moveTip(event));
                    label.addEventListener('mouseleave', () =>
                        this._scheduleHideTip());
                }
                if (this._onGroupClick) {
                    label.title = heatmapT('点击下钻');
                    label.addEventListener('click', (event) => {
                        event.stopPropagation();
                        this._hideTip();
                        this._onGroupClick?.(group.name);
                    });
                }
                if (this._onGroupContextMenu) {
                    label.addEventListener('contextmenu', (event) => {
                        event.preventDefault();
                        event.stopPropagation();
                        this._hideTip();
                        this._onGroupContextMenu?.(group.name, event);
                    });
                }
                box.appendChild(label);
            }

            const inner: Rect[] = [];
            this._layout(group.nodes,
                         rect.x + 1, rect.y + labelHeight + 1,
                         Math.max(1, rect.w - 2), Math.max(1, rect.h - labelHeight - 2),
                         inner);
            this._drawTiles(inner);
        }
    }

    private _drawTiles(rects: Rect[]): void {
        const pad = this._padding;
        const query = this._query.trim().toLowerCase();
        const fragment = document.createDocumentFragment();
        for (const rect of rects) {
            const node = rect.node;
            const tile = document.createElement('div');
            const classes = ['pylc-heat-tile'];
            const flags = node.flags || [];
            if (flags.includes('limit_up')) classes.push('flag-limit-up');
            if (flags.includes('limit_down')) classes.push('flag-limit-down');
            if (flags.includes('suspended')) classes.push('flag-suspended');
            if (node.pos) classes.push('held');
            if (this._marked.has(node.symbol)) classes.push('marked');
            if (this._isSelected(node.symbol)) classes.push('selected');
            if (this._alerted.has(node.symbol)) classes.push('alerted');
            if (query) {
                const hay = `${node.symbol} ${node.name || ''}`.toLowerCase();
                classes.push(hay.includes(query) ? 'match' : 'dim');
            }
            tile.className = classes.join(' ');
            tile.style.left = `${rect.x}px`;
            tile.style.top = `${rect.y}px`;
            tile.style.width = `${Math.max(0, rect.w - pad)}px`;
            tile.style.height = `${Math.max(0, rect.h - pad)}px`;
            tile.style.background = this._heatColor(node.chg);

            if (this._showLabels) {
                const innerW = rect.w - pad;
                const innerH = rect.h - pad;
                if (innerW >= this._labelMinWidth && innerH >= this._labelMinHeight) {
                    const showChange = innerH >= this._labelMinHeight * 1.9;
                    const fontSize = Math.max(9, Math.min(16,
                        Math.round(Math.min(innerW / 6, innerH / 3.2))));
                    const showName = innerW >= 64 && innerH >= 34
                        && !!node.name && node.name !== node.symbol;
                    const symbol = document.createElement('div');
                    symbol.className = showName ? 'pylc-heat-name' : 'pylc-heat-sym';
                    symbol.style.fontSize = `${fontSize}px`;
                    symbol.textContent = showName ? String(node.name) : node.symbol;
                    symbol.title = node.name ? `${node.symbol} ${node.name}` : node.symbol;
                    tile.appendChild(symbol);
                    if (showChange) {
                        const change = document.createElement('div');
                        change.className = 'pylc-heat-chg';
                        change.style.fontSize = `${Math.max(8, fontSize - 3)}px`;
                        change.textContent = `${node.chg >= 0 ? '+' : ''}${node.chg.toFixed(2)}%`;
                        tile.appendChild(change);
                    }
                }
            }
            const badgeText = flags.includes('suspended') ? heatmapT('停')
                : flags.includes('limit_up') ? heatmapT('涨')
                    : flags.includes('limit_down') ? heatmapT('跌') : '';
            if (badgeText) {
                const badge = document.createElement('span');
                badge.className = 'pylc-heat-badge';
                badge.textContent = badgeText;
                tile.appendChild(badge);
            }
            if (node.pos) {
                const held = document.createElement('span');
                held.className = 'pylc-heat-held';
                held.textContent = heatmapT('持');
                tile.appendChild(held);
                if (node.pos.cost && typeof node.pos.pnl_pct === 'number') {
                    const line = document.createElement('div');
                    line.className = 'pylc-heat-posline';
                    line.style.background = node.pos.pnl_pct >= 0
                        ? this._theme.positive : this._theme.negative;
                    line.style.width = `${
                        Math.min(100, Math.max(8, Math.abs(node.pos.pnl_pct) * 10))
                    }%`;
                    tile.appendChild(line);
                }
            }
            if (this._tooltip) {
                tile.addEventListener('mouseenter', (event) => this._showTip(node, event));
                tile.addEventListener('mousemove', (event) => this._moveTip(event));
                tile.addEventListener('mouseleave', () =>
                    this._scheduleHideTip());
            }
            tile.addEventListener('click', (event) =>
                this._select(node.symbol, event));
            tile.addEventListener('dblclick', (event) => {
                event.preventDefault();
                this._onItemDoubleClick?.(node.symbol);
            });
            if (this._onItemContextMenu) {
                tile.addEventListener('contextmenu', (event) => {
                    event.preventDefault();
                    this._hideTip();
                    this._onItemContextMenu?.(node.symbol, event);
                });
            }
            fragment.appendChild(tile);
        }
        this._stage.appendChild(fragment);
    }

    private _showGroupTip(group: {
        name: string; chg: number; count: number; up: number; down: number;
        flat: number; limitUp: number; limitDown: number;
        strong: Node | null; weak: Node | null;
    }, event: MouseEvent): void {
        const sign = group.chg >= 0 ? '+' : '';
        const cls = group.chg >= 0 ? 'up' : 'down';
        const stats = [
            heatmapT('上涨 {v1}', { v1: group.up }),
            heatmapT('下跌 {v1}', { v1: group.down }),
            heatmapT('平盘 {v1}', { v1: group.flat }),
        ];
        if (group.limitUp) stats.push(heatmapT('涨停 {v1}', { v1: group.limitUp }));
        if (group.limitDown) stats.push(heatmapT('跌停 {v1}', { v1: group.limitDown }));
        const strong = group.strong
            ? `<div>${heatmapT('最强 {v1}', { v1: group.strong.symbol })} `
                + `<span class="up">${group.strong.chg >= 0 ? '+' : ''}`
                + `${group.strong.chg.toFixed(2)}%</span></div>`
            : '';
        const weak = group.weak
            ? `<div>${heatmapT('最弱 {v1}', { v1: group.weak.symbol })} `
                + `<span class="down">${group.weak.chg >= 0 ? '+' : ''}`
                + `${group.weak.chg.toFixed(2)}%</span></div>`
            : '';
        this._tip.innerHTML =
            `<div><b>${group.name}</b> · ${heatmapT('{v1}只', { v1: group.count })}</div>` +
            `<div class="${cls}">${heatmapT('加权 {v1}{v2}%', {
                v1: sign, v2: group.chg.toFixed(2),
            })}</div>` +
            `<div>${stats.join(' · ')}</div>` + strong + weak +
            (this._onGroupClick
                ? `<div style="opacity:.7">${heatmapT('点击标签下钻')}</div>` : '');
        this._tip.style.pointerEvents = '';
        this._tip.style.display = 'block';
        this._moveTip(event);
    }

    private _showTip(node: Node, event: MouseEvent): void {
        const cls = node.chg >= 0 ? 'up' : 'down';
        const sign = node.chg >= 0 ? '+' : '';
        const name = node.name && node.name !== node.symbol
            ? `<div>${node.name}</div>` : '';
        const pos = node.pos;
        let posLine = '';
        if (pos) {
            const pnl = Number(pos.pnl_pct);
            const pnlText = Number.isFinite(pnl)
                ? ` · <span class="${pnl >= 0 ? 'up' : 'down'}">`
                    + `${pnl >= 0 ? '+' : ''}${pnl.toFixed(2)}%</span>`
                : '';
            const profit = Number(pos.profit);
            const profitText = Number.isFinite(profit) && profit
                ? ` · ${heatmapT('盈亏 {v1}', { v1: profit.toLocaleString('en-US') })}`
                : '';
            const sideText = heatmapT(String(pos.side || '多'));
            posLine = `<div>${heatmapT('持仓 {v1} {v2}手', {
                v1: sideText, v2: pos.qty ?? 0,
            })} · ${heatmapT('成本 {v1}', { v1: pos.cost ?? 0 })}${pnlText}${profitText}</div>`;
        }
        const rule = node.rule;
        let ruleLine = '';
        if (rule) {
            const sourceLabels: Record<string, string> = {
                market: heatmapT('市场默认'), industry: heatmapT('行业规则'),
                bucket: heatmapT('分组规则'), group: heatmapT('自选规则'),
            };
            const source = String(rule.source || '');
            const sourceLabel = sourceLabels[source] || source || heatmapT('规则');
            const key = String(rule.key || '');
            const name = String(rule.name || key || '');
            const count = Number(rule.count || 0);
            const pct = Number(rule.pct || 0);
            const ratio = Number(rule.ratio || 0);
            const threshold = [
                pct > 0 ? `${pct}%` : '',
                ratio > 0 ? heatmapT('放量{v1}倍', { v1: ratio }) : '',
            ].filter(Boolean).join(' / ') || heatmapT('关闭');
            const clickable = !!this._onRuleClick;
            const listClickable = !!this._onRuleListClick && count > 0;
            const hitLabel = getAppLanguage() === 'en'
                ? heatmapT('命中 {v1} 个', { v1: count })
                : `命中 ${count} 个`;
            const countHtml = count > 0
                ? (listClickable
                    ? ` · <span class="rule-hit-link" style="pointer-events:auto;`
                        + 'cursor:pointer;text-decoration:underline dotted" '
                        + `title="${heatmapT('点击查看同规则标的列表')}">`
                        + `${hitLabel}</span>`
                    : ` · ${hitLabel}`)
                : '';
            ruleLine = `<div class="rule-line"`
                + (clickable
                    ? ' style="pointer-events:auto;cursor:pointer;'
                        + 'text-decoration:underline dotted" '
                        + `title="${heatmapT('点击定位到审计记录')}"`
                    : '')
                + `>${heatmapT('规则 {v1}', { v1: escapeHtml(sourceLabel) })}`
                + (name && name !== sourceLabel
                    ? ` · ${escapeHtml(name)}` : '')
                + countHtml
                + ` · ${escapeHtml(threshold)}`
                + (rule.highlighted ? ` · ${heatmapT('已高亮')}` : '')
                + (rule.filtered ? ` · ${heatmapT('已筛选')}` : '')
                + (clickable
                    ? ` · ${heatmapT('点击查看审计（Shift 只看 / Alt 高亮）')}` : '')
                + '</div>';
        }
        this._tip.innerHTML =
            `<div><b>${node.symbol}</b></div>${name}` +
            `<div>${this._weightLabel()} ${this._formatWeight(node.rawValue ?? node.value)}</div>` +
            `<div class="${cls}">${sign}${node.chg.toFixed(2)}%</div>` + posLine +
            ruleLine;
        this._tip.style.pointerEvents = rule
            && (this._onRuleClick || this._onRuleListClick) ? 'auto' : '';
        this._tip.style.display = 'block';
        if (rule && this._onRuleClick) {
            const line = this._tip.querySelector<HTMLElement>('.rule-line');
            line?.addEventListener('click', (clickEvent) => {
                clickEvent.stopPropagation();
                this._hideTip();
                this._onRuleClick?.(node.symbol, rule, clickEvent);
            });
        }
        if (rule && this._onRuleListClick) {
            const hitLink = this._tip.querySelector<HTMLElement>(
                '.rule-hit-link');
            hitLink?.addEventListener('click', (clickEvent) => {
                clickEvent.stopPropagation();
                this._hideTip();
                this._onRuleListClick?.(node.symbol, rule);
            });
        }
        this._moveTip(event);
    }

    private _scheduleHideTip(): void {
        if (this._tipHideTimer !== undefined) {
            window.clearTimeout(this._tipHideTimer);
        }
        this._tipHideTimer = window.setTimeout(() => {
            this._tipHideTimer = undefined;
            if (!this._tipHover) this._hideTip();
        }, 180);
    }

    private _moveTip(event: MouseEvent): void {
        if (this._tip.style.display !== 'block') {
            return;
        }
        const offset = 14;
        const rect = this._tip.getBoundingClientRect();
        let left = event.clientX + offset;
        let top = event.clientY + offset;
        if (left + rect.width > window.innerWidth) {
            left = event.clientX - rect.width - offset;
        }
        if (top + rect.height > window.innerHeight) {
            top = event.clientY - rect.height - offset;
        }
        this._tip.style.left = `${Math.max(0, left)}px`;
        this._tip.style.top = `${Math.max(0, top)}px`;
    }

    private _hideTip(): void {
        if (this._tipHideTimer !== undefined) {
            window.clearTimeout(this._tipHideTimer);
            this._tipHideTimer = undefined;
        }
        this._tipHover = false;
        this._tip.style.display = 'none';
        this._tip.style.pointerEvents = '';
    }

    /** Scale the weights so their areas fill the rectangle, then squarify. */
    private _layout(
        nodes: Array<{ symbol: string; name?: string; value: number; chg: number }>,
        x: number, y: number, w: number, h: number, out: Rect[],
    ): void {
        if (nodes.length === 0 || w <= 0 || h <= 0) {
            return;
        }
        const sorted = nodes
            .map((node) => ({ node, value: Math.max(0.0001, node.value) }))
            .sort((a, b) => b.value - a.value);
        const total = sorted.reduce((sum, entry) => sum + entry.value, 0);
        if (total <= 0) {
            return;
        }
        const scale = (w * h) / total;
        const children: Child[] = sorted.map((entry) => ({
            node: entry.node, area: entry.value * scale,
        }));
        this._squarify(children, x, y, w, h, out);
    }

    /** Squarified treemap (Bruls et al.): greedy rows along the shorter side. */
    private _squarify(
        children: Child[], x: number, y: number, w: number, h: number, out: Rect[],
    ): void {
        let remaining = children;
        let rx = x, ry = y, rw = w, rh = h;
        while (remaining.length > 0 && rw > 0.0001 && rh > 0.0001) {
            const short = Math.min(rw, rh);
            let row: Child[] = [];
            let rowArea = 0;
            let best = Infinity;
            while (remaining.length > 0) {
                const candidate = remaining[0];
                const nextArea = rowArea + candidate.area;
                const candidateRow = row.concat([candidate]);
                const nextWorst = this._worst(candidateRow, nextArea, short);
                if (row.length === 0 || nextWorst <= best) {
                    row = candidateRow;
                    rowArea = nextArea;
                    best = nextWorst;
                    remaining = remaining.slice(1);
                } else {
                    break;
                }
            }
            if (row.length === 0) {
                break;
            }
            if (rw >= rh) {
                const rowWidth = rowArea / rh;
                let cursor = ry;
                for (const child of row) {
                    const childHeight = rowWidth > 0 ? child.area / rowWidth : 0;
                    out.push({ node: child.node, x: rx, y: cursor, w: rowWidth, h: childHeight });
                    cursor += childHeight;
                }
                rx += rowWidth;
                rw -= rowWidth;
            } else {
                const rowHeight = rowArea / rw;
                let cursor = rx;
                for (const child of row) {
                    const childWidth = rowHeight > 0 ? child.area / rowHeight : 0;
                    out.push({ node: child.node, x: cursor, y: ry, w: childWidth, h: rowHeight });
                    cursor += childWidth;
                }
                ry += rowHeight;
                rh -= rowHeight;
            }
        }
    }

    private _worst(row: Child[], area: number, short: number): number {
        if (area <= 0) {
            return Infinity;
        }
        let maxArea = 0;
        let minArea = Infinity;
        for (const child of row) {
            if (child.area > maxArea) maxArea = child.area;
            if (child.area < minArea) minArea = child.area;
        }
        const s2 = short * short;
        const a2 = area * area;
        return Math.max((s2 * maxArea) / a2, a2 / (s2 * minArea));
    }

    private _select(symbol: string, event?: MouseEvent): void {
        if (this.callbackName) {
            emitCallback(this.callbackName, symbol);
            return;
        }
        if (this._onItemClick) {
            this._onItemClick(symbol, event);
        }
    }
}
