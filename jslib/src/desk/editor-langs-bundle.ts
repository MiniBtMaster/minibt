/** 编辑器语言包（Markdown / JSON）：按需懒加载 ✓
 *
 * 依赖的 CodeMirror 运行时由 `desk-editor.js` 挂在全局（`__DeskEdState` 等），
 * 这里通过 Rollup external 复用同一实例，避免重复打包 / facet 身份不一致 ✓ */
import type { Extension } from '@codemirror/state';
import { markdown as markdownLang } from '@codemirror/lang-markdown';
import { json as jsonLang } from '@codemirror/lang-json';

(window as unknown as {
    DeskEditorLangs?: {
        markdown: () => Extension;
        json: () => Extension;
    };
}).DeskEditorLangs = {
    markdown: () => markdownLang() as unknown as Extension,
    json: () => jsonLang() as unknown as Extension,
};
