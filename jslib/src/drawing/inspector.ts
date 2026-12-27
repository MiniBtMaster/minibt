/** 最后一轮 Item 1：统一画线 Inspector（批量属性 / 动态文本 / 标签 / 预警相关字段）✓ */
import { parseVisibility, serializeVisibility } from './visibility';

export interface InspectorFieldDef {
    key: string;
    label: string;
    type: 'text' | 'textarea' | 'number' | 'color' | 'select' | 'checkbox';
    group: 'basic' | 'style' | 'fill' | 'label' | 'state';
    options?: Array<{ value: string; label: string }>;
    min?: number;
    max?: number;
    step?: number;
}

export const INSPECTOR_FIELDS: InspectorFieldDef[] = [
    { key: 'name', label: '名称', type: 'text', group: 'basic' },
    { key: 'text', label: '文字内容（支持动态变量）', type: 'textarea', group: 'basic' },
    { key: 'group', label: '分组', type: 'text', group: 'basic' },
    { key: 'tags', label: '标签（逗号分隔）', type: 'text', group: 'basic' },
    { key: 'condition', label: '预警/策略条件（如 touch）', type: 'text', group: 'basic' },
    { key: 'lineColor', label: '线条颜色', type: 'color', group: 'style' },
    { key: 'lineStyle', label: '线型', type: 'select', group: 'style',
        options: [
            { value: '0', label: '实线' }, { value: '1', label: '点线' },
            { value: '2', label: '虚线' }, { value: '3', label: '长虚线' },
            { value: '4', label: '点划线' },
        ] },
    { key: 'width', label: '线宽', type: 'number', group: 'style', min: 1, max: 12, step: 1 },
    { key: 'opacity', label: '线条透明度（0.05–1）', type: 'number', group: 'style', min: 0.05, max: 1, step: 0.05 },
    { key: 'fillColor', label: '填充颜色', type: 'color', group: 'fill' },
    { key: 'fillOpacity', label: '填充透明度（0.05–1）', type: 'number', group: 'fill', min: 0.05, max: 1, step: 0.05 },
    { key: 'textColor', label: '文字颜色', type: 'color', group: 'label' },
    { key: 'backgroundColor', label: '背景颜色', type: 'color', group: 'label' },
    { key: 'fontSize', label: '字号', type: 'number', group: 'label', min: 8, max: 48, step: 1 },
    { key: 'textAlign', label: '文本对齐', type: 'select', group: 'label',
        options: [{ value: 'left', label: '左对齐' },
            { value: 'center', label: '居中' }, { value: 'right', label: '右对齐' }] },
    { key: 'maxWidth', label: '最大宽度（0=不换行）', type: 'number', group: 'label', min: 0, max: 1600, step: 10 },
    { key: 'borderRadius', label: '圆角', type: 'number', group: 'label', min: 0, max: 40, step: 1 },
    { key: 'shadow', label: '文字阴影', type: 'checkbox', group: 'label' },
    { key: 'avoidOverlaps', label: '标签避让', type: 'checkbox', group: 'label' },
    { key: 'autoRotate', label: '沿线段自动旋转', type: 'checkbox', group: 'label' },
    { key: 'locked', label: '锁定', type: 'checkbox', group: 'state' },
    { key: 'hidden', label: '隐藏', type: 'checkbox', group: 'state' },
    { key: 'sync', label: '同步方式', type: 'select', group: 'state',
        options: [{ value: '', label: '不同步' },
            { value: 'layout', label: '同布局同步' }] },
    { key: 'visibility', label: '周期可见性（如 minutes:5-30; days:off）',
        type: 'text', group: 'state' },
];

export interface DrawingInspectorPatch {
    options: Record<string, any>;
    name?: string;
    group?: string;
    tags?: string[];
    locked?: boolean;
    hidden?: boolean;
    sync?: 'layout' | null;
    condition?: string;
    visibilityText?: string;
}

export type InspectorDraft = Record<string, unknown>;

/** 把草稿（''=不修改 / 混合占位 '混合'=不修改）规范化成 patch ✓ */
export function normalizeInspectorDraft(
    draft: InspectorDraft,
): DrawingInspectorPatch {
    const out: DrawingInspectorPatch = { options: {} };
    const cleanText = (value: unknown): string | null => {
        if (value === undefined || value === null) return null;
        const text = String(value);
        if (text === '' || text === '混合') return null;
        return text;
    };
    const name = cleanText(draft.name);
    if (name !== null) out.name = name;
    const text = draft.text;
    if (text !== undefined && text !== null && String(text) !== ''
            && String(text) !== '混合') {
        out.options.text = String(text);
    }
    const group = cleanText(draft.group);
    if (group !== null) out.group = group;
    if (draft.tags !== undefined && draft.tags !== null
            && String(draft.tags) !== '' && String(draft.tags) !== '混合') {
        out.tags = String(draft.tags).split(/[,，;]/)
            .map((part) => part.trim()).filter(Boolean);
    }
    const condition = cleanText(draft.condition);
    if (condition !== null) {
        out.condition = condition;
        out.options.condition = condition;
    }
    const colors = ['lineColor', 'fillColor', 'textColor', 'backgroundColor'];
    for (const key of colors) {
        const value = cleanText(draft[key]);
        if (value !== null && /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(value)) {
            out.options[key] = value;
        }
    }
    const numbers: Array<[string, number, number]> = [
        ['lineStyle', 0, 4], ['width', 1, 12],
        ['fontSize', 8, 48], ['maxWidth', 0, 1600],
        ['borderRadius', 0, 40],
    ];
    for (const [key, min, max] of numbers) {
        const raw = draft[key];
        if (raw === undefined || raw === null || raw === ''
                || raw === '混合') continue;
        const num = Number(raw);
        if (!Number.isFinite(num)) continue;
        out.options[key] = key === 'width' || key === 'fontSize'
            ? Math.max(min, Math.min(max, Math.round(num)))
            : Math.max(min, Math.min(max, num));
    }
    for (const key of ['opacity', 'fillOpacity']) {
        const raw = draft[key];
        if (raw === undefined || raw === null || raw === ''
                || raw === '混合') continue;
        const num = Number(raw);
        if (Number.isFinite(num)) {
            out.options[key] = Math.max(0.05, Math.min(1, num));
        }
    }
    if (draft.textAlign !== undefined && draft.textAlign !== ''
            && draft.textAlign !== '混合'
            && ['left', 'center', 'right'].includes(String(draft.textAlign))) {
        out.options.textAlign = String(draft.textAlign);
    }
    for (const key of ['shadow', 'avoidOverlaps', 'autoRotate']) {
        if (typeof draft[key] === 'boolean') out.options[key] = draft[key];
    }
    if (typeof draft.locked === 'boolean') out.locked = draft.locked;
    if (typeof draft.hidden === 'boolean') out.hidden = draft.hidden;
    if (draft.sync !== undefined && draft.sync !== '混合') {
        const value = String(draft.sync || '');
        if (value === 'layout') out.sync = 'layout';
        else if (value === '') out.sync = null;
    }
    const visibilityRaw = cleanText(draft.visibility);
    if (visibilityRaw !== null) {
        out.visibilityText = visibilityRaw;
        out.options.visibility = parseVisibility(visibilityRaw);
    }
    if (out.tags) out.options.tags = out.tags.slice();
    return out;
}

/** 字段在选中多对象中的值（一致返回值 / 不一致返回 null=混合）✓ */
export function inspectorMixedValue(
    items: Array<Record<string, any>>, key: string,
): unknown | null {
    if (!items.length) return undefined;
    const values = items.map((item) => {
        const options = item.options || {};
        if (key === 'name') return item.name ?? options.name ?? '';
        if (key === 'group') return item.group ?? options.group ?? '';
        if (key === 'tags') return (options.tags || item.tags || []).join(', ');
        if (key === 'locked') return options.locked === true;
        if (key === 'hidden') return item.hidden === true || options.hidden === true;
        if (key === 'sync') return item.sync || options.sync || '';
        if (key === 'condition') return options.condition ?? '';
        if (key === 'opacity') {
            const raw = options.opacity ?? 1;
            return Number(raw);
        }
        if (key === 'visibility') {
            return serializeVisibility(options.visibility);
        }
        return options[key] ?? item[key] ?? '';
    });
    const first = JSON.stringify(values[0]);
    return values.every((value) => JSON.stringify(value) === first)
        ? values[0] : null;
}

/** 批量把 patch 应用到 items 的副本（纯函数，测试 / 离线导入用）✓ */
export function applyInspectorPatchToItems(
    items: Array<Record<string, any>>, patch: DrawingInspectorPatch,
): Array<Record<string, any>> {
    const out: Array<Record<string, any>> = [];
    for (const raw of items || []) {
        const item = JSON.parse(JSON.stringify(raw || {}));
        const options = { ...(item.options || {}) };
        for (const [key, value] of Object.entries(patch.options || {})) {
            if (key === 'tags') options.tags = [...(value as string[])];
            else if (key === 'visibility') {
                options.visibility = value;
            } else if (key === 'opacity') {
                // 保留在 options 里，同时由宿主应用到线条颜色
                options._styleOpacity = Number(value);
            } else if (key === 'locked') {
                options.locked = !!value;
            } else options[key] = value;
        }
        if (patch.name !== undefined) {
            item.name = patch.name;
            options.name = patch.name;
        }
        if (patch.group !== undefined) {
            item.group = patch.group;
            options.group = patch.group;
        }
        if (patch.locked !== undefined) {
            options.locked = !!patch.locked;
            item.locked = !!patch.locked;
        }
        if (patch.hidden !== undefined) {
            item.hidden = !!patch.hidden;
            options.hidden = !!patch.hidden;
        }
        if (patch.sync !== undefined) {
            if (patch.sync === 'layout') item.sync = 'layout';
            else delete item.sync;
        }
        item.options = options;
        out.push(item);
    }
    return out;
}

/** 给 Inspector 使用的目标范围名称 ✓ */
export const INSPECTOR_SCOPES = [
    { value: 'current', label: '当前格（选中/无选中=全部）' },
    { value: 'layout', label: '同布局所有格' },
    { value: 'key', label: '同键所有图表 / 窗口' },
] as const;
