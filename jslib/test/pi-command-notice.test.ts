import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

/**
 * `/` 命令（如 `/compress`）在**对话区**要有可见反馈（用户 2026-12-19）
 *
 * 以前：`/compress` 只在底部状态栏写一行小字（`this.status.textContent`）→
 * 对话区里什么都看不到，用户以为命令没执行。
 * 现在：命令 / 系统事件都往对话里推一条 `.desk-pi-note` 反馈行 ✓
 *
 * ★ 2026-12-19 二次修复：一开始错用了 `.desk-pi-notice`（右上角 toast 的类，
 *   `position:fixed; opacity:0`）→ 对话里那行透明看不见 ✗ → 已改名 ✓
 */
const SRC = readFileSync(
    resolve(__dirname, '../src/desk/pi-chat.ts'), 'utf8');
const CSS = readFileSync(
    resolve(__dirname, '../src/desk/desk.css'), 'utf8')
    + readFileSync(
        resolve(__dirname, '../src/desk/desk-pages.css'), 'utf8');

describe('PI 命令 / 系统反馈行（用户 2026-12-19）', () => {
    it('有 pushNotice / noticeRow / clearNotices 三个方法', () => {
        expect(SRC).toContain('private pushNotice(');
        expect(SRC).toContain('private noticeRow(');
        expect(SRC).toContain('private clearNotices(');
    });

    it('`/` 本地命令执行前先推一条反馈（compress / stop / model / new）', () => {
        expect(SRC).toContain('SLASH_NOTICE');
        for (const action of ['compress', 'stop', 'models', 'skills', 'new']) {
            expect(SRC).toContain(`${action}: `);
        }
        // applySlash 的本地分支必须先 pushNotice 再 onLocal ✓
        const local = SRC.slice(SRC.indexOf('const action = String(item.action'),
                                SRC.indexOf('const action = String(item.action')
                                + 1200);
        expect(local).toContain('this.pushNotice(');
        expect(local.indexOf('this.pushNotice('))
            .toBeLessThan(local.indexOf('this.options.onLocal?.'));
    });

    it('后端事件（压缩 / 裁剪 / 排队 / 追加）也要落到对话里', () => {
        for (const kind of ['appended', 'queued', 'compressed', 'trimmed',
                            'context_warn']) {
            expect(SRC).toContain(`'${kind}'`);
        }
        const region = SRC.slice(SRC.indexOf("if (kind === 'appended')"),
                                 SRC.indexOf("if (kind === 'error')"));
        // 这几类事件都要 pushNotice（不能只写 status 小字 ✗）
        expect(region).toContain('this.pushNotice(');
        expect(region).not.toContain('this.status.textContent');
    });

    it('整页 render() 之后反馈行还要在（render 会清空 log）', () => {
        const render = SRC.slice(SRC.indexOf('private render(): void {'));
        const body = render.slice(0, render.indexOf('if (this.streaming'));
        expect(body).toContain('for (const notice of this.notices)');
    });

    it('发新消息 / 关会话时清掉旧反馈行', () => {
        expect(SRC).toContain('this.clearNotices();');
        expect(SRC).toContain('this.notices = [];');
    });

    it('裁剪 / 压缩**不再**往对话里推提示行（用户 2026-12-19 二次反馈）', () => {
        // 「上下文已用 82%（裁剪前 · 顶栏是实时值）」「已裁剪 N 条更早消息」
        // 一路刷屏，还把裁剪前的旧数字和顶栏实时值摆在一起（看着像乱跳）✗
        // → 这三类事件静默丢弃；上下文只认顶栏（模型真值 + usage 事件）✓
        expect(SRC).not.toContain('（裁剪前 · 顶栏是实时值）');
        expect(SRC).not.toContain('（发给模型的旧历史）');
        expect(SRC).not.toContain('（模型上下文 ');
        const region = SRC.slice(SRC.indexOf("if (kind === 'context_warn'"),
                                 SRC.indexOf("if (kind === 'error')"));
        expect(region).toContain('return;');
        expect(region).not.toContain('this.pushNotice(');
    });

    it('bind() 直接用后端算好的上下文（前端不再留旧真值 / 换算）', () => {
        const at = SRC.indexOf('bind(session: Record<string, unknown>)');
        const body = SRC.slice(at, at + 5000);
        // ★ 用户 2026-12-19：上下文进度**只交给后端 context_report**
        //   （模型报回来的真值；没有就是 'estimate' → 界面显示「—」）
        //   前端那套 keepReal 保守逻辑已删 ✓
        expect(body).not.toContain('keepReal =');
        expect(body).not.toContain('context_real');
        expect(body).toContain('Number(session.context || 0)');
        expect(body).toContain('String(session.contextSource');
        expect(body).toContain('this.contextSource = nextSource;');
    });

    it('反馈行有独立样式（含完成 / 提示 / 失败三态）', () => {
        expect(CSS).toContain('.desk-pi-note {');
        expect(CSS).toContain('.desk-pi-note-tag {');
        expect(CSS).toContain('.desk-pi-note-text {');
        expect(CSS).toContain('.desk-pi-note.ok');
        expect(CSS).toContain('.desk-pi-note.warn');
        expect(CSS).toContain('.desk-pi-note.error');
    });

    /**
     * ★ 类名**不能**是 `.desk-pi-notice`（用户 2026-12-19 二次反馈：
     *   `/compress` 后对话区还是看不到任何东西）
     *
     * `.desk-pi-notice` 是**右上角任务完成 toast** 的类（`position:fixed;
     * top:46px; right:18px; opacity:0`，加 `.on` 才显示）→ 反馈行以前用同一个
     * 类名，DOM 在但**透明 + 飘到右上角** → 肉眼看不见 ✗
     */
    it('反馈行类名和右上角 toast（.desk-pi-notice）不撞车', () => {
        const row = SRC.slice(SRC.indexOf('private noticeRow('),
                              SRC.indexOf('private noticeRow(') + 1200);
        expect(row).toContain('desk-pi-note ');
        expect(row).toContain('desk-pi-note-tag');
        expect(row).toContain('desk-pi-note-text');
        // 不许再用 toast 的类名 ✓（注释里提到旧类名不算，只看代码行）
        const code = row.split('\n')
            .filter((line) => !line.trim().startsWith('//')
                               && !line.trim().startsWith('*'))
            .join('\n');
        expect(code).not.toContain('desk-pi-notice');
        // 清 DOM 的选择器也要用新类名 ✓（否则发新消息时清不掉旧反馈行）
        expect(SRC).toContain("querySelectorAll('.desk-pi-note')");
        expect(SRC).not.toContain("querySelectorAll('.desk-pi-notice')");
    });

    it('对话内反馈行的 CSS 不能被 toast 的 fixed / opacity:0 带跑', () => {
        // toast 的 `.desk-pi-notice { … opacity: 0 … }` 还在（右上角提醒要用 ✓）
        const toast = CSS.slice(CSS.indexOf('.desk-pi-notice {'),
                                CSS.indexOf('.desk-pi-notice.on'));
        expect(toast).toContain('position: fixed');
        expect(toast).toContain('opacity: 0');
        // 对话内那行必须是**正常文档流 + 可见** ✓
        const note = CSS.slice(CSS.indexOf('.desk-pi-note {'),
                               CSS.indexOf('.desk-pi-note-tag {'));
        expect(note).toContain('position: static');
        expect(note).toContain('opacity: 1');
        expect(note).not.toContain('position: fixed');
    });
});
