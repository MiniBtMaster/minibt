/**
 * 顶栏图标按钮：图标要在方框里**居中** ✓
 *
 * 用户 2026-12-18：全局搜索 / 全局命令面板 / 运行日志 / 官网 这四个按钮的图标
 * 在方框里偏右，没有居中。
 *
 * 根因（QtWebEngine 实测）：`.desk-tab-add` 只设了 width:26px / height:24px，
 * **没设 padding** → 走浏览器默认 `padding: 6px` → 内容区只剩 12px，而 emoji
 * 字形 ~15px → 溢出到右边 ✗。
 *
 * 修法：padding:0 + inline-flex 居中 + 图标改用 SVG（跟微信 / 下载一致）✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';

// ⚠ 源码是 CRLF → 先归一成 LF，不然多行 selector 匹配不到 ✓
const CSS = (readFileSync('src/desk/desk.css', 'utf8')
    + readFileSync('src/desk/desk-pages.css', 'utf8')).replace(/\r\n/g, '\n');
const APP = readFileSync('src/desk/app.ts', 'utf8').replace(/\r\n/g, '\n');
const ICONS = readFileSync('src/desk/icons.ts', 'utf8').replace(/\r\n/g, '\n');

/** 取某条 CSS 规则的内容（`selector {` … `}`）✓ */
function block(text: string, selector: string): string {
    const head = `${selector} {`;
    const start = text.indexOf(head);
    expect(start, `缺 CSS 规则：${selector}`).toBeGreaterThanOrEqual(0);
    return text.slice(start + head.length, text.indexOf('}', start));
}

describe('顶栏图标按钮居中', () => {
    it('.desk-tab-add：padding 归零 + flex 居中 + border-box ✓', () => {
        const rule = block(CSS, '.desk-tab-add');
        expect(rule).toContain('padding: 0;');
        expect(rule).toContain('display: inline-flex;');
        expect(rule).toContain('align-items: center;');
        expect(rule).toContain('justify-content: center;');
        expect(rule).toContain('box-sizing: border-box;');
        expect(rule).toContain('line-height: 1;');
        // 尺寸仍是 26×24（不改外观 ✓）
        expect(rule).toContain('width: 26px;');
        expect(rule).toContain('height: 24px;');
    });

    it('按钮里的 SVG 是块级（不留基线空隙，否则会往下偏）✓', () => {
        expect(CSS).toContain('.desk-tab-add > svg { display: block; }');
    });

    it('四个按钮 + 设置 + 主题都用 SVG，不再是 emoji 文本 ✓', () => {
        // `textContent = '<emoji>'` 这种写法必须已经没有了
        //（⌘ 只留在 `title` / 注释里：`Ctrl/⌘ + P` ✓）
        for (const pair of [
            ['search.textContent', '🔍'], ['logButton.textContent', '🗒'],
            ['paletteButton.textContent', '⌘'], ['site.textContent', '🌐'],
            ['gear.textContent', '⚙'], ['themeButton.textContent', '◐'],
        ]) {
            expect(APP.includes(`${pair[0]} = '${pair[1]}'`),
                `还剩 emoji 文本：${pair[0]}`).toBe(false);
        }
        expect(APP).toContain('search.innerHTML = ICON_SEARCH;');
        expect(APP).toContain('logButton.innerHTML = ICON_LOG;');
        expect(APP).toContain('paletteButton.innerHTML = ICON_COMMAND;');
        expect(APP).toContain('site.innerHTML = ICON_GLOBE;');
        expect(APP).toContain('gear.innerHTML = ICON_GEAR;');
        expect(APP).toContain('themeButton.innerHTML = ICON_THEME;');
    });

    it('icons.ts 里这 6 个图标都在，且是 currentColor 的 14px SVG ✓', () => {
        for (const name of ['ICON_SEARCH', 'ICON_COMMAND', 'ICON_LOG',
            'ICON_GLOBE', 'ICON_GEAR', 'ICON_THEME']) {
            expect(ICONS).toContain(`export const ${name} =`);
        }
        // wrap() 出来的图标：14x14 + stroke=currentColor（跟主题色 ✓）
        // ⚠ JS 的 `split(sep, n)` 第二参是**数组长度上限** → 不能当 Python 的
        //   maxsplit 用，这里用 indexOf 切 ✓
        const at = ICONS.indexOf('export const ICON_SEARCH = wrap(');
        const search = ICONS.slice(at, ICONS.indexOf(');', at));
        expect(search).toContain('circle');
        expect(ICONS).toContain('stroke="currentColor"');
        expect(ICONS).toContain("const wrap = (body: string, size = 14)");
    });

    it('微信 / 下载按钮本来就是 padding:0 + flex（保持一致 ✓）', () => {
        const rule = block(CSS, '.desk-wechat-btn,\n.desk-download-btn');
        expect(rule).toContain('padding: 0;');
        expect(rule).toContain('align-items: center;');
        expect(rule).toContain('justify-content: center;');
    });
});
