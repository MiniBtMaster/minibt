/** 编辑器 diff 合并视图（@codemirror/merge）：只在 showDiff 时按需加载 ✓ */
import type { Extension } from '@codemirror/state';
import { unifiedMergeView } from '@codemirror/merge';

interface EditorMergeBundle {
    unifiedMergeView(options: Record<string, unknown>): Extension;
}

(window as unknown as { DeskEditorMerge?: EditorMergeBundle })
    .DeskEditorMerge = {
        unifiedMergeView: (options) => (
            unifiedMergeView(options as never) as Extension),
    };
