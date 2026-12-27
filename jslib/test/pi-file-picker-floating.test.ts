/**
 * `@文件` 选择控件 = **悬浮窗**（不再夹在输入框和对话输出之间被压成一条）✓
 *
 * 用户 2026-12-17：输入 `@` 或点下方 `@` 按钮时，输入框上方有一个控件用于选
 * 要引用的文件，但高度太小 → 删掉那块布局，改成浮在输入框上方的悬浮窗。
 */
import { beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

let PiChat: any;

/** 最小可用的 PiChat：只给 `@文件` 悬浮窗要用的那几个字段 ✓ */
function makeChat(inputValue = '@p'): any {
    const chat: any = Object.create(PiChat.prototype);
    chat.files = new StubElement('div');
    chat.files.className = 'desk-pi-files';
    chat.files.style.display = 'none';
    chat.composer = new StubElement('div');
    chat.element = new StubElement('div');
    chat.input = new StubElement('textarea');
    chat.input.value = inputValue;
    chat.input.selectionStart = inputValue.length;
    chat.input.focus = () => { /* no-op */ };
    chat.refs = new Set<string>();
    chat.fileRows = [];
    chat.fileAt = -1;
    chat.filesOpen = false;
    return chat;
}

function findAll(node: any, cls: string): any[] {
    const out: any[] = [];
    const walk = (current: any) => {
        if ((current.className || '').split(/\s+/).includes(cls)) out.push(current);
        for (const child of current.children || []) walk(child);
    };
    walk(node);
    return out;
}

const ITEMS = [
    { path: 'minibt/desk/app.py' },
    { path: 'jslib/src/desk/pi-chat.ts' },
    { path: 'minibt/desk/pi.py' },
];

describe('`@文件` 选择：悬浮窗', () => {
    beforeAll(async () => {
        installDom();
        ({ PiChat } = await import('../src/desk/pi-chat'));
    });
    beforeEach(() => { installDom(); });

    it('setFiles → 悬浮窗（含标题 / 提示 / 三条候选）✓', () => {
        const chat = makeChat();
        chat.setFiles(ITEMS);
        expect(chat.filesOpen).toBe(true);
        expect(chat.files.style.display).toBe('');
        expect(chat.fileRows).toHaveLength(3);
        expect(chat.fileAt).toBe(0);          // 默认高亮第一条 ✓
        expect(findAll(chat.files, 'desk-pi-files-head')).toHaveLength(1);
        expect(findAll(chat.files, 'desk-pi-file')).toHaveLength(3);
        expect(findAll(chat.files, 'desk-pi-file')[0].className)
            .toContain('on');
        // 提示文字说明用法 ✓
        const keys = findAll(chat.files, 'desk-pi-cmds-keys')[0];
        expect(keys.textContent).toContain('Enter');
    });

    it('空结果 → 收起（不留一块空面板）✓', () => {
        const chat = makeChat();
        chat.setFiles(ITEMS);
        chat.setFiles([]);
        expect(chat.filesOpen).toBe(false);
        expect(chat.files.style.display).toBe('none');
        expect(chat.fileRows).toHaveLength(0);
    });

    it('mousedown 选一条 → 插入 `@路径 ` + 收起 + 记进 refs ✓', () => {
        const chat = makeChat('看看 @py');
        chat.input.selectionStart = 6;
        chat.setFiles(ITEMS);
        const button = findAll(chat.files, 'desk-pi-file')[2];
        button.dispatch('mousedown', {});
        expect(chat.input.value).toBe('看看 @minibt/desk/pi.py ');
        expect(chat.refs.has('minibt/desk/pi.py')).toBe(true);
        expect(chat.filesOpen).toBe(false);
        expect(chat.files.style.display).toBe('none');
    });

    it('applyFileRef 保留光标后面的内容 ✓', () => {
        const chat = makeChat('看看 @ap 再说什么');
        chat.input.selectionStart = 6;        // 光标停在 `@ap` 后面
        chat.setFiles(ITEMS);
        chat.applyFileRef('minibt/desk/app.py');
        expect(chat.input.value).toBe('看看 @minibt/desk/app.py  再说什么');
    });

    it('hideFiles 清空候选并把面板收起 ✓', () => {
        const chat = makeChat();
        chat.setFiles(ITEMS);
        chat.hideFiles();
        expect(chat.filesOpen).toBe(false);
        expect(chat.fileRows).toEqual([]);
        expect(chat.fileAt).toBe(-1);
        expect(chat.files.style.display).toBe('none');
    });

    it('positionFiles：bottom 按输入区高度算（悬浮在输入框上方）✓', () => {
        const chat = makeChat();
        // StubElement 的 offsetHeight / clientHeight 是 getter → 就地覆盖 ✓
        Object.defineProperty(chat.composer, 'offsetHeight', { value: 120 });
        Object.defineProperty(chat.element, 'clientHeight', { value: 600 });
        chat.setFiles(ITEMS);
        expect(chat.files.style.bottom).toBe('126px');
        expect(chat.files.style.maxHeight).toBe('270px');   // 600 * 0.45 ✓
    });

    it('目录行（dir=1）排在前面并带 📁 标记 ✓', () => {
        const chat = makeChat();
        chat.setFiles([
            { path: 'build/build.sh' },
            { path: 'build/out/', dir: '1' },
            { path: 'build/notes.txt' },
        ]);
        expect(chat.fileRows[0].dir).toBe(true);
        expect(chat.fileRows[0].path).toBe('build/out/');
        const first = findAll(chat.files, 'desk-pi-file')[0];
        expect(first.textContent).toContain('📁');
        expect(first.textContent).toContain('build/out/');
        // 路径以 `/` 结尾也算目录（后端没给 dir 字段也认 ✓）
        expect(chat.fileRows.filter((row: any) => row.dir)).toHaveLength(1);
    });

    it('选中目录 → 插入 `@build/`（无空格）、面板不关、继续搜 ✓', async () => {
        const chat = makeChat('@bu');
        chat.input.selectionStart = 3;
        const asked: string[] = [];
        chat.options = { onCommand: (cmd: string, payload: any) => {
            if (cmd === 'ai_files') asked.push(String(payload?.query || ''));
        } };
        chat.fileTimer = undefined;
        chat.setFiles([{ path: 'build/', dir: '1' }, { path: 'build/a.py' }]);
        const dirRow = findAll(chat.files, 'desk-pi-file')[0];
        dirRow.dispatch('mousedown', {});
        expect(chat.input.value).toBe('@build/');       // 不留空格 ✓
        expect(chat.filesOpen).toBe(true);              // 面板还开着 ✓
        expect(chat.refs.size).toBe(0);                 // 目录不进 refs ✓
        // `ai_files` 是 180ms 防抖后才发的 → 等一拍 ✓
        await new Promise((done) => setTimeout(done, 260));
        expect(asked).toEqual(['build/']);              // 继续在目录里搜 ✓
    });

    it('最多 30 条候选（不刷一屏）✓', () => {
        const chat = makeChat();
        chat.setFiles(Array.from({ length: 60 }, (_item, index) => ({
            path: `file${index}.py`,
        })));
        expect(chat.fileRows).toHaveLength(30);
    });
});
