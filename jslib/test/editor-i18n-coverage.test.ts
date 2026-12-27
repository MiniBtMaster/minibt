/**
 * 编辑器 i18n 覆盖率检查（2026-12-24）✓
 *
 * 防止新增 `t('key')` 忘记补英文：扫描编辑器核心文件里所有 `t('...')`
 * 字面量 key，确保 `I18N_DICTS.en` 都有对应翻译。
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { I18N_DICTS } from '../src/desk/i18n';

const FILES = [
    'src/desk/editor-panel.ts',
    'src/desk/editor-bundle.ts',
    'src/desk/editor-lsp-bundle.ts',
    'src/desk/shortcuts',
];

function keysOf(file: string): string[] {
    const source = readFileSync(file, 'utf8');
    const keys = new Set<string>();
    const re = /\bt\(\s*'([^']+)'/g;
    let match: RegExpExecArray | null;
    while ((match = re.exec(source))) keys.add(match[1]);
    return [...keys];
}

describe('编辑器 i18n key 覆盖', () => {
    for (const file of FILES.filter((name) => name.endsWith('.ts'))) {
        it(`${file}：所有 t('key') 都在英文字典里`, () => {
            const missing = keysOf(file).filter(
                (key) => !I18N_DICTS.en[key]);
            expect(missing).toEqual([]);
        });
    }

    it('编辑器快捷键英文说明完整', () => {
        const source = readFileSync('src/desk/editor-shortcuts.ts', 'utf8');
        expect(source).toContain('File · Split · Language Service');
        expect(source).toContain('Quick Fix (LSP codeAction');
        expect(source).toContain('Code Folding');
        const en = readFileSync('../minibt_docs/docs/minibt_desk/manual/13.12_editor.md', 'utf8');
        expect(en).toContain('快速修复');
    });
});
