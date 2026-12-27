/** ChartBottomBar — Talyx 风格图表底部状态条 ✓
 *
 * 周期快捷（1M/3M/5M/15M/30M/1H/2H/4H/1D + 全部）、时钟+时区、
 * 坐标模式（% / 对数 / 实际对数 / 普通）和复权入口；实时 / 本地图表共用。
 */
import { ICON_PANEL } from './icons';
import { showMenuBelow } from './menu';
import { normalizeChartTimezone, timezoneOffsetLabel } from './chart-timezone';

/** 前往数据位置（日历图标）✓ */
const ICON_GOTO_POSITION = '<svg viewBox="0 0 16 16" width="14" height="14" '
    + 'fill="none" stroke="currentColor" stroke-width="1.15" '
    + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<rect x="2.5" y="3.5" width="11" height="10" rx="2"></rect>'
    + '<path d="M5.2 2v3M10.8 2v3M2.5 6.4h11"></path>'
    + '</svg>';

// ★ 底栏周期按钮 = **数字 + 大写字母**（用户 2026-12-24）：
//   1分 → 1M、1时 → 1H、1天 → 1D（M=分钟 / H=小时 / D=天 ✓）
const CYCLE_BUTTONS: Array<{ cycle: number; label: string }> = [
    { cycle: 60, label: '1M' },
    { cycle: 180, label: '3M' },
    { cycle: 300, label: '5M' },
    { cycle: 900, label: '15M' },
    { cycle: 1800, label: '30M' },
    { cycle: 3600, label: '1H' },
    { cycle: 7200, label: '2H' },
    { cycle: 14400, label: '4H' },
    { cycle: 86400, label: '1D' },
];

export interface ChartBottomBarOptions {
    onRange?: (key: string) => void;
    /** 前往数据位置：0 / 10 / … / 90（百分比，按已加载的 K 线根数定位）✓ */
    onGotoPercent?: (percent: number) => void;
    /**
     * 「前往数据位置」菜单用：当前格（鼠标最后点的那格）已加载多少根、
     * 可见范围左边缘现在在哪（百分比）；没有数据 → `total: 0` ✓
     */
    gotoState?: () => { total: number; percent: number };
    onCycle?: (cycle: number) => void;
    /** 本地图表：点击周期按钮先等后端确认再高亮 ✓ */
    deferCycleActive?: boolean;
    onPriceMode?: (mode: 'normal' | 'log' | 'real-log' | 'percent') => void;
    onAdjustment?: (mode: 'none' | 'qfq' | 'hfq') => void;
    onToast?: (level: string, text: string) => void;
    onDock?: () => void;
    onDockHover?: () => void;
}

function pad2(value: number): string {
    return String(value).padStart(2, '0');
}

function timezoneLabel(timeZone = ''): string {
    if (timeZone) return timezoneOffsetLabel(timeZone, new Date());
    const offset = -new Date().getTimezoneOffset() / 60;
    if (!Number.isFinite(offset) || offset === 0) return 'UTC';
    const sign = offset > 0 ? '+' : '';
    const text = Number.isInteger(offset) ? String(offset)
        : offset.toFixed(1);
    return `UTC${sign}${text}`;
}

function nowLabel(timeZone = ''): string {
    const now = new Date();
    if (timeZone) {
        try {
            const fmt = new Intl.DateTimeFormat('en-GB', {
                timeZone, hour: '2-digit', minute: '2-digit',
                second: '2-digit', hourCycle: 'h23',
            });
            const parts: Record<string, string> = {};
            for (const part of fmt.formatToParts(now)) {
                if (part.type !== 'literal') parts[part.type] = part.value;
            }
            return `${parts.hour || '00'}:${parts.minute || '00'}:`
                + `${parts.second || '00'} ${timezoneLabel(timeZone)}`;
        } catch { /* 非法时区 → 回退本地时钟 */ }
    }
    return `${pad2(now.getHours())}:${pad2(now.getMinutes())}:`
        + `${pad2(now.getSeconds())} ${timezoneLabel()}`;
}

export class ChartBottomBar {
    readonly element: HTMLDivElement;
    private readonly rangeButtons = new Map<string, HTMLButtonElement>();
    private readonly cycleButtons = new Map<number, HTMLButtonElement>();
    private readonly cycleBaseTitles = new Map<number, string>();
    private readonly modeButtons = new Map<string, HTMLButtonElement>();
    private readonly clock: HTMLSpanElement;
    private readonly dockBtn: HTMLButtonElement;
    private readonly adjustButton: HTMLButtonElement;
    private readonly timer: number;
    private priceMode = 'normal';
    private adjustMode: 'none' | 'qfq' | 'hfq' = 'none';
    private adjustAvailable = true;
    private cycleMin = 0;
    private cycleReady = true;
    private timeZone = '';

    constructor(options: ChartBottomBarOptions = {}) {
        this.element = document.createElement('div');
        this.element.className = 'desk-chart-bottom';

        const rangeWrap = document.createElement('div');
        rangeWrap.className = 'desk-bottom-ranges';
        for (let index = 0; index < CYCLE_BUTTONS.length; index += 1) {
            const item = CYCLE_BUTTONS[index];
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'desk-range-btn desk-cycle-btn';
            button.dataset.cycle = String(item.cycle);
            button.textContent = item.label;
            const baseTitle = `切换周期为 ${item.label}（只作用于当前鼠标最后点击的图表）`
                + `（Alt+${index + 1}）`;
            button.title = baseTitle;
            this.cycleBaseTitles.set(item.cycle, baseTitle);
            button.addEventListener('click', () => {
                if (button.disabled) return;
                if (!options.deferCycleActive) this.setActiveCycle(item.cycle);
                options.onCycle?.(item.cycle);
            });
            this.cycleButtons.set(item.cycle, button);
            rangeWrap.appendChild(button);
        }
        const allButton = document.createElement('button');
        allButton.type = 'button';
        allButton.className = 'desk-range-btn desk-all-btn';
        allButton.textContent = '全部';
        allButton.title = '显示全部 K 线（只作用于当前鼠标最后点击的图表）（Alt+0）';
        allButton.addEventListener('click', () => {
            this.setActiveRange('ALL');
            options.onRange?.('ALL');
        });
        this.rangeButtons.set('ALL', allButton);
        rangeWrap.appendChild(allButton);

        // ★ 「前往」图标按钮放在「全部」右边：按数据位置 0%~90% 跳转 ✓
        const gotoButton = document.createElement('button');
        gotoButton.type = 'button';
        gotoButton.className = 'desk-bottom-btn desk-goto-btn';
        gotoButton.innerHTML = ICON_GOTO_POSITION;
        gotoButton.setAttribute('aria-label', '前往数据位置');
        gotoButton.addEventListener('click', () => {
            const state = options.gotoState?.() || { total: 0, percent: -1 };
            const total = Math.max(0, Math.round(Number(state.total) || 0));
            gotoButton.title = total
                ? `前往数据位置（已加载 ${total} 根，现在在 ${state.percent}% 附近）`
                : '前往数据位置（当前图表还没有 K 线数据）';
            if (!total) {
                showMenuBelow(gotoButton, [
                    { label: '当前图表还没有 K 线数据', disabled: true },
                ]);
                return;
            }
            const items = Array.from({ length: 10 }, (_item, index) => {
                const percent = index * 10;
                const here = Math.abs(percent - Number(state.percent)) < 5;
                return {
                    label: `${here ? '✓ ' : ''}${percent}%`,
                    title: percent === 0
                        ? `可见范围最左边为已加载数据的第一根 K 线`
                          + `（共 ${total} 根）`
                        : `可见范围最左边位于已加载数据（${total} 根）`
                          + ` ${percent}% 位置`,
                    run: () => options.onGotoPercent?.(percent),
                };
            });
            showMenuBelow(gotoButton, items);
        });
        gotoButton.title = '前往数据位置（0%–90%，按当前图表已加载的数据定位）';
        rangeWrap.appendChild(gotoButton);

        // ★ 「交易 / 编辑器」按钮放在「全部」右边（用户要求 ✓）
        const dockButton = document.createElement('button');
        dockButton.type = 'button';
        dockButton.className = 'desk-bottom-btn desk-dock-btn';
        dockButton.innerHTML = ICON_PANEL;
        dockButton.title
            = '交易 / 编辑器：显示 / 隐藏下方「交易账户 / 运行日志 / 代码」面板';
        dockButton.setAttribute('aria-pressed', 'false');
        dockButton.addEventListener('click', () => options.onDock?.());
        dockButton.addEventListener('pointerenter',
            () => options.onDockHover?.());
        this.dockBtn = dockButton;
        rangeWrap.appendChild(dockButton);

        const spacer = document.createElement('span');
        spacer.className = 'desk-bottom-spacer';

        this.clock = document.createElement('span');
        this.clock.className = 'desk-bottom-clock';
        this.clock.textContent = nowLabel();
        this.clock.title = '本地时间 / 时区';

        const modeWrap = document.createElement('div');
        modeWrap.className = 'desk-bottom-modes';
        const addMode = (mode: 'normal' | 'log' | 'real-log' | 'percent',
                         label: string, title: string): void => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'desk-bottom-btn';
            button.dataset.mode = mode;
            button.textContent = label;
            button.title = title;
            button.addEventListener('click', () => {
                this.setPriceMode(mode);
                options.onPriceMode?.(mode);
            });
            this.modeButtons.set(mode, button);
            modeWrap.appendChild(button);
        };
        addMode('percent', '%', '百分比坐标');
        addMode('log', '对数', '对数坐标');
        addMode('real-log', '实际对数', '实际对数坐标（OHLC 取对数后按普通坐标显示）');
        addMode('normal', '普通', '普通坐标（线性）');

        this.adjustButton = document.createElement('button');
        this.adjustButton.type = 'button';
        this.adjustButton.className = 'desk-bottom-btn';
        this.adjustButton.textContent = '复权';
        this.adjustButton.title = '价格复权（不复权 / 前复权 / 后复权）';
        this.adjustButton.addEventListener('click', () => {
            if (!this.adjustAvailable) {
                showMenuBelow(this.adjustButton, [
                    { label: '当前品种 / 数据源不支持复权', disabled: true },
                ]);
                return;
            }
            const entries: Array<['none' | 'qfq' | 'hfq', string]> = [
                ['none', '不复权'], ['qfq', '前复权'], ['hfq', '后复权'],
            ];
            showMenuBelow(this.adjustButton,
                entries.map(([mode, label]) => ({
                    label: `${mode === this.adjustMode ? '✓ ' : ''}${label}`,
                    run: () => {
                        this.setAdjustment(mode);
                        options.onAdjustment?.(mode);
                    },
                })));
        });
        modeWrap.appendChild(this.adjustButton);

        this.element.append(rangeWrap, spacer, this.clock, modeWrap);
        this.setPriceMode('normal');
        this.timer = window.setInterval(() => {
            this.clock.textContent = nowLabel(this.timeZone);
        }, 1000);
        void options.onToast;
    }

    /** 跟随当前图表的显示时区（底栏时钟 / 悬浮提示）✓ */
    setTimezone(timeZone: string): void {
        const next = normalizeChartTimezone(timeZone);
        if (next === this.timeZone) return;
        this.timeZone = next;
        this.clock.textContent = nowLabel(this.timeZone);
        this.clock.title = `图表时区：${this.timeZone} (${timezoneLabel(this.timeZone)})`;
    }

    setActiveRange(key: string): void {
        const target = String(key || '').toUpperCase();
        if (target === 'ALL') {
            this.cycleButtons.forEach((button) => button.classList.remove('on'));
        }
        this.rangeButtons.forEach((button, name) => {
            button.classList.toggle('on', name === target);
        });
    }

    /** 本地图表：按数据原始周期禁用低于它的周期按钮 ✓
     * `ready=false`（尚未加载数据）时全部禁用；成功拿到重采样数据后才启用 ✓ */
    setCycleMin(minCycle: number, ready = true): void {
        this.cycleMin = Math.max(0, Number(minCycle) || 0);
        this.cycleReady = !!ready;
        this.cycleButtons.forEach((button, cycle) => {
            const below = this.cycleMin > 0 && cycle < this.cycleMin;
            const disabled = !this.cycleReady || below;
            button.disabled = disabled;
            button.classList.toggle('desk-tool-disabled', disabled);
            const label = CYCLE_BUTTONS.find((item) => item.cycle === cycle)?.label
                || `${cycle}秒`;
            button.title = !this.cycleReady
                ? `周期：${label}（本地图表：等待数据加载）`
                : (below
                    ? `周期：${label}（低于本地数据周期，不可用）`
                    : (this.cycleBaseTitles.get(cycle)
                        || `切换周期为 ${label}`));
        });
    }

    /** 选中当前格周期（只高亮对应周期按钮，不影响其它格 ✓） */
    setActiveCycle(cycle: number): void {
        const value = Number(cycle) || 0;
        this.rangeButtons.forEach((button) => button.classList.remove('on'));
        this.cycleButtons.forEach((button, name) => {
            button.classList.toggle('on', name === value);
        });
    }

    /** 手动缩放 → 取消「全部」高亮；周期按钮保持当前周期 ✓ */
    clearActiveRange(): void {
        this.rangeButtons.forEach((button) => button.classList.remove('on'));
    }

    /** 底栏「交易 / 编辑器」按钮（供页面同步状态 ✓） */
    get dockButton(): HTMLButtonElement {
        return this.dockBtn;
    }

    setDockActive(active: boolean): void {
        this.dockBtn.classList.toggle('on', !!active);
        this.dockBtn.setAttribute('aria-pressed', active ? 'true' : 'false');
    }

    setAdjustment(mode: string): void {
        const clean = mode === 'qfq' ? 'qfq' : (mode === 'hfq' ? 'hfq' : 'none');
        this.adjustMode = clean;
        this.adjustButton.classList.toggle('on', clean !== 'none');
        const label = clean === 'qfq' ? '前复权'
            : (clean === 'hfq' ? '后复权' : '不复权');
        this.adjustButton.title = `价格复权：${label}`;
    }

    setAdjustmentAvailable(available: boolean, reason = ''): void {
        this.adjustAvailable = !!available;
        this.adjustButton.disabled = !this.adjustAvailable;
        this.adjustButton.title = this.adjustAvailable
            ? '价格复权：不复权 / 前复权 / 后复权'
            : (reason || '复权：仅实时股票图表可用');
    }

    setPriceMode(mode: string): void {
        const clean = mode === 'percent' ? 'percent'
            : (mode === 'log' ? 'log'
                : (mode === 'real-log' ? 'real-log' : 'normal'));
        this.priceMode = clean;
        this.modeButtons.forEach((button, name) => {
            button.classList.toggle('on', name === clean);
        });
    }

    get currentPriceMode(): string {
        return this.priceMode;
    }

    destroy(): void {
        window.clearInterval(this.timer);
    }
}
