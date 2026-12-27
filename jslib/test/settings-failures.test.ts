/**
 * 第二十九期：恢复失败 UX 再打磨（复制错误 / 查看全部 / 导出 / 过滤排序）✓
 */
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { downloadText } from '../src/desk/download';
import { copyText } from '../src/desk/clipboard';

function read(path: string): string {
    return readFileSync(path, 'utf8');
}

describe('设置页「最近失败记录」增强', () => {
    it('行上有「查看全部」「导出失败记录」，并提供弹层与 JSON 导出', () => {
        const page = read('src/desk/settings-page.ts');
        expect(page).toContain("from './client-perf'");
        expect(page).toContain("from './download'");
        expect(page).toContain('clientFailures()');
        expect(page).toContain("settingsT('查看全部')");
        expect(page).toContain("settingsT('导出失败记录')");
        expect(page).toContain('_showFailureDetails(');
        expect(page).toContain('desk-client-failures-');
        expect(page).toContain("settingsT('客户端失败记录')");
        expect(page).toContain("settingsT('关闭弹窗')");
        const dict = read('src/desk/i18n/settings-dict.ts');
        expect(dict).toContain("'查看全部': 'View all'");
        expect(dict).toContain("'导出失败记录': 'Export failures'");
        expect(dict).toContain("'关闭弹窗': 'Close'");
        expect(dict).toContain("'客户端失败记录': 'Client failures'");
    });

    it('toast 追加「复制错误」按钮；app.ts 传入剪贴板实现', () => {
        const helper = read('src/desk/restore-failure.ts');
        expect(helper).toContain("label: '复制错误'");
        expect(helper).toContain('deps.copy');
        const app = read('src/desk/app.ts');
        expect(app).toContain("from './clipboard'");
        expect(app).toContain('copyText(text)');
        expect(app).toContain("appT('已复制错误信息')");
        const d = read('src/desk/i18n/app-dict.ts');
        expect(d).toContain("'已复制错误信息': 'Error copied'");
    });

    it('downloadText / copyText 在无浏览器环境下安全返回（不抛）', () => {
        expect(() => downloadText('x.json', '{}')).not.toThrow();
        expect(typeof downloadText('x.json', '{}')).toBe('boolean');
        expect(() => copyText('错误文本')).not.toThrow();
        expect(typeof copyText('错误文本')).toBe('boolean');
        expect(copyText('')).toBe(false);
    });
});
