/** 编辑器 Vim 模式（按需懒加载 chunk ✓ 2026-12-24）
 *
 * 只在用户把键位方案切到 Vim 时加载；默认 Default 不下载本 chunk ✓
 * 与 `desk-editor.js` 共享 CodeMirror 运行时（通过 `__DeskEd*` 全局）。
 */
import type { Extension } from '@codemirror/state';
import { vim, Vim } from '@replit/codemirror-vim';

export interface VimHooks {
    /** `:w` / `:wq` 保存回调（由 editor-bundle 传入 `spec.onSave` ✓） */
    onSave?: () => void;
}

export interface EditorVimBundle {
    vimExtension(hooks?: VimHooks): Extension;
}

let saveHook: (() => void) | null = null;
let exDefined = false;

function defineWriteCommands(): void {
    if (exDefined) return;
    exDefined = true;
    try {
        Vim.defineEx('write', 'w', () => { saveHook?.(); });
        Vim.defineEx('wq', 'wq', () => { saveHook?.(); });
        Vim.defineEx('wall', 'wa', () => { saveHook?.(); });
    } catch { /* 旧版本没有 defineEx 时静默降级 */ }
}

const bundle: EditorVimBundle = {
    vimExtension: (hooks) => {
        saveHook = hooks?.onSave || null;
        defineWriteCommands();
        return vim({
            status: true,
        }) as unknown as Extension;
    },
};

(window as unknown as { DeskEditorVim?: EditorVimBundle })
    .DeskEditorVim = bundle;
