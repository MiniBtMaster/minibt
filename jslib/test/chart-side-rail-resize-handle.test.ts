/**
 * 右侧栏「拖动调整右侧面板宽度」的拖动条位置（用户 2026-12-26）
 *
 * 以前 DOM 顺序是 `[自选面板][拖动条][右侧栏图标]` → 拖动条夹在面板和图标之间 ✗
 * 现在 `[拖动条][自选面板][右侧栏图标]` → 就是**图表 ↔ 面板**之间那条边 ✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const SOURCE = readFileSync('src/desk/chart-side-rail.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const CSS = readFileSync('src/desk/desk.css', 'utf8')
    .replace(/\r\n/g, '\n');

describe('右侧栏宽度拖动条：在面板左边', () => {
    it('★ DOM 顺序 = 拖动条 → 面板 → 图标栏 ✓', async () => {
        installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail: any = new ChartRightRail({});
        const kids = (rail.element.children || []).map(
            (child: any) => String(child.className || ''));
        expect(kids.length).toBe(3);
        expect(kids[0]).toContain('desk-side-resize');   // 图表 ↔ 面板之间 ✓
        expect(kids[1]).toContain('desk-side-panel');
        expect(kids[2]).toContain('desk-side-rail');
    });

    it('拖动条视觉宽度为 0，但保留 8px 透明命中区与 col-resize 光标 ✓', () => {
        const at = SOURCE.indexOf('private _bindResize(): void {');
        const block = SOURCE.slice(at, at + 3000);
        expect(block).toContain("if (event.button !== 0) return;");
        // 往左拖 = 变宽（面板贴右边，左边缘就是它的宽度）✓
        expect(block).toContain(
            'Math.round(startWidth - (ev.clientX - startX))');
        const sideRule = CSS.slice(CSS.indexOf('.desk-side-resize {'),
            CSS.indexOf('.desk-side-rail {'));
        expect(sideRule).toContain('flex: 0 0 0;');
        expect(sideRule).toContain('width: 0;');
        expect(sideRule).toContain('cursor: col-resize;');
        expect(sideRule).toContain('.desk-side-resize::after');
        expect(sideRule).toContain('left: -4px;');
        expect(sideRule).toContain('width: 8px;');
    });

    it('面板收起时拖动条一起隐藏（不留空隙）✓', () => {
        const at = SOURCE.indexOf('private _applyPanelState(): void {');
        const block = SOURCE.slice(at, at + 400);
        expect(block).toContain("this.panel.style.display = open ? '' : 'none';");
        expect(block).toContain(
            "this.resizeHandle.style.display = open ? '' : 'none';");
    });

    it('★ PI 会话页打开时拖动条仍可拖动改宽度（window pointermove）✓', async () => {
        installDom();
        const win: any = (globalThis as any).window;
        win.requestAnimationFrame = (fn: any) => { fn(); return 1; };
        win.cancelAnimationFrame = () => undefined;
        const listeners: Record<string, Array<(ev: any) => void>> = {};
        win.addEventListener = (name: string, fn: (ev: any) => void) => {
            (listeners[name] ||= []).push(fn);
        };
        win.removeEventListener = (name: string, fn: (ev: any) => void) => {
            const rows = listeners[name] || [];
            const at = rows.indexOf(fn);
            if (at >= 0) rows.splice(at, 1);
        };
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail: any = new ChartRightRail({ onCommand: () => undefined });
        rail.setPanel('pi');
        expect(rail.panelName).toBe('pi');
        const handle = rail.element.querySelector('.desk-side-resize')!;
        expect(handle).toBeTruthy();
        handle.dispatch('pointerdown', {
            button: 0, clientX: 400, pointerId: 1,
        });
        expect(rail.panel.style.width).toBe('320px');
        expect((globalThis as any).document.body.classList
            .contains('desk-resizing-side')).toBe(true);
        for (const fn of listeners.pointermove || []) fn({ clientX: 350 });
        expect(rail.panel.style.width).toBe('370px');
        for (const fn of listeners.pointerup || []) fn({});
        expect((globalThis as any).document.body.classList
            .contains('desk-resizing-side')).toBe(false);
        expect((listeners.pointermove || []).length).toBe(0);
        rail.destroy();
    });

    it('★ PI 会话页最大宽度至少窗口一半（60%）；可向左拖宽 ✓', async () => {
        installDom();
        const win: any = (globalThis as any).window;
        win.innerWidth = 1600;
        win.requestAnimationFrame = (fn: any) => { fn(); return 1; };
        win.cancelAnimationFrame = () => undefined;
        const listeners: Record<string, Array<(ev: any) => void>> = {};
        win.addEventListener = (name: string, fn: (ev: any) => void) => {
            (listeners[name] ||= []).push(fn);
        };
        win.removeEventListener = (name: string, fn: (ev: any) => void) => {
            const rows = listeners[name] || [];
            const at = rows.indexOf(fn);
            if (at >= 0) rows.splice(at, 1);
        };
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail: any = new ChartRightRail({ onCommand: () => undefined });
        rail.setPanel('pi');
        const handle = rail.element.querySelector('.desk-side-resize')!;
        handle.dispatch('pointerdown', {
            button: 0, clientX: 400, pointerId: 1,
        });
        // 往左拖到 -600：预期 320 - (-1000) = 1320 → 被 60% (960) 限制
        for (const fn of listeners.pointermove || []) fn({ clientX: -600 });
        expect(rail.panel.style.width).toBe('960px');
        expect(parseInt(rail.panel.style.width, 10)).toBeGreaterThanOrEqual(800);
        for (const fn of listeners.pointerup || []) fn({});
        // 切回自选面板：仍按原 480 上限显示 / 拖动 ✓
        rail.setPanel('watchlist');
        expect(rail.panel.style.width).toBe('480px');
        rail.destroy();
    });

    it('拖动宽度一帧只写一次（rAF 合帧，避免长对话 DOM 拖到闪退）✓', async () => {
        installDom();
        const win: any = (globalThis as any).window;
        const queued: Array<() => void> = [];
        win.requestAnimationFrame = (fn: any) => {
            queued.push(fn);
            return queued.length;
        };
        win.cancelAnimationFrame = () => undefined;
        const listeners: Record<string, Array<(ev: any) => void>> = {};
        win.addEventListener = (name: string, fn: (ev: any) => void) => {
            (listeners[name] ||= []).push(fn);
        };
        win.removeEventListener = (name: string, fn: (ev: any) => void) => {
            const rows = listeners[name] || [];
            const at = rows.indexOf(fn);
            if (at >= 0) rows.splice(at, 1);
        };
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail: any = new ChartRightRail({ onCommand: () => undefined });
        rail.setPanel('watchlist');
        const handle = rail.element.querySelector('.desk-side-resize')!;
        handle.dispatch('pointerdown', {
            button: 0, clientX: 400, pointerId: 1,
        });
        const moves = listeners.pointermove || [];
        // 同一帧里连续来 3 次移动 → 只排 1 个 rAF，宽度先不写 ✓
        moves.forEach((fn) => fn({ clientX: 380 }));
        moves.forEach((fn) => fn({ clientX: 360 }));
        moves.forEach((fn) => fn({ clientX: 350 }));
        expect(queued.length).toBe(1);
        expect(rail.panel.style.width).toBe('320px');
        queued.shift()!();
        expect(rail.panel.style.width).toBe('370px');
        for (const fn of listeners.pointerup || []) fn({});
        expect(rail.panel.style.width).toBe('370px');
        rail.destroy();
    });

    it('拖动期间不套用全站 `*` 光标规则（避免长 PI 会话 DOM 全量样式重算）✓', () => {
        expect(CSS).not.toContain('body.desk-resizing-side *');
        expect(CSS).toContain('body.desk-resizing-side { cursor: col-resize !important;');
    });

    it('源码：append 顺序是 resizeHandle → panel → rail ✓', () => {
        expect(SOURCE).toContain(
            'this.element.append(this.resizeHandle, this.panel, rail);');
        expect(SOURCE).not.toContain(
            'this.element.append(this.panel, this.resizeHandle, rail);');
    });
});

describe('底部面板拖动条：0 高度但仍可拖动', () => {
    it('视觉高度 0，8px 透明命中区，保留 row-resize 与双击复位 ✓', () => {
        const start = CSS.indexOf('.desk-dock-splitter {');
        const end = CSS.indexOf('body.desk-resizing-dock');
        expect(start).toBeGreaterThanOrEqual(0);
        expect(end).toBeGreaterThan(start);
        const rule = CSS.slice(start, end);
        expect(rule).toContain('height: 0;');
        expect(rule).toContain('margin: 0;');
        expect(rule).toContain('border: 0;');
        expect(rule).toContain('cursor: row-resize;');
        expect(rule).toContain('.desk-dock-splitter::after');
        expect(rule).toContain('top: -4px;');
        expect(rule).toContain('height: 8px;');
        const page = readFileSync('src/desk/chart-page.ts', 'utf8');
        expect(page).toContain("bar.className = 'desk-dock-splitter';");
        expect(page).toContain("bar.addEventListener('mousedown', drag);");
    });
});
