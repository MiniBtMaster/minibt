import { beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { ChartRightRail } from '../src/desk/chart-side-rail';

beforeEach(() => installDom());

describe('右侧「行情源状态」面板', () => {
    it('打开面板触发刷新，展示每个源状态 / 错误 / 重试倒计时', () => {
        let refreshed = 0;
        const rail = new ChartRightRail({
            onSourcesRefresh: () => { refreshed += 1; },
            onSourceReconnect: () => undefined,
        });
        rail.setPanel('sources');
        expect(refreshed).toBeGreaterThan(0);
        rail.setSources([
            { kind: 'futures', label: '期货（天勤）', state: 'recovering',
              reason: '网络抖动', retry_at: Date.now() / 1000 + 8,
              attempt: 1 },
            { kind: 'stocks', label: '股票（FutuOpenD）', state: 'failed',
              reason: 'OpenD 已关闭', available: false },
            { kind: 'crypto', label: '加密行情', state: 'live',
              available: true },
        ]);
        const body = (rail as any).panelBody;
        const text = String(body.textContent || '');
        expect(text).toContain('期货（天勤）');
        expect(text).toContain('recovering');
        expect(text).toContain('网络抖动');
        expect(text).toContain('后重试');
        expect(text).toContain('股票（FutuOpenD）');
        expect(text).toContain('OpenD 已关闭');
        expect(text).toContain('加密行情');
    });

    it('点击非 live 源「重连」调用 onSourceReconnect(kind)', () => {
        const reconnected: string[] = [];
        const rail = new ChartRightRail({
            onSourceReconnect: (kind: string) => reconnected.push(kind),
        });
        rail.setPanel('sources');
        rail.setSources([
            { kind: 'futures', label: '期货（天勤）', state: 'failed',
              reason: '断线' },
            { kind: 'crypto', label: '加密行情', state: 'live' },
        ]);
        const body = (rail as any).panelBody;
        const buttons: any[] = [];
        const walk = (node: any) => {
            if (node?.tagName === 'button' && node.textContent === '重连') {
                buttons.push(node);
            }
            for (const child of node?.children || []) walk(child);
        };
        walk(body);
        expect(buttons).toHaveLength(1);
        buttons[0].click();
        expect(reconnected).toEqual(['futures']);
        // 面板底部：全部重连 / 重置退避
        const allButtons: any[] = [];
        const findButtons = (node: any) => {
            if (node?.tagName === 'button') allButtons.push(node);
            for (const child of node?.children || []) findButtons(child);
        };
        findButtons(body);
        allButtons.find((b) => b.textContent === '全部重连')!.click();
        allButtons.find((b) => b.textContent === '重置退避')!.click();
        expect(reconnected).toEqual(['futures', 'all', 'reset']);
        (rail as any).destroy?.();
    });

    it('展开最近错误历史 + 暂停/开启自动重试开关 + live 显示已恢复', () => {
        const reconnected: string[] = [];
        const toggled: boolean[] = [];
        const rail = new ChartRightRail({
            onSourceReconnect: (kind: string) => reconnected.push(kind),
            onSourceAutoRetryToggle: (paused: boolean) => toggled.push(paused),
        });
        rail.setPanel('sources');
        rail.setSources([
            { kind: 'futures', label: '期货（天勤）', state: 'live',
              last_error: '上次断线', recovered_at: Date.now() / 1000,
              history: [
                  { at: Date.now() / 1000 - 60, state: 'failed',
                    reason: '第一次断线' },
                  { at: Date.now() / 1000 - 30, state: 'live',
                    reason: '已恢复' },
              ] },
            { kind: 'stocks', label: '股票（FutuOpenD）', state: 'failed',
              reason: 'OpenD 已关闭', retry_at: Date.now() / 1000 + 20 },
        ], true);
        const body = (rail as any).panelBody;
        expect(String(body.textContent)).toContain('已恢复 · 上次：上次断线');
        expect(String(body.textContent)).toContain('自动重试已暂停');
        expect(String(body.textContent)).toMatch(/原定 \d{2}:\d{2}:\d{2}/);
        // 点历史展开 → 显示最近错误条目
        const histBtn = body.querySelector('.desk-side-source-history-btn');
        expect(histBtn).toBeTruthy();
        histBtn!.click();
        expect(String(body.textContent)).toContain('[failed] 第一次断线');
        // 点开关 → 回调 false（当前暂停中 → 开启自动重试）
        const buttons: any[] = [];
        const walk = (node: any) => {
            if (node?.tagName === 'button') buttons.push(node);
            for (const child of node?.children || []) walk(child);
        };
        walk(body);
        const pause = buttons.find((b) => b.textContent === '全部恢复');
        expect(pause).toBeTruthy();
        pause!.click();
        expect(toggled).toEqual([false]);
        (rail as any).destroy?.();
    });

    it('5 个登录接口未登录时「重连」打开登录框；live 仍显示「刷新」', () => {
        const opened: string[] = [];
        const reconnected: string[] = [];
        const rail = new ChartRightRail({
            onOpenLogin: (kind: string) => opened.push(kind),
            onSourceReconnect: (kind: string) => reconnected.push(kind),
            onSourcesRefresh: () => undefined,
        });
        rail.setPanel('sources');
        rail.setSources([
            { kind: 'futures', label: '期货（天勤）', state: 'unavailable',
              login_entry: true, reason: '未登录 / 未连接' },
            { kind: 'crypto', label: '加密行情', state: 'live',
              login_entry: true },
            { kind: 'global', label: '全球（Yahoo · 延迟）', state: 'failed',
              reason: '网络错误' },
        ]);
        const body = (rail as any).panelBody;
        const buttons: any[] = [];
        const walk = (node: any) => {
            if (node?.tagName === 'button') buttons.push(node);
            for (const child of node?.children || []) walk(child);
        };
        walk(body);
        const reconnect = buttons.filter((b) => b.textContent === '重连');
        expect(reconnect).toHaveLength(2);
        reconnect[0].click();
        expect(opened).toEqual(['futures']);
        // 非登录接口仍走原来的自动重连 ✓
        reconnect[1].click();
        expect(reconnected).toEqual(['global']);
        // live 行显示「刷新」 ✓
        expect(buttons.some((b) => b.textContent === '刷新')).toBe(true);
        (rail as any).destroy?.();
    });
});
