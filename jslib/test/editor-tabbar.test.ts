/**
 * 工具栏只放按钮、文件 / 会话标签单独一行 ✓
 *
 * 用户 2026-12-18：PI 助手 / 图表编辑器打开了很多文件或会话后，标签挤在工具栏里
 * 根本放不下 → 标签挪到工具栏**下面**单独一行（`desk-editor-tabbar`）。
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';

/** vitest 的 cwd 是 jslib/（其它用例也这么读 ✓） */
const SOURCE = readFileSync('src/desk/editor-panel.ts', 'utf8');

/** 从 `anchor` 开始、到第一个 `stop` 之间的源码（⚠ JS 的 split 第二参是数组
 *  长度上限，不是 Python 的 maxsplit → 这里用 indexOf 切 ✓） */
function sliceBetween(text: string, anchor: string, stop: string): string {
    const start = text.indexOf(anchor);
    if (start < 0) return '';
    const end = text.indexOf(stop, start);
    return text.slice(start, end < 0 ? start + anchor.length : end);
}

describe('编辑器：工具栏 / 标签栏分开', () => {
    it('工具栏 append 里**没有** tabs（只有按钮）✓', () => {
        const block = sliceBetween(SOURCE, 'toolbar.append(folderButton', ');');
        expect(block).toContain('shotButton');
        expect(block).toContain('helpButton');
        expect(block).not.toContain('this.tabs');
    });

    it('tabBar 建好并把 this.tabs 装进去 ✓', () => {
        expect(SOURCE).toContain("this.tabBar = document.createElement('div');");
        expect(SOURCE).toContain("this.tabBar.className = 'desk-editor-tabbar';");
        expect(SOURCE).toContain('this.tabBar.append(this.tabs);');
    });

    it('组装顺序：toolbar → body；标签栏在 pane 里 ✓', () => {
        const block = sliceBetween(SOURCE, 'main.append(', ');');
        expect(block).toContain('toolbar');
        expect(block).toContain('body');
        expect(block.indexOf('toolbar')).toBeLessThan(
            block.indexOf('body'));
        // ★ 真分屏（用户 2026-12-18）：标签条挂在各自 pane 里 ✓
        expect(SOURCE).toContain(
            'this.paneBoxA.append(this.tabBar, this.host);');
        expect(SOURCE).toContain('this.paneBoxB.append(this.tabBarB, this.paneB);');
    });

    it('一个标签都没有 → 标签栏 hidden（不留空行）✓', () => {
        expect(SOURCE).toContain('private _syncTabBar(): void {');
        expect(SOURCE).toContain('bar.hidden = count === 0;');
    });

    it('标签栏也能用滚轮横向翻页 ✓', () => {
        expect(SOURCE).toContain('this.tabBar.addEventListener(\'wheel\', onTabWheel');
        expect(SOURCE).toContain('this.tabs.addEventListener(\'wheel\', onTabWheel');
    });

    it('当前标签滚进可视区（标签很多时）✓', () => {
        expect(SOURCE).toContain('private _revealTab(');
        expect(SOURCE).toContain('this._revealTab(active as HTMLElement');
    });

    it('CSS：标签栏有单独样式 + 标签限宽 220px ✓', () => {
        expect(SOURCE).toContain('.desk-editor-tabbar { flex: 0 0 auto;');
        expect(SOURCE).toContain('.desk-editor-tab { max-width: 220px; }');
        expect(SOURCE).toContain('.desk-editor-tabs { display: flex;');
    });
});
