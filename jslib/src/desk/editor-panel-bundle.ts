/** 编辑器面板（EditorPanel）懒加载包（IIFE → 全局 `DeskEditorPanelBundle`）✓ */
import { EditorPanel } from './editor-panel';

const bundle = { EditorPanel };

(window as unknown as { DeskEditorPanelBundle?: typeof bundle })
    .DeskEditorPanelBundle = bundle;
