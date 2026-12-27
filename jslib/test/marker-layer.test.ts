import { describe, expect, it } from 'vitest';
import { markerNodeSignature } from '../src/desk/marker-layer';

describe('marker node pool signature (第 6 项)', () => {
    it('table / text content edits do not invalidate the DOM node', () => {
        const record: any = {
            id: 'n1', noteType: 'table', color: '#2962ff', fontSize: 13,
            table: [['a', 'b'], ['c', 'd']],
        };
        const before = markerNodeSignature(record, 'note', null, 2);
        record.table[0][0] = 'edited';
        const after = markerNodeSignature(record, 'note', null, 2);
        expect(after).toBe(before);
        // 文字注解同样只在几何位置变化时复用节点
        const text: any = {id: 't1', noteType: 'text', text: 'hello'};
        const textBefore = markerNodeSignature(text, 'note', null, 2);
        text.text = 'world';
        expect(markerNodeSignature(text, 'note', null, 2)).toBe(textBefore);
    });

    it('structural changes invalidate the node', () => {
        const record: any = {
            id: 'n1', noteType: 'table', color: '#2962ff',
            table: [['a', 'b'], ['c', 'd']],
        };
        const base = markerNodeSignature(record, 'note', null, 2);
        record.table.push(['e', 'f']);           // 添加行 → 重建
        expect(markerNodeSignature(record, 'note', null, 2)).not.toBe(base);
        const table2: any = {...record, table: [['a', 'b'], ['c', 'd']]};
        table2.color = '#ff0000';                // 改颜色 → 重建
        expect(markerNodeSignature(table2, 'note', null, 2)).not.toBe(
            markerNodeSignature({...table2, color: '#2962ff'}, 'note', null, 2));
        // 图片注解缩放只改几何宽度（iconScale 不进签名）
        const img: any = {id: 'i1', noteType: 'image', image: 'data:x'};
        const imgSig = markerNodeSignature(img, 'note', null, 2);
        img.iconScale = 2;
        expect(markerNodeSignature(img, 'note', null, 2)).toBe(imgSig);
    });

    it('icon value / plain text style changes invalidate the node', () => {
        const icon: any = {id: 'e1', shape: 'none', emoji: '😀'};
        const iconSig = markerNodeSignature(icon, 'icon', 'emoji', 2);
        icon.emoji = '🚀';
        expect(markerNodeSignature(icon, 'icon', 'emoji', 2)).not.toBe(iconSig);
        const text: any = {id: 'm1', text: 'A', position: 'aboveBar'};
        const textSig = markerNodeSignature(text, 'text', null, 2);
        text.position = 'belowBar';
        expect(markerNodeSignature(text, 'text', null, 2)).not.toBe(textSig);
    });
});
