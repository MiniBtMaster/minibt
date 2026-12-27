/**
 * 第二十八期：工作区恢复失败兜底（`restore-failure.ts` / `toast-action.ts`）✓
 */
import { afterEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import {
    formatRestoreFailure, notifyRestoreFailure, resetRestoreFailureDedupe,
    restoreFailureLabel, type RestoreToastAction,
} from '../src/desk/restore-failure';
import { runToastAction } from '../src/desk/toast-action';

function makeDeps() {
    const toasts: Array<{
        level: string; text: string; actions: RestoreToastAction[];
        detail?: string;
    }> = [];
    const logs: string[] = [];
    const records: Array<{ kind: string; name: string; error: unknown }> = [];
    const warns: string[] = [];
    const copies: string[] = [];
    return {
        toasts, logs, records, warns, copies,
        deps: {
            toast: (level: string, text: string,
                    actions?: RestoreToastAction[], detail?: string) => {
                toasts.push({ level, text, actions: actions || [], detail });
            },
            sendLog: (text: string) => logs.push(text),
            record: (kind: string, name: string, error: unknown) =>
                records.push({ kind, name, error }),
            warn: (message: string) => warns.push(message),
            copy: (text: string) => copies.push(text),
        },
    };
}

afterEach(() => {
    resetRestoreFailureDedupe();
});

describe('恢复失败兜底（restore-failure）', () => {
    it('四个按钮：重试恢复 / 以空白页打开 / 复制错误 / 导出诊断包，点击执行对应动作', () => {
        const { deps, toasts, logs, records, warns, copies } = makeDeps();
        let retries = 0;
        let falls = 0;
        notifyRestoreFailure('chart', new Error('boom'), deps, {
            retry: () => { retries += 1; },
            fallback: () => { falls += 1; },
        });
        expect(toasts.length).toBe(1);
        const toast = toasts[0];
        expect(toast.level).toBe('warning');
        expect(toast.text).toContain('实时图表恢复失败');
        expect(toast.actions.map((a) => a.label))
            .toEqual(['重试恢复', '以空白页打开', '复制错误', '导出诊断包']);
        // 记录 + client_log + console.warn
        expect(records[0].kind).toBe('restore:chart');
        expect(records[0].name).toBe('实时图表');
        expect(String(records[0].error)).toContain('Error: boom');
        expect(logs[0]).toContain('[恢复] 实时图表失败');
        expect(warns[0]).toContain('实时图表懒加载后执行失败');
        // 点击动作
        const sent: Array<[string, Record<string, unknown>]> = [];
        for (const action of toast.actions) {
            runToastAction(action, (cmd, payload) => sent.push([cmd, payload]));
        }
        expect(retries).toBe(1);
        expect(falls).toBe(1);
        expect(copies.length).toBe(1);
        expect(copies[0]).toContain('Error: boom');
        expect(sent).toEqual([['diagnostics_export', {}]]);
    });

    it('4s 内同类失败不重复弹 toast（chart 与 chart-load 共用窗口）', () => {
        const { deps, toasts } = makeDeps();
        let now = 1000;
        const clock = { ...deps, now: () => now };
        notifyRestoreFailure('chart', new Error('a'), clock);
        notifyRestoreFailure('chart', new Error('b'), clock);
        notifyRestoreFailure('chart-load', new Error('c'), clock);
        expect(toasts.length).toBe(1);
        now += 3999;
        notifyRestoreFailure('chart', new Error('d'), clock);
        expect(toasts.length).toBe(1);
        now += 1;
        notifyRestoreFailure('chart', new Error('e'), clock);
        expect(toasts.length).toBe(2);
        // 不同类别互不影响
        notifyRestoreFailure('local', new Error('f'), clock);
        expect(toasts.length).toBe(3);
    });

    it('quietToast：只记录不弹 toast；没有 retry/fallback 时只保留诊断包按钮', () => {
        const { deps, toasts, records, logs } = makeDeps();
        notifyRestoreFailure('local-load', new Error('x'), deps, {
            retry: () => { /* noop */ },
            quietToast: true,
        });
        expect(toasts.length).toBe(0);
        expect(records.length).toBe(1);
        expect(logs.length).toBe(1);
        resetRestoreFailureDedupe();
        notifyRestoreFailure('local', new Error('y'), deps);
        expect(toasts.length).toBe(1);
        expect(toasts[0].actions.map((a) => a.label))
            .toEqual(['复制错误', '导出诊断包']);
    });

    it('重试动作本身抛错 → 递归兜底记录（去重窗口内不重复弹）', () => {
        const { deps, toasts, records } = makeDeps();
        let calls = 0;
        notifyRestoreFailure('chart', new Error('first'), deps, {
            retry: () => {
                calls += 1;
                throw new Error('retry-boom');
            },
        });
        const retry = toasts[0].actions.find((a) => a.label === '重试恢复');
        expect(retry).toBeTruthy();
        runToastAction(retry!, () => { /* noop */ });
        expect(calls).toBe(1);
        expect(records.length).toBe(2);
        expect(String(records[1].error)).toContain('retry-boom');
        expect(toasts.length).toBe(1);
    });

    it('formatRestoreFailure / restoreFailureLabel 各分支', () => {
        const err = new Error('line1\nline2');
        expect(formatRestoreFailure(err)).toContain('|');
        expect(formatRestoreFailure('plain text')).toBe('plain text');
        expect(restoreFailureLabel('local')).toBe('本地图表');
        expect(restoreFailureLabel('local-load')).toBe('本地图表组件');
        expect(restoreFailureLabel('chart-load')).toBe('实时图表组件');
        expect(restoreFailureLabel('chart')).toBe('实时图表');
        expect(restoreFailureLabel('workspace')).toBe('工作区');
    });
});

describe('Toast 动作与源码接线', () => {
    it('runToastAction：onClick 本地执行不发后端；否则按协议 send', () => {
        const sent: Array<[string, Record<string, unknown>]> = [];
        const send = (cmd: string, payload: Record<string, unknown>) =>
            sent.push([cmd, payload]);
        runToastAction({ label: 'x', cmd: 'noop', onClick: () => { /* n */ } }, send);
        expect(sent).toEqual([]);
        runToastAction({ label: 'y', cmd: 'diagnostics_export', payload: { a: 1 } }, send);
        expect(sent).toEqual([['diagnostics_export', { a: 1 }]]);
        runToastAction({ label: 'z', cmd: 'ready' }, send);
        expect(sent[1]).toEqual(['ready', {}]);
    });

    it('app.ts 委托 restore-failure / toast-action，源码无重复实现', () => {
        const app = readFileSync('src/desk/app.ts', 'utf8');
        expect(app).toContain("from './restore-failure'");
        expect(app).toContain("from './toast-action'");
        expect(app).toContain('notifyRestoreFailure(kind, error, {');
        expect(app).toContain('runToastAction(action,');
        expect(app).toContain('onClick?: () => void');
    });
});
