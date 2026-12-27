/**
 * PI **默认会话**（用户 2026-12-24）
 *
 * * 资源管理器（PI 会话列表）右键 → 「设置为默认会话 / 取消默认会话」；
 * * AI 悬浮窗**打开时**用这个默认会话（其它功能不动）；没有就退回第一个会话；
 * * 唯一：设了新的，旧的自动变回「设置为默认会话」✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const PANEL = readFileSync('src/desk/pi-panel.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const FLOAT = readFileSync('src/desk/pi-float.ts', 'utf8')
    .replace(/\r\n/g, '\n');

describe('PI 默认会话', () => {
    it('会话列表右键菜单有「设置为默认会话 / 取消默认会话」✓', () => {
        expect(PANEL).toContain("label: isDefault ? '取消默认会话' : '设置为默认会话'");
        expect(PANEL).toContain("onCommand('pi_default_session'");
        expect(PANEL).toContain('on: !isDefault');
    });

    it('行上能看出哪个是默认会话（◎ 前缀 + 「默认」字样）✓', () => {
        expect(PANEL).toContain("const isDefault = row.default === true;");
        expect(PANEL).toContain("(isDefault ? '◎ ' : '')");
        expect(PANEL).toContain("isDefault ? ' · 默认（悬浮窗用）' : ''");
        expect(PANEL).toContain('default?: boolean;');
    });

    it('悬浮窗打开时用 `defaultSession`（找不到才退回第一个）✓', () => {
        expect(FLOAT).toContain("const wanted = String(patch.defaultSession || '');");
        expect(FLOAT).toContain('items.find((row) => String(row.id || \'\') === wanted)');
        expect(FLOAT).toContain('this.sessionId = String((hit || items[0]).id');
    });

    it('悬浮窗：`defaultSession` 指到谁就打开谁 ✓', async () => {
        installDom();
        const { PiFloat } = await import('../src/desk/pi-float');
        const calls: Array<[string, unknown]> = [];
        const float: any = new PiFloat({
            theme: 'dark',
            onCommand: (cmd: string, payload?: unknown) => {
                calls.push([cmd, payload]);
            },
        });
        float.piOnPatch({
            type: 'pi_sessions',
            items: [
                { id: 's3', title: '第三个', pinned: true },
                { id: 's2', title: '第二个' },
                { id: 's1', title: '第一个' },
            ],
            defaultSession: 's2',
        });
        expect(float.sessionId).toBe('s2');
        expect(calls).toContainEqual(['pi_history', { id: 's2' }]);
    });

    it('悬浮窗：没有 defaultSession → 还是第一个会话（老行为）✓', async () => {
        installDom();
        const { PiFloat } = await import('../src/desk/pi-float');
        const float: any = new PiFloat({
            theme: 'dark', onCommand: () => undefined,
        });
        float.piOnPatch({
            type: 'pi_sessions',
            items: [{ id: 's3' }, { id: 's2' }],
        });
        expect(float.sessionId).toBe('s3');
    });

    it('默认会话被删（defaultSession 不在列表里）→ 退回第一个 ✓', async () => {
        installDom();
        const { PiFloat } = await import('../src/desk/pi-float');
        const float: any = new PiFloat({
            theme: 'dark', onCommand: () => undefined,
        });
        float.piOnPatch({
            type: 'pi_sessions',
            items: [{ id: 's3' }, { id: 's2' }],
            defaultSession: 'gone',
        });
        expect(float.sessionId).toBe('s3');
    });
});
