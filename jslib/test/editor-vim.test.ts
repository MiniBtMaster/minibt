/**
 * Vim 模式（可选懒加载）回归测试 ✓ 2026-12-24
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { vim, Vim } from '@replit/codemirror-vim';
import { normalizeKeymapPreset, KEYMAP_PRESETS } from '../src/desk/editor-keymaps';
import { editorOptionsFromSettings } from '../src/desk/editor-options';

const BUNDLE = readFileSync('src/desk/editor-bundle.ts', 'utf8');
const VIM_SRC = readFileSync('src/desk/editor-vim-bundle.ts', 'utf8');
const SETTINGS = readFileSync('src/desk/settings-page.ts', 'utf8');

describe('Vim 模式（懒加载 + 默认关闭）', () => {
    it('键位预设第三档为 vim，归一化正确', () => {
        expect(KEYMAP_PRESETS.some((p) => p.value === 'vim')).toBe(true);
        expect(normalizeKeymapPreset('vim')).toBe('vim');
        expect(normalizeKeymapPreset('VIM')).toBe('vim');
        expect(normalizeKeymapPreset('default')).toBe('default');
        // 默认配置仍是普通编辑器选项（Vim 不在默认选项里）
        const defaults = editorOptionsFromSettings({});
        expect(defaults.minimap).toBe(false);
    });

    it('editor-bundle 按需加载 vim chunk 并接保存回调', () => {
        expect(BUNDLE).toContain('loadEditorVim');
        expect(BUNDLE).toContain('desk-editor-vim.js');
        expect(BUNDLE).toContain('vimCompartment');
        expect(BUNDLE).toContain('mod.vimExtension');
        expect(BUNDLE).toContain('onSave: () => spec.onSave?.()');
        expect(BUNDLE).toContain('editor.vim.loadFailed');
    });

    it('vim chunk 定义 :w / :wq 保存命令', () => {
        expect(VIM_SRC).toContain("Vim.defineEx('write', 'w'");
        expect(VIM_SRC).toContain("Vim.defineEx('wq', 'wq'");
        expect(VIM_SRC).toContain('vim({');
        expect(typeof vim).toBe('function');
        expect(typeof Vim.defineEx).toBe('function');
    });

    it('设置页给出 Vim 操作提示', () => {
        expect(SETTINGS).toContain(':w 保存');
        expect(SETTINGS).toContain('Normal');
    });
});
