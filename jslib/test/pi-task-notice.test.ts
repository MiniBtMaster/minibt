/**
 * PI 助手「任务完成」全局提醒（右上角卡片）✓
 *
 * 用户 2026-12-17 要求：在其它页面（看盘 / 改策略）里也要能看到 PI 对话已完成。
 * 这里测纯判定 `piTaskNotice()`：哪些事件要提醒、提醒什么文字 ✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { piTaskNotice } from '../src/desk/pi-notice';

const APP = readFileSync('src/desk/app.ts', 'utf8').replace(/\r\n/g, '\n');

const base = { type: 'pi_event', id: 'sess-1' };

describe('PI 任务完成提醒：判定与文案', () => {
    it('done → 「PI 助手 · 任务已完成」+ 会话 id ✓', () => {
        const notice = piTaskNotice({ ...base, event: 'done' });
        expect(notice).not.toBeNull();
        expect(notice!.title).toBe('PI 助手 · 任务已完成');
        expect(notice!.text).toBe('点这里查看结果');
        expect(notice!.sessionId).toBe('sess-1');
        expect(notice!.failed).toBe(false);
        expect(notice!.cancelled).toBe(false);
    });

    it('done + note → 副标题用 note ✓', () => {
        const notice = piTaskNotice({
            ...base, event: 'done', note: '（回答被 max_tokens 截断了）',
        });
        expect(notice!.text).toBe('（回答被 max_tokens 截断了）');
    });

    it('done + cancelled → 「已停止」✓', () => {
        const notice = piTaskNotice({
            ...base, event: 'done', cancelled: true, note: '已停止',
        });
        expect(notice!.title).toBe('PI 助手 · 已停止');
        expect(notice!.cancelled).toBe(true);
        expect(notice!.failed).toBe(false);
    });

    it('stopped → 也提醒（已停止）✓', () => {
        const notice = piTaskNotice({ ...base, event: 'stopped' });
        expect(notice!.title).toBe('PI 助手 · 已停止');
        expect(notice!.cancelled).toBe(true);
    });

    it('error → 提醒并标 failed（橙色边框）✓', () => {
        const notice = piTaskNotice({
            ...base, event: 'error', error: '还没配置模型',
        });
        expect(notice!.title).toBe('PI 助手 · 出错了');
        expect(notice!.text).toBe('还没配置模型');
        expect(notice!.failed).toBe(true);
    });

    it('过程事件（delta / thinking / tool / usage / start）不提醒 ✓', () => {
        for (const event of ['start', 'delta', 'thinking', 'tool',
            'tool_result', 'usage', 'assistant', 'queued', 'appended',
            'compressed', 'trimmed', 'context_warn', 'user', '']) {
            expect(piTaskNotice({ ...base, event })).toBeNull();
        }
    });

    it('非 pi_event（比如 ai_event / pi_sessions）不提醒 ✓', () => {
        expect(piTaskNotice({ type: 'ai_event', id: 'x', event: 'done' }))
            .toBeNull();
        expect(piTaskNotice({ type: 'pi_sessions', items: [] })).toBeNull();
        expect(piTaskNotice(null)).toBeNull();
        expect(piTaskNotice(undefined)).toBeNull();
    });
});


describe('程序内提醒：无论在哪个页面都提醒（用户 2026-12-26）', () => {
    it('★ 不再用「PI 在眼前」过滤（PI 页面 / 悬浮窗开着也弹）✓', () => {
        const at = APP.indexOf('private _notifyPiTask(');
        const block = APP.slice(at, at + 1400);
        expect(block).toContain('const notice = bundle.piTaskNotice(patch);');
        expect(block).not.toContain('if (this._piInFront()) return;');
        expect(APP).not.toContain('private _piInFront(');
    });

    it('程序外不变：窗口不在前台 → 交给后端桌面卡片 + 任务栏闪烁 ✓', () => {
        const at = APP.indexOf('private _notifyPiTask(');
        const block = APP.slice(at, at + 1400);
        expect(block).toContain('if (!this._windowInFront()) return;');
        expect(block).toContain('this.showPiNotice(notice);');
    });

    it('所有 pi_event 都走 `_notifyPiTask`（不是只在非 PI 页）✓', () => {
        const at = APP.indexOf("case 'pi_event':");
        const block = APP.slice(at, at + 900);
        expect(block).toContain(
            'this._notifyPiTask(patch as Record<string, unknown>);');
    });
});
