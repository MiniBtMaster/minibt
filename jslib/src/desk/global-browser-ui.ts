/** 全局画线浏览器 UI（按需加载：不把 tool-registry / extra-tools 打进 chart-core ✓） */
import {
    batchPatchBrowserRows, filterBrowserRows, groupBrowserRows,
    rowsToCsv, rowsToJson,
} from '../drawing/global-browser';

export function renderGlobalDrawingBrowser(page: any,
                                      rawRows: any[]): void {
    try { document.body.querySelector('.drawing-global-browser')
        ?.remove?.(); } catch { /* ignore */ }
    const panel = document.createElement('div');
    panel.className = 'drawing-global-browser';
    const title = document.createElement('div');
    title.className = 'drawing-global-browser-title';
    title.textContent = '全局画线浏览器（跨图表 / 跨合约）';
    panel.appendChild(title);
    const filters = document.createElement('div');
    filters.className = 'drawing-browser-filters';
    const search = document.createElement('input');
    search.type = 'search';
    search.className = 'drawing-browser-search';
    search.placeholder = '搜索名称 / 类型 / 标签 / 合约键…';
    const type = document.createElement('select');
    type.className = 'drawing-browser-type';
    const types = new Set<string>();
    for (const row of rawRows) {
        if (row.type) types.add(String(row.type));
    }
    for (const [value, label] of [['all', '全部类型'],
        ...[...types].sort().map((value) => [value, value] as [string, string])]) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = label;
        type.appendChild(option);
    }
    const tag = document.createElement('input');
    tag.type = 'text';
    tag.className = 'drawing-browser-tag';
    tag.placeholder = '标签';
    const color = document.createElement('input');
    color.type = 'text';
    color.className = 'drawing-browser-color';
    color.placeholder = '颜色 #hex';
    const alertSel = document.createElement('select');
    alertSel.className = 'drawing-browser-alert';
    for (const [value, label] of [['all', '全部预警'],
        ['alerted', '有预警'], ['none', '无预警']]) {
        const option = document.createElement('option');
        option.value = value; option.textContent = label;
        alertSel.appendChild(option);
    }
    const hiddenSel = document.createElement('select');
    hiddenSel.className = 'drawing-browser-hidden';
    for (const [value, label] of [['all', '全部显隐'],
        ['visible', '显示中'], ['hidden', '已隐藏']]) {
        const option = document.createElement('option');
        option.value = value; option.textContent = label;
        hiddenSel.appendChild(option);
    }
    const lockedSel = document.createElement('select');
    lockedSel.className = 'drawing-browser-locked';
    for (const [value, label] of [['all', '全部锁定'],
        ['unlocked', '未锁定'], ['locked', '已锁定']]) {
        const option = document.createElement('option');
        option.value = value; option.textContent = label;
        lockedSel.appendChild(option);
    }
    const keyInput = document.createElement('input');
    keyInput.type = 'text';
    keyInput.className = 'drawing-browser-key';
    keyInput.placeholder = '合约 / 键';
    filters.append(search, type, tag, color, keyInput, alertSel,
        hiddenSel, lockedSel);
    panel.appendChild(filters);
    const toolbar = document.createElement('div');
    toolbar.className = 'drawing-browser-toolbar';
    const selectedIds = new Set<string>();
    const list = document.createElement('div');
    list.className = 'drawing-browser-list';
    const render = () => {
        selectedIds.clear();
        list.textContent = '';
        const rows = filterBrowserRows(rawRows, {
            query: search.value, type: type.value, tag: tag.value,
            color: color.value, key: keyInput.value,
            alertState: alertSel.value as any,
            hiddenState: hiddenSel.value as any,
            lockedState: lockedSel.value as any,
        });
        const count = document.createElement('div');
        count.className = 'drawing-browser-count';
        count.textContent = `匹配 ${rows.length} / ${rawRows.length} 条`;
        list.appendChild(count);
        for (const group of groupBrowserRows(rows)) {
            const section = document.createElement('div');
            section.className = 'drawing-browser-group';
            const head = document.createElement('div');
            head.className = 'drawing-browser-group-head';
            head.textContent = `${group.key} (${group.rows.length})`;
            section.appendChild(head);
            for (const row of group.rows) {
                const line = document.createElement('label');
                line.className = 'drawing-browser-row';
                const check = document.createElement('input');
                check.type = 'checkbox';
                check.className = 'drawing-browser-check';
                check.dataset.id = `${row.key}::${row.id}`;
                check.dataset.rowId = row.id;
                check.addEventListener('change', () => {
                    if (check.checked) selectedIds.add(row.id);
                    else selectedIds.delete(row.id);
                });
                const text = document.createElement('span');
                text.textContent = `${row.type} · ${row.label}`
                    + (row.group ? ` · ${row.group}` : '')
                    + ` · ${row.color || ''}`
                    + (row.hidden ? ' · 隐藏' : '')
                    + (row.locked ? ' · 锁定' : '')
                    + (row.alertCount ? ` · 🔔${row.alertCount}` : '');
                line.append(check, text);
                section.appendChild(line);
            }
            list.appendChild(section);
        }
    };
    for (const el of [search, tag, color, keyInput]) {
        el.addEventListener('input', render);
    }
    for (const el of [type, alertSel, hiddenSel, lockedSel]) {
        el.addEventListener('change', render);
    }
    panel.appendChild(list);
    const batch = (action: 'hide' | 'show' | 'lock' | 'unlock'
        | 'delete' | 'export_json' | 'export_csv' | 'close') => {
        if (action === 'close') { panel.remove(); return; }
        if (action === 'export_json' || action === 'export_csv') {
            const rows = filterBrowserRows(rawRows, {
                query: search.value, type: type.value, tag: tag.value,
                color: color.value, key: keyInput.value,
                alertState: alertSel.value as any,
                hiddenState: hiddenSel.value as any,
                lockedState: lockedSel.value as any,
            });
            const text = action === 'export_csv'
                ? rowsToCsv(rows) : rowsToJson(rows);
            page._downloadTextFile?.(action === 'export_csv'
                ? 'drawings-browser.csv' : 'drawings-browser.json',
                text, action === 'export_csv' ? 'text/csv'
                    : 'application/json');
            return;
        }
        if (!selectedIds.size) {
            page.options?.onToast?.('info', '先勾选要操作的画线');
            return;
        }
        const patches = batchPatchBrowserRows(rawRows, [...selectedIds],
            action);
        for (const [key, items] of Object.entries(patches)) {
            page.options?.onCommand?.('save_drawings', { key, items });
        }
        page.options?.onToast?.('success',
            `已对 ${selectedIds.size} 条画线执行 ${action}`);
        panel.remove();
        page.options?.onCommand?.('drawings', { browser: true });
    };
    const defs: Array<[string, string]> = [
        ['hide', '隐藏'], ['show', '显示'], ['lock', '锁定'],
        ['unlock', '解锁'], ['delete', '删除'],
        ['export_json', '导出 JSON'], ['export_csv', '导出 CSV'],
        ['close', '关闭'],
    ];
    for (const [action, label] of defs) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = `drawing-browser-batch drawing-browser-${action}`;
        btn.dataset.action = action;
        btn.textContent = label;
        btn.addEventListener('click', () => batch(action as any));
        toolbar.appendChild(btn);
    }
    panel.append(toolbar, list);
    document.body.appendChild(panel);
    render();
}
