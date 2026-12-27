import { beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { LogPage } from '../src/desk/log-page';

beforeEach(() => installDom());

describe('运行日志页 - 导出诊断包入口', () => {
    it('工具栏显示「导出诊断包」按钮并发送 diagnostics_export', () => {
        const sent: Array<[string, Record<string, unknown> | undefined]> = [];
        const page = new LogPage({
            theme: 'dark',
            items: [{ text: '测试日志', level: 'info', ts: '12:00:00' }],
            onCommand: (cmd, payload) => sent.push([cmd, payload]),
        });
        const buttons: any[] = [];
        const walk = (node: any) => {
            if (node?.tagName === 'button') buttons.push(node);
            for (const child of node?.children || []) walk(child);
        };
        walk(page.element);
        const button = buttons.find((item) => item.textContent === '导出诊断包');
        expect(button).toBeTruthy();
        expect(button.title).toContain('数据质量');
        button.click();
        expect(sent).toEqual([['diagnostics_export', {}]]);
    });
});
