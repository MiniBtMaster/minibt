// 布局 = 工作区：**布局列表挂 `🎨 主题` 徽标** + 保存时「记住当前主题」勾选框
// （用户 2026-12-26：每个工作区（布局）记住自己的主题 ✓）
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { layoutThemeLabel, layoutTipRows } from '../src/desk/layout-dialogs';
import { layoutThemeTag } from '../src/desk/chart-page-shared';

const src = (rel: string): string =>
    readFileSync(resolve(process.cwd(), rel), 'utf8').replace(/\r\n/g, '\n');

describe('布局记住的主题 — 徽标 / 卡片', () => {
    it('layoutThemeLabel：预设 id → 中文名；没记主题 → 空串', () => {
        expect(layoutThemeLabel({ theme: 'light' })).toBe('浅色');
        expect(layoutThemeLabel({ theme: 'nord' })).toBe('Nord');
        expect(layoutThemeLabel({})).toBe('');
        expect(layoutThemeLabel(undefined)).toBe('');
    });

    it('layoutThemeTag：布局菜单里的小尾巴 `  🎨浅色`', () => {
        expect(layoutThemeTag({ theme: 'light' })).toBe('  🎨浅色');
        expect(layoutThemeTag({})).toBe('');
        expect(layoutThemeTag(null)).toBe('');
    });

    it('悬停卡片：第一段就是「主题」（带旋钮时不啰嗦默认值）', () => {
        const rows = layoutTipRows({
            key: 'k1', name: '日盘-浅色',
            theme: { theme: 'light', background: '', accent: '', contrast: 50 },
            cells: [{ symbol: 'SHFE.ag2612', indicators: [] }],
        } as never);
        expect(rows[0].title).toBe('主题');
        expect(rows[1].text).toBe('浅色');          // 对比度 50 = 默认，不显示 ✓
        expect(rows[2].title).toBe('#1 SHFE.ag2612');
    });

    it('悬停卡片：自定义底色 / 强调色 / 对比度 → 一起写出来', () => {
        const rows = layoutTipRows({
            key: 'k2', name: '夜盘-深色',
            theme: { theme: 'graphite', background: '#101418',
                     accent: '#2962FF', contrast: 62 },
            cells: [{ symbol: 'DCE.l2701', indicators: [] }],
        } as never);
        expect(rows[1].text)
            .toBe('石墨深色 · 底色 #101418 · 强调色 #2962FF · 对比度 62');
    });

    it('没记主题的布局 → 卡片里不出现「主题」段（老布局原样 ✓）', () => {
        const rows = layoutTipRows({
            key: 'k3', name: '老布局',
            cells: [{ symbol: 'SHFE.ag2612', indicators: [] }],
        } as never);
        expect(rows.some((row) => row.title === '主题')).toBe(false);
    });
});

describe('布局记住的主题 — 前端接线', () => {
    it('保存布局对话框：勾选框 + 勾选状态随 onSaveCallback 传出', () => {
        const text = src('src/desk/layout-dialogs.ts');
        expect(text).toContain("themeText.textContent = '记住当前主题'");
        expect(text).toContain('this.themeCheck.checked = readSaveThemePref()');
        expect(text).toContain('this.onSaveCallback?.(name, '
                              + '{ withTheme: this.themeCheck.checked })');
        // 勾选状态记在本机（下次开对话框沿用 ✓）
        expect(text).toContain("const SAVE_THEME_PREF_KEY = "
                              + "'minibt.desk.layout.saveTheme'");
        // 列表徽标
        expect(text).toContain('class="desk-lg-theme"');
        expect(text).toContain('.desk-lg-theme{display:inline-block');
    });

    it('两个页面：默认 withTheme=true，勾掉才 false', () => {
        for (const file of ['src/desk/chart-page.ts',
                            'src/desk/local-chart-page.ts']) {
            const text = src(file);
            expect(text).toContain('withTheme: opts?.withTheme !== false');
            expect(text).toContain('theme: String(this._themeName() || \'\')');
            expect(text).toContain('+ layoutThemeTag(row.theme)');
        }
    });

    it('DeskChartCommon 桶里有 layoutThemeTag（页面包 external 引用它 ✓）', () => {
        // 页面包的 `./chart-page-shared` 被 external 成全局 DeskChartCommon →
        // barrel 没补 → 运行时 `layoutThemeTag is not a function` ✗
        const barrel = src('src/desk/chart-common.ts');
        const block = barrel.slice(barrel.indexOf('} from \'./chart-page-shared\''));
        expect(barrel).toContain('layoutThemeTag');
        expect(block.length).toBeGreaterThan(0);
        // 必须在 `from './chart-page-shared'` 的那个 export 块里 ✓
        const start = barrel.lastIndexOf('export {', barrel.indexOf(
            "} from './chart-page-shared'"));
        expect(barrel.slice(start, barrel.indexOf(
            "} from './chart-page-shared'"))).toContain('layoutThemeTag');
    });
});
