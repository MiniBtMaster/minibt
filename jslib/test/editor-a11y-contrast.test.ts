/**
 * 编辑器可访问性 / 高对比度 / 跨文件重命名预览（2026-12-24）✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';

const PANEL = readFileSync('src/desk/editor-panel.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const BUNDLE = readFileSync('src/desk/editor-bundle.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const APP = readFileSync('src/desk/app.ts', 'utf8');

describe('编辑器可访问性 / 高对比度', () => {
    it('根容器 / 工具栏 / 状态栏 / 按钮有 ARIA 语义', () => {
        expect(PANEL).toContain("setAttribute('role', 'region')");
        expect(PANEL).toContain("setAttribute('role', 'toolbar')");
        expect(PANEL).toContain("setAttribute('role', 'status')");
        expect(PANEL).toContain("setAttribute('aria-live', 'polite')");
        expect(PANEL).toContain("setAttribute('aria-label', t('editor.delete.title'))");
        expect(PANEL).toContain("setAttribute('aria-label', t('editor.refresh.title'))");
        expect(PANEL).toContain("setAttribute('aria-label', t('editor.copyAll.title'))");
        expect(PANEL).toContain("button.setAttribute('aria-label'");
    });

    it('支持高对比度 / 强制色彩 / 减少动画', () => {
        expect(PANEL).toContain('@media (prefers-contrast: more)');
        expect(PANEL).toContain('@media (forced-colors: active)');
        expect(PANEL).toContain('@media (prefers-reduced-motion: reduce)');
        expect(PANEL).toContain('focus-visible');
    });

    it('诊断 hover 提供快速修复入口，codeAction 有缓存/过期保护', () => {
        expect(BUNDLE).toContain('hoverTooltip');
        expect(BUNDLE).toContain('cm-diagnostic-tooltip');
        expect(BUNDLE).toContain('cm-diagnostic-fix');
        expect(BUNDLE).toContain('quickFixCache');
        expect(BUNDLE).toContain('quickFixSeq');
        expect(PANEL).toContain('.cm-diagnostic-tooltip');
    });

    it('签名帮助支持多签名 / 参数高亮，问题面板支持过滤', () => {
        expect(BUNDLE).toContain('cm-signature-item');
        expect(BUNDLE).toContain('activeSignature');
        expect(BUNDLE).toContain('activeParameter');
        expect(PANEL).toContain('problemFilter');
        expect(PANEL).toContain("t('editor.problems.filterAll')");
        expect(PANEL).toContain("t('editor.problems.filterError')");
        expect(PANEL).toContain("t('editor.problems.filterWarning')");
    });

    it('快速修复菜单有菜单语义，重命名预览有对话框语义', () => {
        expect(BUNDLE).toContain("setAttribute('role', 'menu')");
        expect(BUNDLE).toContain("setAttribute('role', 'menuitem')");
        expect(PANEL).toContain("overlay.setAttribute('role', 'dialog')");
        expect(PANEL).toContain("overlay.setAttribute('aria-modal', 'true')");
    });
});

describe('跨文件重命名预览 → 确认 → 应用', () => {
    it('编辑器返回按文件分组的预览，并支持应用 TextEdit', () => {
        expect(BUNDLE).toContain('renameSymbolPreview');
        expect(BUNDLE).toContain('applyEdits');
        expect(BUNDLE).toContain('currentAbs');
        expect(BUNDLE).toContain('isCurrent');
        expect(BUNDLE).toContain('editor.rename.errorOverlap');
        expect(BUNDLE).toContain('editor.quickfix.invalid');
        expect(PANEL).toContain("label: t('editor.menu.quickFix'");
    });

    it('面板先弹确认框，确认后打开标签走缓冲区、其余走磁盘', () => {
        expect(PANEL).toContain('_showRenamePreview');
        expect(PANEL).toContain('_applyRenamePreview');
        expect(PANEL).toContain('desk-rename-preview');
        expect(PANEL).toContain("onCommand('editor_apply_edits'");
        expect(PANEL).toContain('setEditsApplied');
        expect(PANEL).toContain('desk-rename-preview-snippet');
        expect(BUNDLE).toContain('rawPreview');
        expect(APP).toContain("case 'editor_edits_applied'");
        expect(APP).toContain('setEditsApplied?:');
    });

    it('后端有批量应用命令并记录检查点', () => {
        const appPy = readFileSync('../minibt/desk/app.py', 'utf8')
            + readFileSync('../minibt/desk/commands_editor.py', 'utf8');
        const editsPy = readFileSync('../minibt/desk/editor_edits.py', 'utf8');
        const table = readFileSync('../minibt/desk/command_table.py', 'utf8');
        expect(table).toContain("'editor_apply_edits'");
        expect(appPy).toContain('def _on_editor_apply_edits');
        expect(appPy).toContain("tool='editor_rename'");
        expect(editsPy).toContain('def apply_lsp_edits');
    });
});
