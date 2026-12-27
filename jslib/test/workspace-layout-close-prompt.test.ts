/**
 * 「保存当前布局」后关页签不该再被提示「还没保存到工作区」（用户 2026-12-25）
 *
 * 工作区（退出时的页签快照）和**布局**（可随时重载的命名布局）是两回事：
 * 布局存好了 → 关这个页签不该再弹「还没保存到工作区，关闭后将被删除」✓
 * 若保存布局后又改过 → 仍提示「有未保存的修改…」✓
 */
import { beforeEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const APP = readFileSync('src/desk/app.ts', 'utf8').replace(/\r\n/g, '\n');

let DeskApp: any;

function makeApp(): any {
    installDom();
    const app: any = Object.create(DeskApp.prototype);
    app.tabs = new Map([['chart:LPP2701', { id: 'chart:LPP2701',
        kind: 'chart', label: 'LPP2701' }]]);
    app.pages = new Map([['chart:LPP2701', {
        workspaceSnapshot: () => ({ cells: ['DCE.pp2701'], cycle: 60,
            layout: { cols: 1, rows: 1 } }),
    }]]);
    app._workspaceReady = true;
    app._workspaceTabSigs = new Map();
    app._workspaceSavedTabs = [];
    app._workspaceSavedSig = '';
    app._workspaceRevision = 0;
    return app;
}

beforeEach(() => { installDom(); });

describe('保存布局后关页签不再提示「没保存到工作区」', () => {
    it('新开的页签：本来算「没保存到工作区」（会弹提示）✓', async () => {
        ({ DeskApp } = await import('../src/desk/app'));
        const app = makeApp();
        expect(app._tabWorkspaceDirty('chart:LPP2701')).toBe(true);
    });

    it('`_markTabLayoutSaved()` 之后 → 不再算 dirty（关它不弹提示）✓',
        async () => {
            ({ DeskApp } = await import('../src/desk/app'));
            const app = makeApp();
            app._markTabLayoutSaved('chart:LPP2701');
            expect(app._tabWorkspaceDirty('chart:LPP2701')).toBe(false);
        });

    it('保存布局后**又改动过** → 仍算 dirty（提示有未保存的修改）✓',
        async () => {
            ({ DeskApp } = await import('../src/desk/app'));
            const app = makeApp();
            app._markTabLayoutSaved('chart:LPP2701');
            // 之后加了指标 / 换了周期 → 快照变了
            app.pages.set('chart:LPP2701', {
                workspaceSnapshot: () => ({ cells: ['DCE.pp2701'], cycle: 300,
                    layout: { cols: 1, rows: 1 } }),
            });
            expect(app._tabWorkspaceDirty('chart:LPP2701')).toBe(true);
        });

    it('非图表页签 / 没快照的页签 → 标记是空操作 ✓', async () => {
        ({ DeskApp } = await import('../src/desk/app'));
        const app = makeApp();
        expect(() => app._markTabLayoutSaved('nope')).not.toThrow();
        app.tabs.set('pi:app', { id: 'pi:app', kind: 'pi', label: 'PI' });
        expect(() => app._markTabLayoutSaved('pi:app')).not.toThrow();
        expect(app._workspaceTabSigs.has('pi:app')).toBe(false);
    });

    it('源码：`layout_named`（保存 / 应用布局）→ 调 `_markTabLayoutSaved` ✓',
        () => {
            const start = APP.indexOf("case 'layout_named': {");
            expect(start).toBeGreaterThan(-1);
            const block = APP.slice(start, APP.indexOf("case 'layouts': {",
                start));
            expect(block).toContain('this._markTabLayoutSaved(targetId);');
        });

    it('源码：关页签的提示看的是 `_tabWorkspaceDirty`（工作区）✓', () => {
        expect(APP).toContain('this._tabWorkspaceDirty(id)');
        expect(APP).toContain('private _markTabLayoutSaved(id: string): void {');
        // 文案已说清「工作区 ≠ 布局」✓
        expect(APP).toContain('想保留可先右键「保存当前布局」');
    });
});
