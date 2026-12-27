/** 设置页「图表配置 / 图表颜色」子页（懒加载 chunk）✓ */
import { defaultChartSettingsSnapshot, normalizeChartSettingsSnapshot, type ChartSettingsSnapshot } from './chart-settings';
import { settingsT } from './i18n/settings-dict';
import { getAppLanguage } from './app-language';
import {
    drawingDefaultsOf, TOOL_DEFAULT_LABELS, toolDefaultLabel,
    LENGTHS, HISTORIES,
} from './settings-shared';
import { openChartSettings } from './chart-settings-dialog';
import { globalDefaultsFromSettings } from './chart-cell-settings';
import { CROSSHAIR_PRESETS } from './crosshair';
import { CHART_TIMEZONE_OPTIONS, normalizeChartTimezone } from './chart-timezone';

export function renderChartConfig(pg: any): void {
        const v = pg.options.values || {};
        pg._title('图表设置');
        pg._section('图表配置');
        pg._row('session', '恢复上次会话',
            '启动时重新打开上次的图表 tab（崩溃 / 重启不丢工作区）',
            pg._select(
                [{ value: 'on', label: '开启' },
                 { value: 'off', label: '关闭' }],
                v.restore_session === false ? 'off' : 'on',
                (value: any) => pg.options.onSetting(
                    'restore_session', value === 'on')));
        pg._row('reset', '恢复当前页面默认值',
            '只恢复「图表配置」页的设置，不影响图表颜色 / 模拟账户 / 主题',
            pg._button('恢复默认', () => {
                pg.options.onSetting('chart_reset', true);
            }));
        pg._row('chart', '期货历史长度',
            '无限历史能在左加载的总根数（需 ≥ 数据长度；相等 = 无限历史）',
            pg._select(
                HISTORIES.map((item: any) => ({ value: String(item.value),
                    label: item.label })),
                String(Number(v.chart_history || 6000)),
                (value: any) => pg.options.onSetting('chart_history',
                    Number(value) || 6000)));
        pg._row('chart', '期货数据长度',
            '设置获取期货K线数据的长度（根数），越大加载越慢',
            pg._select(
                LENGTHS.map((item: any) => ({ value: String(item.value),
                    label: item.label })),
                String(Number(v.chart_data_length || 3000)),
                (value: any) => pg.options.onSetting('chart_data_length',
                    Number(value) || 3000)));
        // ★ 持仓线 / 挂单线：**所有图表**统一由这里控制（默认开 ✓）
        pg._row('position_line', '持仓线',
            '在图表上显示持仓成本线（多仓绿 / 空仓红，含天勤模拟与本地模拟）',
            pg._switch(v.position_line !== false, (checked: any) =>
                pg.options.onSetting('position_line', checked)));
        pg._row('order_line', '挂单线 / 平仓线',
            '在图表上显示未成交委托的价格（开仓=挂单线，平仓=平仓线；'
            + '天勤模拟 / 本地模拟都显示）',
            pg._switch(v.order_line !== false, (checked: any) =>
                pg.options.onSetting('order_line', checked)));
        pg._row('indicator_legend_style', '指标标签样式',
            '经典 = 当前指标标签；TradingView = 指标名称 + 参数 + 各条线数值，'
            + '鼠标悬停显示操作按钮（所有图表统一生效）',
            pg._select(
                [{ value: 'classic', label: '经典（当前）' },
                 { value: 'tradingview', label: 'TradingView（名称 + 参数 + 线值）' }],
                String(v.indicator_legend_style || 'tradingview'),
                (value: any) => pg.options.onSetting(
                    'indicator_legend_style', value)));
        pg._row('watermark', '水印',
            '在**所有图表**中央显示半透明水印（打开着的图表立即生效）',
            pg._switch(v.watermark !== false, (checked: any) =>
                pg.options.onSetting('watermark', checked)));
        pg._row('watermark_mode', '水印内容',
            '代码 = 合约代码（如 SHFE.rb2612）；名称 = 行情报价里的名称',
            pg._select(
                [{ value: 'code', label: '代码' },
                 { value: 'name', label: '名称' }],
                String(v.watermark_mode || 'name'),
                (value: any) => pg.options.onSetting('watermark_mode', value)));
        pg._row('symbol_search_display', '商品搜索显示',
            '只对**实时图表**生效（本地图表没有行情名称）：'
            + '代码 = SHFE.rb2612；合约 = 行情报价里的合约名称',
            pg._select(
                [{ value: 'code', label: '代码' },
                 { value: 'name', label: '合约' }],
                String(v.symbol_search_display || 'name'),
                (value: any) => pg.options.onSetting(
                    'symbol_search_display', value)));
        pg._row('drawing_menu_lang', '画线菜单翻译',
            '画线对象右键菜单（颜色 / 线型 / 删除等）的显示语言；默认中文',
            pg._select(
                [{ value: 'zh', label: '中文' },
                 { value: 'en', label: '英文' }],
                String(v.drawing_menu_lang || 'zh'),
                (value: any) => pg.options.onSetting(
                    'drawing_menu_lang', value)));

        pg._section('画线默认样式');
        const drawingDefaults = drawingDefaultsOf(v.drawing_defaults);
        const updateDrawingDefaults = (patch: Record<string, unknown>): void => {
            pg.options.onSetting('drawing_defaults', {
                ...drawingDefaults, ...patch,
            });
        };
        pg._row('drawing_default_color', '默认画线颜色',
            '新建画线（趋势线 / 水平线 / 画笔等）的默认颜色；'
            + '也可在图上画线悬停样式条点「默认」保存',
            pg._colorPicker(drawingDefaults.lineColor, (value: any) =>
                updateDrawingDefaults({ lineColor: value || '#1E80F0' })));
        pg._row('drawing_default_style', '默认线型',
            '新建画线的默认线型（实线 / 点线 / 虚线 / 长虚线 / 稀疏点线）',
            pg._select(
                [{ value: '0', label: '实线' },
                 { value: '1', label: '点线' },
                 { value: '2', label: '虚线' },
                 { value: '3', label: '长虚线' },
                 { value: '4', label: '稀疏点线' }],
                String(drawingDefaults.lineStyle),
                (value: any) => updateDrawingDefaults({
                    lineStyle: Number(value) || 0 })));
        pg._row('drawing_default_width', '默认线宽',
            '新建画线的默认线宽（1–12 px）',
            pg._select(
                Array.from({ length: 12 }, (_, index) => {
                    const width = index + 1;
                    return { value: String(width), label: `${width} px` };
                }),
                String(drawingDefaults.width),
                (value: any) => updateDrawingDefaults({
                    width: Number(value) || 4 })));
        const makeOpacityControl = (
            key: 'opacity' | 'fillOpacity',
            className: string,
            title: string,
        ): HTMLDivElement => {
            const wrap = document.createElement('div');
            wrap.className = 'desk-settings-control desk-settings-slider';
            const input = document.createElement('input');
            input.type = 'range';
            input.className = `desk-settings-range ${className}`;
            input.min = '0.05';
            input.max = '1';
            input.step = '0.05';
            const initial = Number(drawingDefaults[key] ?? 1);
            input.value = String(Number.isFinite(initial) ? initial : 1);
            input.title = title;
            const label = document.createElement('span');
            label.className = 'desk-settings-range-value';
            label.textContent = `${Math.round(Number(input.value) * 100)}%`;
            input.addEventListener('input', () => {
                const value = Math.max(0.05, Math.min(1,
                    Number(input.value) || 1));
                label.textContent = `${Math.round(value * 100)}%`;
                updateDrawingDefaults({ [key]: value });
            });
            wrap.append(input, label);
            return wrap;
        };
        pg._row('drawing_default_opacity', '默认线条透明度',
            '新建画线的默认线条不透明度（5%–100%；也可在样式条调整后点「默认」保存）',
            makeOpacityControl('opacity', 'drawing-default-opacity',
                '默认线条透明度'));
        pg._row('drawing_default_fill_opacity', '默认填充透明度',
            '新建填充类画线（矩形 / 通道 / 仓位等）的默认填充不透明度（5%–100%）',
            makeOpacityControl('fillOpacity',
                'drawing-default-fill-opacity', '默认填充透明度'));
        pg._row('drawing_default_reset', '恢复画线默认样式',
            '恢复默认颜色 #1E80F0 / 实线 / 4 px / 透明度 100%',
            pg._button('恢复默认', () => pg.options.onSetting(
                'drawing_defaults', {
                    lineColor: '#1E80F0', lineStyle: 0, width: 4,
                    opacity: 1, fillOpacity: 1,
                })));
        const toolDefaults = (v.drawing_tool_defaults
            && typeof v.drawing_tool_defaults === 'object')
            ? v.drawing_tool_defaults as Record<string, unknown> : {};
        const toolDefaultCount = Object.keys(toolDefaults).length;
        pg._row('drawing_tool_defaults', '画线工具默认样式 / 参数',
            toolDefaultCount
                ? `已保存 ${toolDefaultCount} 个工具的独立默认值：`
                    + Object.keys(toolDefaults).slice(0, 8).join(' / ')
                    + '（样式条「默认」按钮保存；未设置时用全局默认样式兜底）'
                : '按工具独立保存的默认样式与参数（样式条「默认」按钮保存；'
                    + '未设置时用全局默认样式兜底）',
            pg._button('清除画线工具默认', () =>
                pg.options.onSetting('drawing_tool_defaults', {})));
        // O9/A4 逐工具管理：添加任意工具 + 颜色 / 线型 / 线宽 + 参数 + 清除 ✓
        const toolTypes = Object.keys(toolDefaults).sort();
        pg._section('画线工具默认值管理');
        {
            const addWrap = document.createElement('div');
            addWrap.className = 'desk-settings-inline '
                + 'desk-settings-add-tool-default';
            const picker = pg._select(
                Object.keys(TOOL_DEFAULT_LABELS).sort().map((key) => ({
                    value: key,
                    label: getAppLanguage() === 'en'
                        ? `${settingsT(TOOL_DEFAULT_LABELS[key])} (${key})`
                        : `${TOOL_DEFAULT_LABELS[key]}（${key}）`,
                })),
                String(Object.keys(TOOL_DEFAULT_LABELS).sort()[0] || ''),
                () => undefined);
            picker.className += ' desk-settings-tool-picker';
            const addBtn = pg._button('添加工具默认', () => {
                const picked = String(picker.value || '');
                if (!picked) return;
                const existing = (toolDefaults[picked]
                    && typeof toolDefaults[picked] === 'object')
                    ? toolDefaults[picked] as Record<string, unknown> : {};
                pg.options.onSetting('drawing_tool_defaults', {
                    ...toolDefaults,
                    [picked]: {
                    ...(existing && Object.keys(existing).length
                        ? {} : drawingDefaults),
                    ...existing,
                    },
                });
            });
            addBtn.className += ' desk-settings-tool-add';
            addWrap.append(picker, addBtn);
            const row = document.createElement('div');
            row.className = 'desk-settings-row';
            const text = document.createElement('div');
            text.className = 'desk-settings-text';
            const title = document.createElement('div');
            title.className = 'desk-settings-name';
            title.textContent = '添加 / 管理画线工具默认值';
            const desc = document.createElement('div');
            desc.className = 'desk-settings-desc';
            desc.textContent = '选择画线工具添加默认值；每个工具可编辑颜色 / 线型 / '
                + '线宽与全部参数，也可单独清除。';
            text.append(title, desc);
            const right = document.createElement('div');
            right.className = 'desk-settings-control';
            right.appendChild(addWrap);
            row.append(text, right);
            pg.body.appendChild(row);
        }
        if (toolTypes.length) {
            for (const type of toolTypes) {
                const raw = toolDefaults[type];
                const entry = raw && typeof raw === 'object'
                    ? raw as Record<string, unknown> : {};
                const defaults = drawingDefaultsOf(entry);
                const updateTool = (patch: Record<string, unknown>): void => {
                    pg.options.onSetting('drawing_tool_defaults', {
                        ...toolDefaults, [type]: { ...entry, ...patch },
                    });
                };
                const removeTool = (): void => {
                    const next = { ...toolDefaults };
                    delete next[type];
                    pg.options.onSetting('drawing_tool_defaults', next);
                };
                const control = document.createElement('div');
                control.className = 'desk-settings-inline '
                    + 'desk-settings-tool-defaults';
                const color = document.createElement('input');
                color.type = 'color';
                color.className = 'desk-settings-input '
                    + 'desk-settings-tool-color';
                color.title = settingsT('{name} 默认颜色', {
                    name: settingsT(toolDefaultLabel(type)),
                });
                color.value = defaults.lineColor;
                color.style.minWidth = '42px';
                color.style.padding = '0 2px';
                color.addEventListener('input', () =>
                    updateTool({ lineColor: color.value }));
                const style = pg._select(
                    [{ value: '0', label: '实线' },
                     { value: '1', label: '点线' },
                     { value: '2', label: '虚线' },
                     { value: '3', label: '长虚线' },
                     { value: '4', label: '稀疏点线' }],
                    String(defaults.lineStyle),
                    (value: any) => updateTool({
                        lineStyle: Number(value) || 0 }));
                style.className += ' desk-settings-tool-style';
                style.title = settingsT('{name} 默认线型', {
                    name: settingsT(toolDefaultLabel(type)),
                });
                const width = pg._select(
                    Array.from({ length: 12 }, (_, index) => {
                        const value = index + 1;
                        return { value: String(value),
                            label: `${value}px` };
                    }),
                    String(defaults.width),
                    (value: any) => updateTool({
                        width: Number(value) || 4 }));
                width.className += ' desk-settings-tool-width';
                width.title = settingsT('{name} 默认线宽', {
                    name: settingsT(toolDefaultLabel(type)),
                });
                const clear = pg._button('清除此工具', removeTool);
                clear.className += ' desk-settings-tool-clear';
                const detail = document.createElement('div');
                detail.className = 'desk-settings-tool-detail';
                detail.dataset.tool = type;
                detail.style.display = 'none';
                const params = pg._button('参数…', () => {
                    const open = detail.style.display === 'none';
                    detail.style.display = open ? '' : 'none';
                    if (!open) return;
                    void (async () => {
                        try {
                            const mod = await import(
                                '../drawing/tool-settings');
                            const fields = mod.toolSettingFields(type,
                                entry as Record<string, any>);
                            detail.textContent = '';
                            if (!fields.length) {
                                detail.textContent = settingsT('该工具没有可编辑参数');
                                return;
                            }
                            const controls: Array<{
                                field: any; input: HTMLElement;
                                read?: () => unknown;
                            }> = [];
                            const commitFields = (): void => {
                                const raw: Record<string, unknown> = {};
                                for (const item of controls) {
                                    if (item.read) {
                                        raw[item.field.key] = item.read();
                                        continue;
                                    }
                                    const input = item.input as HTMLInputElement
                                        | HTMLSelectElement
                                        | HTMLTextAreaElement;
                                    raw[item.field.key] =
                                        item.field.type === 'checkbox'
                                            ? (input as HTMLInputElement)
                                                .checked
                                            : input.value;
                                }
                                updateTool(mod.toolSettingPatch(type, raw));
                            };
                            for (const field of fields) {
                                const line = document.createElement('label');
                                line.className = 'desk-settings-tool-field';
                                const nameEl = document.createElement('span');
                                nameEl.className = 'desk-settings-tool-field-label';
                                nameEl.textContent = field.label;
                                let input: HTMLElement;
                                if (field.type === 'checkbox') {
                                    const el = document.createElement('input');
                                    el.type = 'checkbox';
                                    el.className = 'desk-settings-tool-field-input';
                                    el.checked = !!field.value;
                                    el.addEventListener('change', commitFields);
                                    input = el;
                                } else if (field.type === 'select') {
                                    const el = pg._select(
                                        (field.options || []).map(
                                            (option: any) => ({
                                                value: String(option.value),
                                                label: String(option.label),
                                            })),
                                        String(field.value ?? ''),
                                        () => commitFields());
                                    el.className += ' desk-settings-tool-field-input';
                                    input = el;
                                } else if (field.type === 'textarea') {
                                    const el = document.createElement('textarea');
                                    el.className = 'desk-settings-input '
                                        + 'desk-settings-tool-field-input';
                                    el.value = String(field.value ?? '');
                                    el.rows = 3;
                                    el.addEventListener('change', commitFields);
                                    input = el;
                                } else {
                                    const el = document.createElement('input');
                                    el.className = 'desk-settings-input '
                                        + 'desk-settings-tool-field-input';
                                    el.type = field.type === 'number'
                                        ? 'number' : (field.type === 'color'
                                            ? 'color' : 'text');
                                    if (field.type === 'number') {
                                        if (field.min !== undefined) {
                                            el.min = String(field.min);
                                        }
                                        if (field.max !== undefined) {
                                            el.max = String(field.max);
                                        }
                                        if (field.step !== undefined) {
                                            el.step = String(field.step);
                                        }
                                    }
                                    el.value = String(field.value ?? '');
                                    el.addEventListener('change', commitFields);
                                    input = el;
                                }
                                controls.push({ field, input });
                                line.append(nameEl, input);
                                detail.appendChild(line);
                            }
                        } catch { /* ignore */ }
                    })();
                });
                params.className += ' desk-settings-tool-params';
                control.append(color, style, width, params, clear);
                const otherKeys = Object.keys(entry).filter((key) =>
                    key !== 'lineColor' && key !== 'lineStyle'
                    && key !== 'width' && key !== 'text');
                const desc = settingsT('覆盖全局默认样式；')
                    + (otherKeys.length
                        ? settingsT('已保存参数：{keys}', {
                            keys: otherKeys.slice(0, 8).join(' / '),
                        })
                        : settingsT('仅样式（未保存额外参数）'));
                pg._row(`drawing_tool_${type}`,
                    settingsT('默认 · {name}', { name: settingsT(toolDefaultLabel(type)) }),
                    desc, control);
                pg.body.appendChild(detail);
            }
        }

        pg._section('默认图表样式');
        const globalDefaults = globalDefaultsOf(pg);
        pg._row('chart_defaults', '全局默认图表样式',
            '所有图表默认继承；每张图可在图表设置中单独覆盖。'
            + '含坐标轴、网格、背景、蜡烛、十字线、水印、叠加层、模板等',
            pg._button('编辑默认样式…', () =>
                openGlobalChartDefaults(pg)));
        pg._row('default_price_mode', '默认价格坐标',
            '新图表默认的价格坐标（普通 / 对数 / 百分比 / 实际对数）',
            pg._select(
                [{ value: 'normal', label: '普通' },
                 { value: 'log', label: '对数' },
                 { value: 'percent', label: '百分比' },
                 { value: 'real-log', label: '实际对数' }],
                String(globalDefaults.extra.axes.mode || 'normal'),
                (value: any) => updateGlobalDefaults(pg, (snap: any) => {
                    snap.extra.axes.mode = value as
                        ChartSettingsSnapshot['extra']['axes']['mode'];
                })));
        pg._row('default_background', '默认背景类型',
            '新图表默认背景：默认（无背景色）/ 单色 / 渐变',
            pg._select(
                [{ value: 'none', label: '默认' },
                 { value: 'solid', label: '单色' },
                 { value: 'gradient', label: '渐变' }],
                String(globalDefaults.background.mode || 'none'),
                (value: any) => updateGlobalDefaults(pg, (snap: any) => {
                    snap.background = {
                        ...snap.background,
                        mode: value as ChartSettingsSnapshot['background']['mode'],
                    };
                })));
        pg._row('default_timezone', '默认时区',
            settingsT('新图表默认使用的时间区（之后可在单张图的「图表设置 → 商品代码」单独修改）；中文默认东八区，英文默认 UTC'),
            pg._select(
                CHART_TIMEZONE_OPTIONS.map((item) => ({
                    value: item.value, label: item.label,
                })),
                normalizeChartTimezone(globalDefaults.timezone),
                (value: any) => updateGlobalDefaults(pg, (snap: any) => {
                    snap.timezone = normalizeChartTimezone(value);
                })));
        pg._row('chart_status_auto_hide_seconds', '信息提醒自动关闭',
            '图表右上角信息提醒的倒计时关闭时间（10–60 秒；也可以直接点提醒上的 × 关闭）',
            pg._select(
                [10, 20, 30, 40, 50, 60].map((value) => ({
                    value: String(value),
                    label: settingsT('{n} 秒', { n: value }),
                })),
                String([10, 20, 30, 40, 50, 60].includes(
                    Number(v.chart_status_auto_hide_seconds || 10))
                    ? Number(v.chart_status_auto_hide_seconds || 10) : 10),
                (value: any) => pg.options.onSetting(
                    'chart_status_auto_hide_seconds', Number(value) || 10)));
        pg._section('默认颜色（原图表颜色）');
        pg._row('cursor', '鼠标标签颜色', '设置鼠标悬停时标签的背景颜色',
            pg._colorPicker(String(v.chart_color_crosshair || ''),
                (value: any) => pg.options.onSetting('chart_color_crosshair',
                    value)));
        pg._row('crosshair_style', '十字线样式',
            '鼠标十字线预设（常规 / TradingView / 原生 / 霓虹 / 细点线）',
            pg._select(
                CROSSHAIR_PRESETS.map((item: any) => ({
                    value: item.value, label: item.label,
                })),
                String(v.chart_crosshair_style || 'classic'),
                (value: any) => pg.options.onSetting(
                    'chart_crosshair_style', value)));
        pg._row('up', '上涨颜色', '设置K线上涨时的颜色（阳线）',
            pg._colorPicker(String(v.chart_color_up || ''),
                (value: any) => pg.options.onSetting('chart_color_up', value)));
        pg._row('down', '下跌颜色', '设置K线下跌时的颜色（阴线）',
            pg._colorPicker(String(v.chart_color_down || ''),
                (value: any) => pg.options.onSetting('chart_color_down', value)));
        pg._section('指标刷新');
        pg._row('chart', '指标/策略图表更新频率',
            '主图 / 副图 / VP / 表格，以及策略 Strategy.__init__ 里的指标'
            + '重算，全部按这一个频率更新（10–3000ms；实际最快受 500ms'
            + ' 看盘节拍限制）。策略逻辑 next 的频率由「新K线next / on_close」'
            + '决定，不单独占用刷新频率。',
            pg._slider(10, 3000,
                Number(v.indicator_refresh_interval_ms || 1000),
                (value: any) => pg.options.onSetting(
                    'indicator_refresh_interval_ms', value)));
        pg._row('chart', 'VP / 表格只在新 K 线更新',
            '开启后 VP 图 / 动态表格只在出现新 K 线时更新'
            + '（默认关闭 = 按上面的统一频率刷新；开启后开销最低）',
            pg._switch(v.indicator_custom_new_bar === true, (checked: any) =>
                pg.options.onSetting('indicator_custom_new_bar', checked)));
        pg._row('chart', 'K 线推送',
            'K 线不受指标刷新设置影响，始终保持即时推送',
            document.createElement('span'));
    }

    /** 当前全局默认图表样式（设置页统一编辑入口 ✓） */
    function globalDefaultsOf(pg: any): ChartSettingsSnapshot {
        return globalDefaultsFromSettings(
            pg.options.values as unknown as Record<string, unknown>,
            'realtime', pg.options.theme);
    }

    function updateGlobalDefaults(
            pg: any, mutate: (snapshot: ChartSettingsSnapshot) => void): void {
        const snapshot = globalDefaultsOf(pg);
        mutate(snapshot);
        const clean = normalizeChartSettingsSnapshot(
            snapshot, globalDefaultsOf(pg));
        pg.options.onSetting('chart_defaults', clean);
    }

    function openGlobalChartDefaults(pg: any): void {
        const theme = pg.options.theme;
        const snapshot = globalDefaultsOf(pg);
        const defaults = defaultChartSettingsSnapshot({ theme });
        const save = () => {
            const clean = normalizeChartSettingsSnapshot(snapshot, defaults);
            pg.options.onSetting('chart_defaults', clean);
        };
        const setField = (key: string, value: unknown) => {
            if (key === 'watermark') snapshot.watermark = !!value;
            else if (key === 'ta_badge') snapshot.taBadge = !!value;
            else if (key === 'crosshair') {
                snapshot.crosshair = value as ChartSettingsSnapshot['crosshair'];
            } else if (key === 'tooltip') snapshot.tooltip = !!value;
            else if (key === 'snapIndicator') snapshot.snapIndicator = !!value;
            else if (key === 'paneRatio') {
                snapshot.paneRatio = Number(value) || 3;
            } else if (key === 'compareCandle' && value
                    && typeof value === 'object') {
                snapshot.compareCandle = value as
                    ChartSettingsSnapshot['compareCandle'];
            } else if (key === 'timezone') {
                snapshot.timezone = normalizeChartTimezone(value);
            } else return;
            save();
        };
        openChartSettings({
            title: settingsT('全局默认图表样式'),
            subtitle: settingsT('新图表自动继承；单图可在「图表设置」中覆盖'),
            values: snapshot,
            defaults,
            onExtra: (extra: any) => { snapshot.extra = extra; save(); },
            onBodyColors: (up, down) => {
                snapshot.bodyUp = up; snapshot.bodyDown = down; save();
            },
            onSetting: setField,
            onBackground: (background) => {
                snapshot.background = background; save();
            },
            onTickets: (on: any) => { snapshot.tickets = on; save(); },
            onPositionLine: (on: any) => { snapshot.positionLine = on; save(); },
            onOrderLine: (on: any) => { snapshot.orderLine = on; save(); },
            onAlertLines: (on: any) => { snapshot.alertLines = on; save(); },
            onEvents: (on: any) => { snapshot.events = on; save(); },
        });
    }

    // ------------------------------------------------------------ 图表颜色
export function renderChartColors(pg: any): void {
        const v = pg.options.values || {};
        pg._title('图表颜色');
        pg._row('cursor', '鼠标标签颜色', '设置鼠标悬停时标签的背景颜色',
            pg._colorPicker(String(v.chart_color_crosshair || ''),
                (value: any) => pg.options.onSetting('chart_color_crosshair',
                    value)));
        pg._row('up', '上涨颜色', '设置K线上涨时的颜色（阳线）',
            pg._colorPicker(String(v.chart_color_up || ''),
                (value: any) => pg.options.onSetting('chart_color_up', value)));
        pg._row('down', '下跌颜色', '设置K线下跌时的颜色（阴线）',
            pg._colorPicker(String(v.chart_color_down || ''),
                (value: any) => pg.options.onSetting('chart_color_down', value)));
    }

    // ------------------------------------------------------------ 小部件
