/** TradingView 指标组设置：参数全局，线型/显示/坐标轴按 line tabs ✓ */
import { pickerPalette, themeMode, themeTokens } from './theme';
import {
    ensureIndicatorSettingsStyle, LINE_COLORS, LINE_STYLES, LINE_WIDTHS,
    type IndicatorStyleState, type ParamMeta,
} from './indicator-settings';

export interface GroupLine {
    key: string;
    label: string;
    state: IndicatorStyleState;
}

export interface GroupSettingsHooks {
    onApply: (params: Record<string, unknown>, lines: GroupLine[],
              overlay: boolean) => void;
    onDelete: () => void;
    onColorPreview?: (lineKey: string, color: string) => void;
}

function paletteOf(theme: string): Record<string, string> {
    const tokens = themeTokens(theme);
    if (tokens.id === 'solarized-light') {
        return {
            bg: tokens.panel, text: tokens.text, muted: tokens.muted,
            border: tokens.border, input: tokens.bg, accent: tokens.accent,
        };
    }
    return pickerPalette(theme, PALS[themeMode(theme)]);
}

let current: HTMLDivElement | null = null;

export function closeIndicatorGroupSettings(): void {
    current?.remove();
    current = null;
}

const PALS = {
    dark: { bg: '#161a20', text: '#d8d9db', muted: '#8b93a1',
            border: '#262c36', input: '#0f1115', accent: '#2962ff' },
    light: { bg: '#ffffff', text: '#1f2329', muted: '#6b7280',
             border: '#e3e6ea', input: '#f6f7f9', accent: '#1a73e8' },
};

export function openIndicatorGroupSettings(
        anchor: HTMLElement | null, title: string,
        params: Record<string, unknown>,
        lines: GroupLine[], hooks: GroupSettingsHooks,
        theme: string = 'graphite',
        paramMeta: Record<string, ParamMeta> = {}): void {
    ensureIndicatorSettingsStyle();
    closeIndicatorGroupSettings();
    const box = document.createElement('div');
    box.className = 'desk-is';
    const pal = paletteOf(theme);
    for (const [key, value] of Object.entries(pal)) {
        box.style.setProperty(`--is-${key}`, value);
    }
    const titleRow = document.createElement('div');
    titleRow.className = 'desk-is-title';
    titleRow.innerHTML = `<span>${title} 指标参数</span>`;
    const close = document.createElement('button');
    close.className = 'desk-is-close';
    close.textContent = '✕';
    close.addEventListener('click', () => closeIndicatorGroupSettings());
    titleRow.appendChild(close);
    box.appendChild(titleRow);

    // 参数（所有线共用）
    const inputs = new Map<string, HTMLInputElement>();
    const kinds = new Map<string, string>();
    const paramNames = Object.keys(params || {});
    if (paramNames.length) {
        const group = document.createElement('div');
        group.className = 'desk-is-group';
        group.textContent = '参数';
        box.appendChild(group);
        for (const name of paramNames) {
            const value = params[name];
            const row = document.createElement('label');
            row.className = 'desk-is-row';
            const label = document.createElement('span');
            label.className = 'desk-is-label';
            label.textContent = name;
            const input = document.createElement('input');
            input.className = 'desk-is-input';
            input.value = String(value ?? '');
            const meta = paramMeta[name] || {};
            if (typeof value === 'number') {
                input.type = 'number';
                if (meta.min !== undefined) input.min = String(meta.min);
                if (meta.max !== undefined) input.max = String(meta.max);
                input.step = String(meta.step ?? 1);
            }
            kinds.set(name, typeof value === 'number' ? 'number'
                : (typeof value === 'boolean' ? 'bool' : 'str'));
            inputs.set(name, input);
            row.append(label, input);
            box.appendChild(row);
        }
    }

    // 线 tabs
    let active = 0;
    const tabBar = document.createElement('div');
    tabBar.className = 'desk-is-line-tabs';
    box.appendChild(tabBar);

    // 样式 / 显示 / 坐标轴控件
    const styleGroup = document.createElement('div');
    styleGroup.className = 'desk-is-group';
    styleGroup.textContent = '样式';
    box.appendChild(styleGroup);
    const styleRow = document.createElement('div');
    styleRow.className = 'desk-is-row';
    const styleLabel = document.createElement('span');
    styleLabel.className = 'desk-is-label';
    styleLabel.textContent = '线型 / 线宽';
    const styleSelect = document.createElement('select');
    styleSelect.className = 'desk-is-select';
    styleSelect.style.width = '66px';
    for (const [label, value] of LINE_STYLES) {
        const option = document.createElement('option');
        option.value = String(value); option.textContent = label;
        styleSelect.appendChild(option);
    }
    const widthSelect = document.createElement('select');
    widthSelect.className = 'desk-is-select';
    widthSelect.style.width = '42px';
    for (const width of LINE_WIDTHS) {
        const option = document.createElement('option');
        option.value = String(width); option.textContent = String(width);
        widthSelect.appendChild(option);
    }
    styleRow.append(styleLabel, styleSelect, widthSelect);
    box.appendChild(styleRow);

    const colors = document.createElement('div');
    colors.className = 'desk-is-colors';
    let chosen = LINE_COLORS[0];
    for (const color of LINE_COLORS) {
        const chip = document.createElement('span');
        chip.className = 'desk-is-color';
        chip.style.background = color;
        chip.dataset.color = color;
        chip.title = color;
        chip.addEventListener('click', () => {
            chosen = color;
            colors.querySelectorAll('.desk-is-color')
                .forEach((node) => node.classList.remove('on'));
            chip.classList.add('on');
            hooks.onColorPreview?.(lines[active].key, chosen);
        });
        colors.appendChild(chip);
    }
    box.appendChild(colors);

    const showGroup = document.createElement('div');
    showGroup.className = 'desk-is-group';
    showGroup.textContent = '显示';
    box.appendChild(showGroup);
    const visible = document.createElement('input');
    visible.type = 'checkbox';
    const visibleRow = document.createElement('label');
    visibleRow.className = 'desk-is-row';
    const visibleLabel = document.createElement('span');
    visibleLabel.className = 'desk-is-label';
    visibleLabel.textContent = '显示该指标';
    visibleRow.append(visibleLabel, visible);
    box.appendChild(visibleRow);

    const axisGroup = document.createElement('div');
    axisGroup.className = 'desk-is-group';
    axisGroup.textContent = '坐标轴';
    box.appendChild(axisGroup);
    const axisInputs = new Map<string, HTMLInputElement>();
    for (const [key, label] of [
        ['priceLabel', '价格标签'], ['priceLine', '价格线'],
        ['crosshairMarker', '十字线标记'],
    ] as const) {
        const row = document.createElement('label');
        row.className = 'desk-is-row';
        const text = document.createElement('span');
        text.className = 'desk-is-label';
        text.textContent = label;
        const input = document.createElement('input');
        input.type = 'checkbox';
        axisInputs.set(key, input);
        row.append(text, input);
        box.appendChild(row);
    }

    const areaGroup = document.createElement('div');
    areaGroup.className = 'desk-is-group';
    areaGroup.textContent = '显示区域';
    box.appendChild(areaGroup);
    const areaRow = document.createElement('div');
    areaRow.className = 'desk-is-row';
    const areaLabel = document.createElement('span');
    areaLabel.className = 'desk-is-label';
    areaLabel.textContent = '位置';
    const areaSelect = document.createElement('select');
    areaSelect.className = 'desk-is-select';
    const overlayLocked = lines.some((line) => line.state.overlayLocked);
    for (const [value, label] of [
        ['1', '主图叠加'], ['0', '独立副图'], ['mixed', '主副图'],
    ]) {
        const option = document.createElement('option');
        option.value = value; option.textContent = label;
        areaSelect.appendChild(option);
    }
    areaSelect.disabled = overlayLocked;
    areaRow.append(areaLabel, areaSelect);
    box.appendChild(areaRow);

    const renderTabs = (): void => {
        tabBar.textContent = '';
        lines.forEach((line, index) => {
            const button = document.createElement('button');
            button.className = 'desk-is-line-tab'
                + (index === active ? ' on' : '');
            button.textContent = line.label;
            button.addEventListener('click', () => {
                capture();
                active = index;
                renderTabs();
                renderLine();
            });
            tabBar.appendChild(button);
        });
    };
    const capture = (): void => {
        const state = lines[active].state;
        state.lineStyle = Number(styleSelect.value);
        state.lineWidth = Number(widthSelect.value);
        state.color = chosen;
        state.visible = !!visible.checked;
        state.priceLabel = !!axisInputs.get('priceLabel')?.checked;
        state.priceLine = !!axisInputs.get('priceLine')?.checked;
        state.crosshairMarker = !!axisInputs.get('crosshairMarker')?.checked;
    };
    const renderLine = (): void => {
        const state = lines[active].state;
        chosen = state.color || LINE_COLORS[0];
        styleSelect.value = String(state.lineStyle ?? 0);
        widthSelect.value = String(state.lineWidth ?? 2);
        visible.checked = state.visible !== false;
        axisInputs.get('priceLabel')!.checked = state.priceLabel !== false;
        axisInputs.get('priceLine')!.checked = state.priceLine !== false;
        axisInputs.get('crosshairMarker')!.checked = state.crosshairMarker !== false;
        areaSelect.value = overlayLocked ? 'mixed'
            : (state.overlay ? '1' : '0');
        colors.querySelectorAll<HTMLElement>('.desk-is-color')
            .forEach((chip) => chip.classList.toggle(
                'on', chip.dataset.color === chosen));
    };
    renderTabs();
    renderLine();

    const actions = document.createElement('div');
    actions.className = 'desk-is-actions';
    const drop = document.createElement('button');
    drop.className = 'desk-is-btn danger';
    drop.textContent = '删除指标';
    drop.addEventListener('click', () => {
        closeIndicatorGroupSettings();
        hooks.onDelete();
    });
    const ok = document.createElement('button');
    ok.className = 'desk-is-btn primary';
    ok.textContent = '应用';
    ok.addEventListener('click', () => {
        capture();
        const paramsOut: Record<string, unknown> = {};
        for (const [name, input] of inputs) {
            const kind = kinds.get(name);
            const raw = input.value.trim();
            if (kind === 'number') {
                const number = Number(raw);
                if (!Number.isFinite(number)) { input.focus(); return; }
                paramsOut[name] = number;
            } else if (kind === 'bool') {
                paramsOut[name] = raw === 'true' || raw === '1';
            } else {
                paramsOut[name] = raw;
            }
        }
        const overlay = overlayLocked ? !!lines[0].state.overlay
            : areaSelect.value === '1';
        closeIndicatorGroupSettings();
        hooks.onApply(paramsOut, lines, overlay);
    });
    actions.append(drop, ok);
    box.appendChild(actions);
    document.body.appendChild(box);
    current = box;
    const rect = anchor?.getBoundingClientRect();
    const size = box.getBoundingClientRect();
    box.style.left = `${Math.max(8, Math.min(
        rect ? rect.right + 6 : 120, window.innerWidth - size.width - 8))}px`;
    box.style.top = `${Math.max(8, Math.min(
        rect ? rect.top : 120, window.innerHeight - size.height - 8))}px`;
    const dismiss = (event: MouseEvent) => {
        if (current && !current.contains(event.target as Node)
                && !anchor?.contains(event.target as Node)) {
            closeIndicatorGroupSettings();
            document.removeEventListener('mousedown', dismiss);
        }
    };
    document.addEventListener('mousedown', dismiss);
}
