/**
 * 右下角「指标计算」条：短任务**不再闪现**（用户 2026-12-23）
 *
 * 现象：实时图表里加指标时，右下角一直闪
 * `指标计算（1）/ 完整指标库 · 0/1 · 开始计算  [取消]`
 * —— 那点计算几百毫秒就完，弹出来又立刻消失 = 一直闪现，影响看盘 ✗
 *
 * 现在：
 * 1. 等 `INDICATOR_JOB_SHOW_DELAY`（1.2s）才画 → 算得快就**一次都不出现** ✓
 * 2. 实时图表的「完整指标库」(`kind: 'catalog'` + `owner: 'chart:…'`)
 *    **默认完全不显示**，卡住超过 `INDICATOR_JOB_QUIET_LONG`（4s）才弹 ✓
 * 3. 已经显示时来新补丁 → 就地更新（不重建 DOM）✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';

const APP = readFileSync('src/desk/app.ts', 'utf8').replace(/\r\n/g, '\n');
const CSS = readFileSync('src/desk/desk.css', 'utf8').replace(/\r\n/g, '\n');

function bodyOf(name: string): string {
    const start = APP.indexOf(`private ${name}(`);
    expect(start, `没找到 ${name}`).toBeGreaterThan(-1);
    const rest = APP.slice(start);
    const end = rest.indexOf('\n    private ', 1);
    return rest.slice(0, end > 0 ? end : rest.length);
}

function numberConst(name: string): number {
    const match = new RegExp(`export const ${name} = (\\d+);`).exec(APP);
    expect(match, `没找到常量 ${name}`).toBeTruthy();
    return Number((match as RegExpExecArray)[1]);
}

describe('「指标计算」条不再右下角闪现', () => {
    it('延迟显示常量存在且 ≥ 0.8 秒 ✓', () => {
        expect(numberConst('INDICATOR_JOB_SHOW_DELAY'))
            .toBeGreaterThanOrEqual(800);
        expect(numberConst('INDICATOR_JOB_QUIET_LONG'))
            .toBeGreaterThanOrEqual(2000);
    });

    it('`_applyIndicatorJobs` 不再立刻建条（改为计时器延迟）✓', () => {
        const body = bodyOf('_applyIndicatorJobs');
        expect(body).not.toContain('document.body.appendChild');
        expect(body).toContain('INDICATOR_JOB_SHOW_DELAY');
        expect(body).toContain('_renderIndicatorJobs');
        expect(body).toContain('_hideIndicatorJobs');
    });

    it('实时图表的「完整指标库」任务默认不显示（只有卡住才弹）✓', () => {
        const body = bodyOf('_applyIndicatorJobs');
        expect(body).toContain("kind === 'catalog'");
        expect(body).toContain("owner.startsWith('chart:')");
        expect(body).toContain('INDICATOR_JOB_QUIET_LONG');
    });

    it('任务没了 → 立刻收起并取消计时器 ✓', () => {
        const body = bodyOf('_hideIndicatorJobs');
        expect(body).toContain('window.clearTimeout');
        expect(body).toContain('indicatorJobsBar?.remove()');
        expect(body).toContain('this.indicatorJobsBar = null');
    });

    it('已经在显示 → 就地更新（不重建 DOM，避免闪）✓', () => {
        const body = bodyOf('_applyIndicatorJobs');
        expect(body).toContain('isConnected');
        const render = bodyOf('_renderIndicatorJobs');
        expect(render).toContain('let bar = this.indicatorJobsBar;');
        expect(render).toContain('if (!bar || !bar.isConnected)');
    });

    it('慢任务仍然有「取消 / 全部取消」✓', () => {
        const render = bodyOf('_renderIndicatorJobs');
        expect(render).toContain('desk-indicator-job-cancel');
        expect(render).toContain('cancel_all');
    });

    it('补丁分发还在（没把整条功能删掉）✓', () => {
        expect(APP).toContain("case 'indicator_jobs':");
        expect(APP).toContain('_applyIndicatorJobs(patch');
    });

    it('样式仍是右下角那条（只改显示时机）✓', () => {
        expect(CSS).toContain('.desk-indicator-jobs {');
        expect(CSS).toContain('right: 16px;');
    });
});
