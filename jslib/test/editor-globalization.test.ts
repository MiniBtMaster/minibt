/**
 * 编辑器全球化习惯层（2026-12-24）✓
 *
 * 覆盖：
 *   - 键位预设（default / vscode）归一化
 *   - 平台化快捷键显示（Windows/Linux ↔ macOS）
 *   - 编辑器外观选项从 settings 安全归一化
 *   - 面板 IME 防护 / Open in VS Code / 问题面板接线（源码检查）
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import {
    KEYMAP_PRESETS, normalizeKeymapPreset,
} from '../src/desk/editor-keymaps';
import {
    EDITOR_SHORTCUTS, editorShortcutsForPlatform,
    formatShortcutKeys, isMacPlatform, shortcutKeyCaps,
} from '../src/desk/editor-shortcuts';
import {
    editorOptionsFromSettings, hasEditorSurfaceSettings,
    mergeEditorOptions,
} from '../src/desk/editor-options';

const PANEL = readFileSync('src/desk/editor-panel.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const BUNDLE = readFileSync('src/desk/editor-bundle.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const APP = readFileSync('src/desk/app.ts', 'utf8')
    .replace(/\r\n/g, '\n');

describe('键位预设', () => {
    it('只认 default / vscode，坏值回退 default', () => {
        expect(normalizeKeymapPreset('vscode')).toBe('vscode');
        expect(normalizeKeymapPreset('VS Code')).toBe('default');
        expect(normalizeKeymapPreset(null)).toBe('default');
        expect(normalizeKeymapPreset('nope')).toBe('default');
    });

    it('提供 Default / VS Code 风格 / Vim 三档', () => {
        expect(KEYMAP_PRESETS.map((item) => item.value))
            .toEqual(['default', 'vscode', 'vim']);
        expect(normalizeKeymapPreset('Vim')).toBe('vim');
    });

    it('Vim 模式单独懒加载，默认不加载 chunk', () => {
        expect(BUNDLE).toContain('loadEditorVim');
        expect(BUNDLE).toContain('desk-editor-vim.js');
        expect(BUNDLE).toContain('vimCompartment');
        expect(BUNDLE).not.toContain("import { vim }");
    });

    it('编辑器里两档共用基础键位，VS Code 档额外补 Ctrl+H / F8', () => {
        expect(BUNDLE).toContain('buildEditorKeymap');
        expect(BUNDLE).toContain('keymapCompartment');
        expect(BUNDLE).toContain("preset === 'vscode'");
        expect(BUNDLE).toContain("key: 'Mod-h'");
        expect(BUNDLE).toContain("key: 'F8'");
        expect(BUNDLE).toContain('setKeymapPreset');
    });
});

describe('平台化快捷键显示', () => {
    it('识别 macOS / Windows / Linux', () => {
        expect(isMacPlatform({ platform: 'MacIntel' })).toBe(true);
        expect(isMacPlatform({ userAgent: 'Mozilla/5.0 (Macintosh)' })).toBe(true);
        expect(isMacPlatform({ platform: 'Win32' })).toBe(false);
        expect(isMacPlatform({ platform: 'Linux x86_64' })).toBe(false);
    });

    it('macOS 上 Ctrl → Cmd、Alt → Option；其它平台不变', () => {
        expect(formatShortcutKeys('Ctrl+S', true)).toBe('Cmd+S');
        expect(formatShortcutKeys('Shift+Alt+F', true)).toBe('Shift+Option+F');
        expect(formatShortcutKeys('Ctrl+K Ctrl+1', true))
            .toBe('Cmd+K Cmd+1');
        expect(formatShortcutKeys('Ctrl+S', false)).toBe('Ctrl+S');
    });

    it('快捷键总表按平台生成，键位不丢', () => {
        const mac = editorShortcutsForPlatform(true);
        const win = editorShortcutsForPlatform(false);
        expect(mac.reduce((n, g) => n + g.rows.length, 0))
            .toBe(EDITOR_SHORTCUTS.reduce((n, g) => n + g.rows.length, 0));
        const macKeys = mac.flatMap((g) => g.rows.map((r) => r.keys));
        expect(macKeys.some((key) => key.includes('Cmd+'))).toBe(true);
        expect(macKeys.every((key) => !key.includes('Ctrl+'))).toBe(true);
        expect(win.reduce((n, g) => n + g.rows.length, 0))
            .toBe(EDITOR_SHORTCUTS.reduce((n, g) => n + g.rows.length, 0));
        expect(editorShortcutsForPlatform(false, 'en')[0].title)
            .toBe('File · Split · Language Service');
        expect(shortcutKeyCaps('Ctrl+K Ctrl+1').length).toBe(2);
    });

    it('总表包含问题列表与在 VS Code 打开', () => {
        const keys = EDITOR_SHORTCUTS
            .flatMap((g) => g.rows.map((r) => r.keys)).join(' | ');
        expect(keys).toContain('Ctrl+Shift+M');
        expect(keys).toContain('Ctrl+Alt+O');
    });
});

describe('编辑器外观设置归一化', () => {
    it('缺省值与改造前一致：换行/行号/高亮/括号开，缩进 4，小地图关', () => {
        expect(editorOptionsFromSettings({})).toEqual({
            wordWrap: true, lineNumbers: true, highlightLine: true,
            autoCloseBrackets: true, tabSize: 4, minimap: false,
        });
    });

    it('非法 / 越界值被钳制', () => {
        const options = editorOptionsFromSettings({
            editor_tab_size: 99,
            editor_word_wrap: 'false',
            editor_minimap: true,
        });
        expect(options.tabSize).toBe(8);
        expect(options.wordWrap).toBe(false);
        expect(options.minimap).toBe(true);
        expect(editorOptionsFromSettings({ editor_tab_size: 1 }).tabSize)
            .toBe(2);
    });

    it('局部设置补丁只覆盖出现的键', () => {
        const current = editorOptionsFromSettings({
            editor_word_wrap: false, editor_tab_size: 2,
        });
        const next = mergeEditorOptions(current, { editor_minimap: true });
        expect(next.wordWrap).toBe(false);
        expect(next.tabSize).toBe(2);
        expect(next.minimap).toBe(true);
        expect(hasEditorSurfaceSettings({ editor_minimap: true })).toBe(true);
        expect(hasEditorSurfaceSettings({ editor_font_size: 14 })).toBe(false);
    });
});

describe('编辑器全球化接线（源码检查）', () => {
    it('CJK 输入法组合期间不触发面板快捷键', () => {
        expect(PANEL).toContain('event.isComposing');
        expect(PANEL).toContain('event.keyCode === 229');
    });

    it('工具栏 / 右键 / 命令面板 / 快捷键都能触发 Open in VS Code', () => {
        expect(PANEL).toContain("'editor_open_external'");
        expect(PANEL).toContain('_openExternal');
        expect(PANEL).toContain("lower === 'o'");
        expect(APP).toContain('编辑器：在 VS Code 中打开当前文件');
        expect(APP).toContain("case 'editor_external'");
    });

    it('问题面板接 LSP 诊断，Ctrl+Shift+M 可达', () => {
        expect(BUNDLE).toContain('forEachDiagnostic');
        expect(BUNDLE).toContain('getDiagnostics');
        expect(PANEL).toContain('_showProblems');
        expect(PANEL).toContain("lower === 'm'");
        expect(APP).toContain('编辑器：问题列表（诊断）');
    });

    it('签名帮助接 LSP signatureHelp 并以 tooltip 显示', () => {
        expect(BUNDLE).toContain('textDocument/signatureHelp');
        expect(BUNDLE).toContain('showTooltip');
    });

    it('快速修复（codeAction）前端接线：Ctrl+. / 菜单 / 命令面板 / LSP', () => {
        expect(BUNDLE).toContain("key: 'Mod-.'");
        expect(BUNDLE).toContain('textDocument/codeAction');
        expect(PANEL).toContain('quickFix');
        expect(APP).toContain('编辑器：快速修复');
        expect(APP).toContain('quickFix?: () => void;');
    });

    it('等宽字体栈包含 CJK 回退', () => {
        expect(BUNDLE).toContain('Noto Sans Mono CJK SC');
        expect(BUNDLE).toContain('Microsoft YaHei');
    });
});
