/**
 * 标注 / 图标 / 文本标记的 DOM 节点池辅助（第 6 项）。
 *
 * 高频 tick、时间轴缩放都会调用 `_renderMarkerTexts()`；以前每次都
 * `layer.textContent = ''` 全量重建（注解节点里还有多个事件监听 / 表格 / 图片），
 * 鼠标悬停与拖动时会不断重排。这里用「id → 节点」缓存：
 *
 *   - 记录对象 / 结构签名没变 → 复用原节点，只更新 `left/top` 等几何属性；
 *   - 签名变化（颜色 / 字号 / 表格行列 / 图标类型 / 图片等）→ 重建该节点；
 *   - 表格单元格 / 注解文字编辑不进入签名：编辑中的 DOM 不会被下一拍冲掉 ✓。
 */
import type { MarkerRecord } from './chart-view';
import {
    iconValueOfRecord, type ChartIconKind,
} from './chart-icon-catalog';

export type MarkerCategory = 'note' | 'icon' | 'text';

export interface MarkerNodeEntry {
    el: HTMLElement;
    record: MarkerRecord;
    sig: string;
    category: MarkerCategory;
}

/** 节点结构签名：变了才重建 DOM（几何位置每次由调用方更新） */
export function markerNodeSignature(
    record: MarkerRecord,
    category: MarkerCategory,
    kind: ChartIconKind | null,
    decimals = 2,
): string {
    if (category === 'note') {
        const noteType = String(record.noteType || '');
        let rows = 0;
        let cols = 0;
        if (noteType === 'table') {
            const table = Array.isArray(record.table) ? record.table : [];
            if (table.length) {
                rows = Math.min(12, table.length);
                cols = 1;
                for (const row of table.slice(0, 12)) {
                    cols = Math.max(cols, Array.isArray(row)
                        ? Math.min(8, row.length) : 1);
                }
            } else {
                rows = 2;
                cols = 2;
            }
        }
        const image = String(record.image || '');
        return [
            'note', noteType, String(record.color || ''),
            Math.max(8, Math.min(40, Number(record.fontSize) || 13)),
            record.fontWeight === 'bold' ? 'b' : 'n',
            noteType === 'price-note' ? Number(record.price) : '',
            rows, cols,
            image ? `${image.length}:${image.slice(-24)}` : '',
            Math.max(0, Math.round(Number(decimals) || 0)),
        ].join('|');
    }
    if (category === 'icon') {
        return ['icon', String(kind || ''),
            String(iconValueOfRecord(record) || '')].join('|');
    }
    return [
        'text', String(record.text || ''), String(record.color || ''),
        Math.max(8, Number(record.fontSize) || 13),
        record.fontWeight === 'bold' ? 'b' : 'n',
        String(record.position || 'aboveBar'),
    ].join('|');
}
