/**
 * PI 助手图片浏览器（双击图片标签 → 大图 + 翻页）✓
 *
 * 用户 2026-12-17：粘贴的 image.png 图片标签双击要在 PI 里看大图，
 * 多张时能翻页浏览。
 */
import { beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';
import {
    imageEntriesOf, imageIndexOf, openImageViewer, pageIndex,
} from '../src/desk/pi-image-viewer';

const dataOf = (name: string) => `data:image/png;base64,${name}`;
/** 附件（PI 里的结构：kind='image' + data）→ imageEntriesOf 转成 {name, src} */
const img = (name: string) => ({
    name, kind: 'image', data: dataOf(name),
});
/** 已转好的图片条目（openImageViewer 收 {name, src}） */
const view = (name: string) => ({ name, src: dataOf(name) });
const txt = (name: string) => ({ name, kind: 'text', text: 'hello' });

function findAll(node: any, cls: string): any[] {
    const out: any[] = [];
    const walk = (current: any) => {
        if ((current.className || '').split(/\s+/).includes(cls)) out.push(current);
        for (const child of current.children || []) walk(child);
    };
    walk(node);
    return out;
}

describe('图片浏览器：列表与翻页', () => {
    beforeEach(() => { installDom(); });

    it('pageIndex 循环翻页（最后一张再往后 → 第一张）✓', () => {
        expect(pageIndex(0, 3, 1)).toBe(1);
        expect(pageIndex(2, 3, 1)).toBe(0);
        expect(pageIndex(0, 3, -1)).toBe(2);
        expect(pageIndex(5, 3, 0)).toBe(2);       // 越界先夹住 ✓
        expect(pageIndex(0, 0, 1)).toBe(0);       // 没图 → 0 ✓
    });

    it('imageEntriesOf 只取图片（文本附件不算）✓', () => {
        const rows = imageEntriesOf([img('a.png'), txt('x.py'), img('b.png')]);
        expect(rows.map((row) => row.name)).toEqual(['a.png', 'b.png']);
        expect(imageEntriesOf(undefined)).toEqual([]);
    });

    it('imageIndexOf：附件下标 → 图片下标 ✓', () => {
        const rows = [txt('x.py'), img('a.png'), txt('y.py'), img('b.png')];
        expect(imageIndexOf(rows, 1)).toBe(0);
        expect(imageIndexOf(rows, 3)).toBe(1);
        expect(imageIndexOf(rows, 0)).toBe(-1);   // 不是图片 → -1 ✓
    });

    it('打开 → 计数 `1 / 3`，next / prev 循环，close 移除 ✓', () => {
        const images = [view('a.png'), view('b.png'), view('c.png')];
        const viewer = openImageViewer(images, 0)!;
        expect(viewer).toBeTruthy();
        expect(viewer.count).toBe(3);
        const counter = findAll(viewer.element, 'desk-pi-viewer-counter')[0];
        const picture = findAll(viewer.element, 'desk-pi-viewer-image')[0];
        expect(counter.textContent).toBe('1 / 3');
        expect(picture.src).toContain('a.png');

        viewer.next();
        expect(viewer.index).toBe(1);
        expect(counter.textContent).toBe('2 / 3');
        expect(picture.src).toContain('b.png');

        viewer.prev();
        expect(viewer.index).toBe(0);
        viewer.prev();                    // 第一张再往前 → 最后一张 ✓
        expect(viewer.index).toBe(2);

        viewer.goto(1);
        expect(viewer.index).toBe(1);
        expect(picture.src).toContain('b.png');

        viewer.close();
        expect((document.body as unknown as StubElement).children
            .includes(viewer.element)).toBe(false);
    });

    it('点 ‹ › 按钮也能翻页 ✓', () => {
        const viewer = openImageViewer([view('a.png'), view('b.png')], 0)!;
        const next = findAll(viewer.element, 'desk-pi-viewer-next')[0];
        const prev = findAll(viewer.element, 'desk-pi-viewer-prev')[0];
        next.click();
        expect(viewer.index).toBe(1);
        prev.click();
        expect(viewer.index).toBe(0);
        const counter = findAll(viewer.element, 'desk-pi-viewer-counter')[0];
        expect(counter.textContent).toBe('1 / 2');
    });

    it('只有一张 → 翻页按钮隐藏（数量 > 1 才用得上）✓', () => {
        const viewer = openImageViewer([view('a.png')], 0)!;
        const prev = findAll(viewer.element, 'desk-pi-viewer-prev')[0];
        const next = findAll(viewer.element, 'desk-pi-viewer-next')[0];
        expect(prev.disabled).toBe(true);
        expect(next.disabled).toBe(true);
        expect(prev.style.visibility).toBe('hidden');
    });

    it('从第 2 张开始（双击第 2 个标签）✓', () => {
        const viewer = openImageViewer([view('a.png'), view('b.png')], 1)!;
        expect(viewer.index).toBe(1);
        const picture = findAll(viewer.element, 'desk-pi-viewer-image')[0];
        expect(picture.src).toContain('b.png');
    });

    it('空列表 → 不打开 ✓', () => {
        expect(openImageViewer([], 0)).toBeNull();
        expect(openImageViewer([{ name: 'x', src: '' }], 0)).toBeNull();
    });

    it('同时只开一个（再开先把上一个关掉）✓', () => {
        const first = openImageViewer([view('a.png')], 0)!;
        const second = openImageViewer([view('b.png')], 0)!;
        const body = document.body as unknown as StubElement;
        expect(body.children.includes(first.element)).toBe(false);
        expect(body.children.includes(second.element)).toBe(true);
        second.close();
    });
});
