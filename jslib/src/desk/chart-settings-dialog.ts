/** 图表设置弹窗（从 chart-settings.ts 拆出 → 按需加载 ✓） */
import {
    CROSSHAIR_MODES,
    type BackgroundShade, type CrosshairModeName,
} from './chart-view';
import { CHART_TIMEZONE_OPTIONS, normalizeChartTimezone } from './chart-timezone';
import {
    defaultChartSettingsSnapshot, loadChartSettingsTemplates,
    normalizeChartExtra, normalizeChartSettingsSnapshot,
    saveChartSettingsTemplates,
    type ChartAxesSettings, type ChartExtraSettings,
    type ChartSettingsContext, type ChartSettingsSnapshot,
    type ChartSettingsTemplate,
} from './chart-settings';

const STYLE_ID = 'desk-chart-settings-style';
const CSS = `
.desk-cs-mask { position: fixed; inset: 0; z-index: 17000;
  background: rgba(0,0,0,.42); display: flex; align-items: center;
  justify-content: center; }
.desk-cs-card { width: 640px; max-width: calc(100vw - 30px);
  height: 460px; max-height: calc(100vh - 38px); display: flex;
  flex-direction: column; border: 1px solid var(--desk-border);
  border-radius: 8px; background: var(--desk-panel); color: var(--desk-text);
  box-shadow: 0 20px 60px rgba(0,0,0,.52); font-size: 12px;
  overflow: hidden; }
.desk-cs-head { height: 38px; flex: 0 0 auto; display: flex;
  align-items: center; justify-content: space-between; padding: 0 12px;
  border-bottom: 1px solid var(--desk-border); font-weight: 600; }
.desk-cs-title-box { display: flex; align-items: baseline; gap: 10px; min-width: 0; }
.desk-cs-subtitle { color: var(--desk-muted); font-size: 11px; font-weight: 400;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.desk-cs-close { border: 0; background: transparent; color: var(--desk-muted);
  cursor: pointer; font-size: 16px; }
.desk-cs-body { flex: 1; min-height: 0; display: flex; }
.desk-cs-nav { width: 132px; flex: 0 0 auto; padding: 8px 6px;
  border-right: 1px solid var(--desk-border); overflow: auto; }
.desk-cs-nav button { display: block; width: 100%; height: 30px;
  margin: 1px 0; border: 0; border-radius: 5px; text-align: left;
  padding: 0 9px; background: transparent; color: var(--desk-muted);
  cursor: pointer; font-size: 12px; }
.desk-cs-nav button:hover { background: var(--desk-hover); }
.desk-cs-nav button.on { background: var(--desk-active);
  color: var(--desk-text); }
.desk-cs-pane { flex: 1; min-width: 0; overflow: auto; padding: 12px 16px; }
.desk-cs-pane h3 { margin: 0 0 12px; font-size: 13px; }
.desk-cs-row { display: flex; align-items: center; gap: 9px;
  min-height: 30px; margin: 7px 0; color: var(--desk-muted); }
.desk-cs-row > .k { width: 95px; flex: 0 0 auto; }
.desk-cs-row input[type=color] { width: 38px; height: 24px;
  padding: 2px; border: 1px solid var(--desk-border); border-radius: 4px;
  background: var(--desk-bg); cursor: pointer; }
.desk-cs-row input[type=number], .desk-cs-row select {
  height: 25px; padding: 0 6px; border: 1px solid var(--desk-border);
  border-radius: 4px; background: var(--desk-bg); color: var(--desk-text); }
.desk-cs-row select { min-width: 140px; }
.desk-cs-row input[type=range] { flex: 1; }
.desk-cs-check { display: inline-flex; align-items: center; gap: 5px;
  color: var(--desk-text); cursor: pointer; }
.desk-cs-hint { color: var(--desk-muted); font-size: 10.5px;
  margin: 3px 0 10px 104px; }
.desk-cs-group { margin: 12px 0 4px; color: var(--desk-text);
  font-weight: 600; }
.desk-cs-check { margin: 2px 0 10px; }
.desk-cs-actions { display: flex; justify-content: flex-start;
  gap: 7px; margin-top: 14px; }
.desk-cs-btn { height: 26px; padding: 0 12px; border-radius: 4px;
  border: 1px solid var(--desk-border); background: transparent;
  color: var(--desk-text); cursor: pointer; font-size: 12px; }
.desk-cs-btn:hover { border-color: var(--desk-accent); }
.desk-cs-btn.primary { background: var(--desk-accent);
  border-color: var(--desk-accent); color: #fff; }
.desk-cs-btn:disabled { opacity: .45; cursor: not-allowed; }
.desk-cs-foot { flex: 0 0 auto; height: 38px; display: flex;
  align-items: center; gap: 6px; padding: 0 10px;
  border-top: 1px solid var(--desk-border); }
.desk-cs-tpl-btn { height: 25px; min-width: 92px; padding: 0 10px;
  border: 1px solid var(--desk-border); border-radius: 4px;
  background: var(--desk-panel); color: var(--desk-text);
  font-size: 12px; cursor: pointer; display: inline-flex;
  align-items: center; justify-content: space-between; gap: 10px; }
.desk-cs-tpl-btn:hover { border-color: var(--desk-accent);
  color: var(--desk-accent); }
.desk-cs-tpl-caret { font-size: 10px; color: var(--desk-muted); }
.desk-cs-tpl-menu { position: fixed; z-index: 17500; min-width: 154px;
  padding: 4px; border: 1px solid var(--desk-border);
  border-radius: 6px; background: var(--desk-panel);
  color: var(--desk-text); box-shadow: 0 8px 24px rgba(0,0,0,.35);
  font-size: 12px; }
.desk-cs-tpl-item { padding: 5px 10px; border-radius: 4px; cursor: pointer;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  max-width: 240px; }
.desk-cs-tpl-item:hover { background: var(--desk-hover); }
.desk-cs-tpl-sep { height: 1px; margin: 4px 2px;
  background: var(--desk-border); }
.desk-cs-tpl-mask { z-index: 17600; }
.desk-cs-tpl-card { width: 340px; max-width: calc(100vw - 30px);
  border: 1px solid var(--desk-border); border-radius: 8px;
  background: var(--desk-panel); color: var(--desk-text);
  box-shadow: 0 18px 48px rgba(0,0,0,.5); padding: 14px 16px;
  font-size: 12px; }
.desk-cs-tpl-head { display: flex; align-items: center;
  justify-content: space-between; font-weight: 600; margin-bottom: 12px; }
.desk-cs-tpl-label { color: var(--desk-muted); margin: 2px 0 5px; }
.desk-cs-tpl-input { width: 100%; height: 30px; box-sizing: border-box;
  padding: 0 8px; border: 1px solid var(--desk-border); border-radius: 5px;
  background: var(--desk-bg); color: var(--desk-text); outline: none; }
.desk-cs-tpl-input:focus { border-color: var(--desk-accent); }
.desk-cs-tpl-actions { display: flex; justify-content: flex-end;
  gap: 7px; margin-top: 14px; }
`;

function ensureStyle(): void {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = CSS;
    document.head.appendChild(style);
}

type Section = 'symbol' | 'axes' | 'layout' | 'trading' | 'alerts' | 'events';

const SECTIONS: Array<{key: Section; label: string}> = [
    {key: 'symbol', label: '商品代码'},
    {key: 'axes', label: '坐标和线条'},
    {key: 'layout', label: '版面'},
    {key: 'trading', label: '交易'},
    {key: 'alerts', label: '预警'},
    {key: 'events', label: '事件'},
];

function row(label: string, child: HTMLElement): HTMLElement {
    const el = document.createElement('label');
    el.className = 'desk-cs-row';
    const text = document.createElement('span');
    text.className = 'k';
    text.textContent = label;
    el.append(text, child);
    return el;
}

function colorInput(value: string, onChange: (value: string) => void): HTMLInputElement {
    const input = document.createElement('input');
    input.type = 'color';
    input.value = /^#[0-9a-f]{6}$/i.test(value) ? value : '#2962ff';
    input.addEventListener('input', () => onChange(input.value));
    return input;
}

function check(value: boolean, onChange: (value: boolean) => void): HTMLElement {
    const label = document.createElement('label');
    label.className = 'desk-cs-check';
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.checked = value;
    input.addEventListener('change', () => onChange(input.checked));
    label.appendChild(input);
    const text = document.createElement('span');
    text.textContent = value ? '' : '';
    label.appendChild(text);
    return label;
}

function showTemplateMenu(
        anchor: HTMLElement,
        templates: ChartSettingsTemplate[],
        onDefault: () => void,
        onSaveAs: () => void,
        onPick: (template: ChartSettingsTemplate) => void): void {
    document.querySelectorAll('.desk-cs-tpl-menu')
        .forEach((node) => node.remove());
    const menu = document.createElement('div');
    menu.className = 'desk-cs-tpl-menu';
    menu.addEventListener('contextmenu', (event) => {
        event.preventDefault();
        event.stopPropagation();
    });
    let closed = false;
    const close = () => {
        if (closed) return;
        closed = true;
        menu.remove();
        document.removeEventListener('mousedown', outside, true);
        document.removeEventListener('keydown', onKey, true);
    };
    const outside = (event: MouseEvent) => {
        if (menu.contains(event.target as Node)
                || anchor.contains(event.target as Node)) return;
        close();
    };
    const onKey = (event: KeyboardEvent) => {
        if (event.key === 'Escape') { close(); event.stopPropagation(); }
    };
    const add = (label: string, run: () => void) => {
        const item = document.createElement('div');
        item.className = 'desk-cs-tpl-item';
        item.textContent = label;
        item.addEventListener('click', (event) => {
            event.stopPropagation();
            close();
            run();
        });
        menu.appendChild(item);
    };
    add('应用默认', onDefault);
    add('保存为…', onSaveAs);
    if (templates.length) {
        const sep = document.createElement('div');
        sep.className = 'desk-cs-tpl-sep';
        menu.appendChild(sep);
        for (const item of templates) {
            add(item.name, () => onPick(item));
        }
    }
    document.body.appendChild(menu);
    const rect = anchor.getBoundingClientRect();
    const size = menu.getBoundingClientRect();
    const left = Math.max(6, Math.min(rect.left,
        window.innerWidth - size.width - 6));
    let top = rect.bottom + 2;
    if (top + size.height > window.innerHeight - 6) {
        top = Math.max(6, rect.top - size.height - 2);
    }
    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;
    window.setTimeout(() => {
        if (closed) return;
        document.addEventListener('mousedown', outside, true);
        document.addEventListener('keydown', onKey, true);
    }, 0);
}

function openTemplateSaveDialog(onSave: (name: string) => void): void {
    ensureStyle();
    const mask = document.createElement('div');
    mask.className = 'desk-cs-mask desk-cs-tpl-mask';
    mask.addEventListener('contextmenu', (event) => {
        event.preventDefault();
        event.stopPropagation();
    }, true);
    const card = document.createElement('div');
    card.className = 'desk-cs-tpl-card';
    card.innerHTML = `
        <div class="desk-cs-tpl-head"><span>模板另存为</span>
            <button class="desk-cs-close" type="button">✕</button></div>
        <div class="desk-cs-tpl-label">模板名称:</div>
        <input class="desk-cs-tpl-input" type="text" maxlength="40"
            placeholder="输入模板名称">
        <div class="desk-cs-tpl-actions">
            <button class="desk-cs-btn cancel" type="button">取消</button>
            <button class="desk-cs-btn primary save" type="button"
                disabled>保存</button>
        </div>`;
    const input = card.querySelector('.desk-cs-tpl-input') as HTMLInputElement;
    const save = card.querySelector('.save') as HTMLButtonElement;
    const close = () => {
        mask.remove();
        document.removeEventListener('keydown', onKey, true);
    };
    const submit = () => {
        const name = String(input.value || '').trim();
        if (!name) return;
        close();
        onSave(name);
    };
    const onKey = (event: KeyboardEvent) => {
        if (event.key === 'Escape') { close(); event.stopPropagation(); }
    };
    input.addEventListener('input', () => {
        save.disabled = !String(input.value || '').trim();
    });
    input.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') { event.preventDefault(); submit(); }
    });
    (card.querySelector('.desk-cs-close') as HTMLElement)
        .addEventListener('click', close);
    (card.querySelector('.cancel') as HTMLElement)
        .addEventListener('click', close);
    save.addEventListener('click', submit);
    mask.addEventListener('mousedown', (event) => {
        if (event.target === mask) close();
    });
    mask.appendChild(card);
    document.body.appendChild(mask);
    document.addEventListener('keydown', onKey, true);
    window.setTimeout(() => input.focus(), 0);
}

export function openChartSettings(ctx: ChartSettingsContext): void {
    ensureStyle();
    const mask = document.createElement('div');
    mask.className = 'desk-cs-mask';
    const card = document.createElement('div');
    card.className = 'desk-cs-card';
    const head = document.createElement('div');
    head.className = 'desk-cs-head';
    const titleBox = document.createElement('div');
    titleBox.className = 'desk-cs-title-box';
    const titleText = document.createElement('span');
    titleText.className = 'desk-cs-title';
    titleText.textContent = String(ctx.title || '设置');
    titleBox.appendChild(titleText);
    if (ctx.subtitle) {
        const sub = document.createElement('span');
        sub.className = 'desk-cs-subtitle';
        sub.textContent = String(ctx.subtitle);
        titleBox.appendChild(sub);
    }
    const closeBtn = document.createElement('button');
    closeBtn.className = 'desk-cs-close';
    closeBtn.type = 'button';
    closeBtn.textContent = '✕';
    head.append(titleBox, closeBtn);
    const body = document.createElement('div');
    body.className = 'desk-cs-body';
    const nav = document.createElement('div');
    nav.className = 'desk-cs-nav';
    const pane = document.createElement('div');
    pane.className = 'desk-cs-pane';
    body.append(nav, pane);
    card.append(head, body);
    mask.appendChild(card);
    document.body.appendChild(mask);
    // ★ 图表设置内所有控件 / 页面禁用右键菜单 ✓
    mask.addEventListener('contextmenu', (event) => {
        event.preventDefault();
        event.stopPropagation();
    }, true);
    const close = () => mask.remove();
    closeBtn.addEventListener('click', close);
    mask.addEventListener('mousedown', (event) => {
        if (event.target === mask) close();
    });

    const values = ctx.values;
    const defaults = ctx.defaults || defaultChartSettingsSnapshot();
    let templates = loadChartSettingsTemplates();
    let active: Section = 'symbol';
    const render = () => {
        nav.querySelectorAll('button').forEach((button) => {
            button.classList.toggle('on',
                (button as HTMLElement).dataset.section === active);
        });
        pane.textContent = '';
        if (active === 'symbol') renderSymbol(pane, values, ctx, render);
        else if (active === 'axes') renderAxes(pane, values, ctx);
        else if (active === 'layout') renderLayout(pane, values, ctx);
        else if (active === 'trading') renderTrading(pane, values, ctx);
        else if (active === 'alerts') renderAlerts(pane, values, ctx);
        else renderEvents(pane, values, ctx);
    };
    const applySettings = (snapshot: ChartSettingsSnapshot): void => {
        const clean = normalizeChartSettingsSnapshot(snapshot, defaults);
        Object.assign(values, clean);
        ctx.onExtra(clean.extra);
        ctx.onBodyColors(clean.bodyUp, clean.bodyDown);
        ctx.onTickets(clean.tickets);
        ctx.onPositionLine(clean.positionLine);
        ctx.onOrderLine(clean.orderLine);
        ctx.onAlertLines(clean.alertLines);
        ctx.onEvents(clean.events);
        ctx.onBackground(clean.background);
        ctx.onSetting('watermark', clean.watermark);
        ctx.onSetting('ta_badge', clean.taBadge);
        ctx.onSetting('crosshair', clean.crosshair);
        ctx.onSetting('tooltip', clean.tooltip);
        ctx.onSetting('snapIndicator', clean.snapIndicator);
        ctx.onSetting('paneRatio', clean.paneRatio);
        ctx.onSetting('compareCandle', clean.compareCandle);
        ctx.onSetting('timezone', clean.timezone);
        render();
    };
    const foot = document.createElement('div');
    foot.className = 'desk-cs-foot';
    const templateButton = document.createElement('button');
    templateButton.type = 'button';
    templateButton.className = 'desk-cs-tpl-btn';
    templateButton.title = '图表设置模板（应用默认 / 保存为… / 已保存模板）';
    templateButton.innerHTML = '<span>模板</span>'
        + '<span class="desk-cs-tpl-caret">▾</span>';
    templateButton.addEventListener('click', () => {
        showTemplateMenu(templateButton, templates,
            () => applySettings(defaults),
            () => openTemplateSaveDialog((name) => {
                const snapshot = normalizeChartSettingsSnapshot(
                    values, defaults);
                const at = templates.findIndex((item) => item.name === name);
                if (at >= 0) templates[at] = {name, values: snapshot};
                else templates.push({name, values: snapshot});
                templates = saveChartSettingsTemplates(templates,
                    (key, value) => ctx.onSetting(key, value));
            }),
            (template) => applySettings(template.values));
    });
    foot.appendChild(templateButton);
    if (ctx.onApplyAll || ctx.onSetDefault) {
        const spacer = document.createElement('span');
        spacer.style.flex = '1';
        foot.appendChild(spacer);
    }
    if (ctx.onSetDefault) {
        const saveDefault = document.createElement('button');
        saveDefault.type = 'button';
        saveDefault.className = 'desk-cs-btn desk-cs-save-default';
        saveDefault.textContent = '设为全局默认';
        saveDefault.title = '把当前设置保存为以后所有图表的默认设置';
        saveDefault.addEventListener('click', () => ctx.onSetDefault?.());
        foot.appendChild(saveDefault);
    }
    if (ctx.onApplyAll) {
        const applyAll = document.createElement('button');
        applyAll.type = 'button';
        applyAll.className = 'desk-cs-btn desk-cs-apply-all';
        applyAll.textContent = '应用到所有图表';
        applyAll.title = '把当前设置应用到本布局所有图表';
        applyAll.addEventListener('click', () => ctx.onApplyAll?.());
        foot.appendChild(applyAll);
    }
    card.appendChild(foot);
    for (const section of SECTIONS) {
        const button = document.createElement('button');
        button.type = 'button';
        button.dataset.section = section.key;
        button.textContent = section.label;
        button.addEventListener('click', () => { active = section.key; render(); });
        nav.appendChild(button);
    }
    render();
}

function title(pane: HTMLElement, text: string): void {
    const h = document.createElement('h3');
    h.textContent = text;
    pane.appendChild(h);
}

function group(pane: HTMLElement, text: string): void {
    const h = document.createElement('div');
    h.className = 'desk-cs-group';
    h.textContent = text;
    pane.appendChild(h);
}

function renderSymbol(pane: HTMLElement, v: ChartSettingsSnapshot,
                      ctx: ChartSettingsContext,
                      rerender: () => void): void {
    title(pane, '商品代码');
    const defaults = ctx.defaults || defaultChartSettingsSnapshot();
    // ★ 时区：每张图独立；默认继承全局默认图表样式（中文东八区 / 英文 UTC）✓
    const tzSelect = document.createElement('select');
    tzSelect.className = 'desk-cs-timezone';
    const tzValue = normalizeChartTimezone(v.timezone, defaults.timezone);
    for (const item of CHART_TIMEZONE_OPTIONS) {
        const option = document.createElement('option');
        option.value = item.value;
        option.textContent = item.label;
        tzSelect.appendChild(option);
    }
    if (!CHART_TIMEZONE_OPTIONS.some((item) => item.value === tzValue)) {
        const option = document.createElement('option');
        option.value = tzValue;
        option.textContent = tzValue;
        tzSelect.appendChild(option);
    }
    tzSelect.value = tzValue;
    tzSelect.addEventListener('change', () => {
        v.timezone = normalizeChartTimezone(tzSelect.value);
        ctx.onSetting('timezone', v.timezone);
    });
    group(pane, '时区');
    pane.appendChild(row('时区', tzSelect));
    const controlled: HTMLInputElement[] = [];
    const toggleLabel = document.createElement('label');
    toggleLabel.className = 'desk-cs-check';
    const toggle = document.createElement('input');
    toggle.type = 'checkbox';
    toggle.checked = v.extra.colors.useDefault !== false;
    const toggleText = document.createElement('span');
    toggleText.textContent = '默认（使用 pylightcharts 默认蜡烛图样式）';
    toggleLabel.append(toggle, toggleText);
    pane.appendChild(toggleLabel);

    const addColor = (label: string, value: string,
                      onChange: (value: string) => void) => {
        const input = colorInput(value, onChange);
        controlled.push(input);
        pane.appendChild(row(label, input));
    };
    group(pane, '主体');
    addColor('上涨颜色', v.bodyUp, (value) => {
        v.bodyUp = value;
        ctx.onBodyColors(v.bodyUp, v.bodyDown);
    });
    addColor('下跌颜色', v.bodyDown, (value) => {
        v.bodyDown = value;
        ctx.onBodyColors(v.bodyUp, v.bodyDown);
    });
    group(pane, '边框');
    addColor('上涨颜色', v.extra.colors.borderUp || v.bodyUp, (value) =>
        updateExtra(ctx, (extra) => { extra.colors.borderUp = value; }));
    addColor('下跌颜色', v.extra.colors.borderDown || v.bodyDown, (value) =>
        updateExtra(ctx, (extra) => { extra.colors.borderDown = value; }));
    group(pane, '影线');
    addColor('上涨颜色', v.extra.colors.wickUp || v.bodyUp, (value) =>
        updateExtra(ctx, (extra) => { extra.colors.wickUp = value; }));
    addColor('下跌颜色', v.extra.colors.wickDown || v.bodyDown, (value) =>
        updateExtra(ctx, (extra) => { extra.colors.wickDown = value; }));

    const opacityValue = Math.max(0, Math.min(1,
        Number(v.extra.colors.opacity ?? 1)));
    const opacity = document.createElement('input');
    opacity.type = 'range';
    opacity.min = '0';
    opacity.max = '1';
    opacity.step = '0.01';
    opacity.value = String(opacityValue);
    opacity.style.flex = '1';
    const opacityText = document.createElement('span');
    opacityText.textContent = `${Math.round(opacityValue * 100)}%`;
    opacity.addEventListener('input', () => {
        opacityText.textContent = `${Math.round(Number(opacity.value) * 100)}%`;
        updateExtra(ctx, (extra) => {
            extra.colors.opacity = Number(opacity.value);
        });
    });
    controlled.push(opacity);
    const opacityRow = document.createElement('label');
    opacityRow.className = 'desk-cs-row';
    const opacityKey = document.createElement('span');
    opacityKey.className = 'k';
    opacityKey.textContent = '透明度';
    opacityRow.append(opacityKey, opacity, opacityText);
    pane.appendChild(opacityRow);

    const syncDisabled = () => {
        const off = toggle.checked;
        controlled.forEach((input) => {
            input.disabled = off;
            input.style.opacity = off ? '.45' : '1';
        });
        opacityText.style.opacity = off ? '.45' : '1';
    };
    toggle.addEventListener('change', () => {
        updateExtra(ctx, (extra) => {
            extra.colors.useDefault = toggle.checked;
        });
        syncDisabled();
    });
    syncDisabled();

    const actions = document.createElement('div');
    actions.className = 'desk-cs-actions';
    const reset = document.createElement('button');
    reset.type = 'button';
    reset.className = 'desk-cs-btn';
    reset.textContent = '恢复默认';
    reset.addEventListener('click', () => {
        v.bodyUp = defaults.bodyUp;
        v.bodyDown = defaults.bodyDown;
        const next = normalizeChartExtra(JSON.parse(JSON.stringify(
            v.extra)));
        next.colors.useDefault = defaults.extra.colors.useDefault;
        next.colors.opacity = defaults.extra.colors.opacity;
        next.colors.borderUp = defaults.extra.colors.borderUp;
        next.colors.borderDown = defaults.extra.colors.borderDown;
        next.colors.wickUp = defaults.extra.colors.wickUp;
        next.colors.wickDown = defaults.extra.colors.wickDown;
        v.extra = next;
        v.timezone = normalizeChartTimezone(defaults.timezone);
        ctx.onBodyColors(v.bodyUp, v.bodyDown);
        ctx.onExtra(next);
        ctx.onSetting('timezone', v.timezone);
        rerender();
    });
    actions.appendChild(reset);
    pane.appendChild(actions);
}

function updateExtra(ctx: ChartSettingsContext,
                     mutate: (extra: ChartExtraSettings) => void): void {
    const next = normalizeChartExtra(JSON.parse(JSON.stringify(
        ctx.values.extra)));
    mutate(next);
    ctx.values.extra = next;
    ctx.onExtra(next);
}

function renderAxes(pane: HTMLElement, v: ChartSettingsSnapshot,
                    ctx: ChartSettingsContext): void {
    title(pane, '坐标和线条');
    const mode = document.createElement('select');
    for (const item of [
        ['normal', '普通'], ['log', '对数'], ['percent', '百分比'],
        ['real-log', '实际对数'],
    ]) {
        const option = document.createElement('option');
        option.value = item[0];
        option.textContent = item[1];
        mode.appendChild(option);
    }
    mode.value = v.extra.axes.mode;
    mode.addEventListener('change', () => updateExtra(ctx, (extra) => {
        extra.axes.mode = mode.value as ChartAxesSettings['mode'];
    }));
    pane.appendChild(row('价格坐标', mode));
    pane.append(
        row('自动缩放', check(v.extra.axes.autoScale, (on) =>
            updateExtra(ctx, (extra) => { extra.axes.autoScale = on; }))),
        row('显示边框', check(v.extra.axes.borderVisible, (on) =>
            updateExtra(ctx, (extra) => { extra.axes.borderVisible = on; }))),
        row('显示刻度', check(v.extra.axes.ticksVisible, (on) =>
            updateExtra(ctx, (extra) => { extra.axes.ticksVisible = on; }))),
        row('完整文本', check(v.extra.axes.entireTextOnly, (on) =>
            updateExtra(ctx, (extra) => { extra.axes.entireTextOnly = on; }))),
        row('加号按钮', check(v.extra.axes.plusButton, (on) =>
            updateExtra(ctx, (extra) => { extra.axes.plusButton = on; }))),
    );
    // 利润率上下边距统一放在「版面」页（LWC scaleMargins）✓
}

function styleSelect(value: string,
                     onChange: (value: string) => void): HTMLElement {
    const select = document.createElement('select');
    for (const [key, label] of [
        ['solid', '实线'], ['dotted', '点线'], ['dashed', '虚线'],
        ['large-dashed', '长虚线'], ['sparse-dotted', '稀疏点线'],
    ]) {
        const option = document.createElement('option');
        option.value = key; option.textContent = label;
        select.appendChild(option);
    }
    select.value = value;
    select.addEventListener('change', () => onChange(select.value));
    return select;
}

function opacityInput(value: number,
                      onChange: (value: number) => void): HTMLElement {
    const input = document.createElement('input');
    input.type = 'range'; input.min = '0'; input.max = '1';
    input.step = '0.01'; input.value = String(value);
    input.style.flex = '1';
    input.addEventListener('input', () => onChange(Number(input.value)));
    return input;
}

function numberInput(value: number, min: number, max: number, step: number,
                     onChange: (value: number) => void): HTMLElement {
    const input = document.createElement('input');
    input.type = 'number';
    input.min = String(min); input.max = String(max); input.step = String(step);
    input.value = String(value);
    input.style.width = '76px';
    input.addEventListener('change', () => {
        const n = Number(input.value);
        if (Number.isFinite(n)) onChange(Math.max(min, Math.min(max, n)));
    });
    return input;
}

function renderLayout(pane: HTMLElement, v: ChartSettingsSnapshot,
                      ctx: ChartSettingsContext): void {
    title(pane, '版面');
    group(pane, '背景');
    const bgMode = document.createElement('select');
    for (const item of [['none', '默认'], ['solid', '单色'],
        ['gradient', '渐变']]) {
        const option = document.createElement('option');
        option.value = item[0]; option.textContent = item[1];
        bgMode.appendChild(option);
    }
    bgMode.value = v.background.mode;
    bgMode.addEventListener('change', () => {
        v.background = {...v.background,
            mode: bgMode.value as BackgroundShade['mode']};
        ctx.onBackground(v.background);
    });
    pane.appendChild(row('背景类型', bgMode));
    pane.append(
        row('颜色 1', colorInput(v.background.color1, (value) => {
            v.background = {...v.background, color1: value};
            ctx.onBackground(v.background);
        })),
        row('颜色 2', colorInput(v.background.color2, (value) => {
            v.background = {...v.background, color2: value};
            ctx.onBackground(v.background);
        })),
    );
    const opacity = document.createElement('input');
    opacity.type = 'range';
    opacity.min = '0'; opacity.max = '1'; opacity.step = '0.01';
    opacity.value = String(v.background.opacity);
    opacity.addEventListener('input', () => {
        v.background = {...v.background, opacity: Number(opacity.value)};
        ctx.onBackground(v.background);
    });
    pane.append(row('透明度', opacity));
    group(pane, '十字线与提示');
    const crosshair = document.createElement('select');
    for (const item of CROSSHAIR_MODES) {
        const option = document.createElement('option');
        option.value = item.value;
        option.textContent = item.label;
        crosshair.appendChild(option);
    }
    crosshair.value = v.crosshair;
    crosshair.addEventListener('change', () => {
        v.crosshair = crosshair.value as CrosshairModeName;
        ctx.onSetting('crosshair', v.crosshair);
    });
    pane.appendChild(row('准星模式', crosshair));
    pane.append(
        row('跟踪提示', check(v.tooltip, (on) => {
            v.tooltip = on;
            ctx.onSetting('tooltip', on);
        })),
        row('吸附指标', check(v.snapIndicator, (on) => {
            v.snapIndicator = on;
            ctx.onSetting('snapIndicator', on);
        })),
    );
    group(pane, '网格');
    pane.appendChild(row('默认网格', check(v.extra.layout.gridDefault, (on) =>
        updateExtra(ctx, (extra) => { extra.layout.gridDefault = on; }))));
    pane.append(
        row('垂直颜色', colorInput(v.extra.layout.gridVert, (value) =>
            updateExtra(ctx, (extra) => { extra.layout.gridVert = value; }))),
        row('垂直线型', styleSelect(v.extra.layout.gridVertStyle, (value) =>
            updateExtra(ctx, (extra) => { extra.layout.gridVertStyle = value; }))),
        row('垂直透明度', opacityInput(v.extra.layout.gridVertOpacity,
            (value) => updateExtra(ctx, (extra) => {
                extra.layout.gridVertOpacity = value;
            }))),
        row('水平颜色', colorInput(v.extra.layout.gridHorz, (value) =>
            updateExtra(ctx, (extra) => { extra.layout.gridHorz = value; }))),
        row('水平线型', styleSelect(v.extra.layout.gridHorzStyle, (value) =>
            updateExtra(ctx, (extra) => { extra.layout.gridHorzStyle = value; }))),
        row('水平透明度', opacityInput(v.extra.layout.gridHorzOpacity,
            (value) => updateExtra(ctx, (extra) => {
                extra.layout.gridHorzOpacity = value;
            }))),
        row('窗格分隔符', colorInput(v.extra.layout.paneSeparator, (value) =>
            updateExtra(ctx, (extra) => { extra.layout.paneSeparator = value; }))),
        row('水印', check(v.watermark, (on) => {
            v.watermark = on;
            ctx.onSetting('watermark', on);
        })),
    );
    const paneSelect = document.createElement('select');
    for (const ratio of [2, 3, 4, 5]) {
        const option = document.createElement('option');
        option.value = String(ratio);
        option.textContent = `${ratio}:1`;
        paneSelect.appendChild(option);
    }
    paneSelect.value = String(v.paneRatio || 3);
    paneSelect.addEventListener('change', () => {
        v.paneRatio = Number(paneSelect.value) || 3;
        ctx.onSetting('paneRatio', v.paneRatio);
    });
    pane.appendChild(row('主副图比例', paneSelect));
    const top = numberInput(v.extra.layout.top, 0, 0.9, 0.01,
        (value) => updateExtra(ctx, (extra) => { extra.layout.top = value; }));
    const bottom = numberInput(v.extra.layout.bottom, 0, 0.9, 0.01,
        (value) => updateExtra(ctx, (extra) => { extra.layout.bottom = value; }));
    pane.append(row('顶部利润率', top), row('底部利润率', bottom));
}

function renderTrading(pane: HTMLElement, v: ChartSettingsSnapshot,
                       ctx: ChartSettingsContext): void {
    title(pane, '交易');
    pane.append(
        row('买卖按钮', check(v.tickets, (on) => {
            v.tickets = on; ctx.onTickets(on);
        })),
        row('持仓线', check(v.positionLine, (on) => {
            v.positionLine = on; ctx.onPositionLine(on);
        })),
        row('挂单线 / 平仓线', check(v.orderLine, (on) => {
            v.orderLine = on; ctx.onOrderLine(on);
        })),
    );
}

function renderAlerts(pane: HTMLElement, v: ChartSettingsSnapshot,
                      ctx: ChartSettingsContext): void {
    title(pane, '预警');
    pane.appendChild(row('预警线可见', check(v.alertLines, (on) => {
        v.alertLines = on; ctx.onAlertLines(on);
    })));
}

function renderEvents(pane: HTMLElement, v: ChartSettingsSnapshot,
                      ctx: ChartSettingsContext): void {
    title(pane, '事件');
    pane.append(
        row('事件圆点', check(v.events, (on) => {
            v.events = on; ctx.onEvents(on);
        })),
        row('技术分析标签', check(v.taBadge, (on) => {
            v.taBadge = on; ctx.onSetting('ta_badge', on);
        })),
    );
}

