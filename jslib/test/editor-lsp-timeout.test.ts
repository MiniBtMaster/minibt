/**
 * LSP 长任务取消 / 超时降级（2026-12-24）✓
 *
 * 后端：诊断超时降级为 info 诊断、过期结果丢弃、大文件跳过 ruff；
 * 前端：按方法超时、签名请求版本丢弃、诊断看门狗提示。
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';

const BUNDLE = readFileSync('src/desk/editor-bundle.ts', 'utf8');
const LSP = readFileSync('src/desk/editor-lsp-bundle.ts', 'utf8');
const I18N = readFileSync('src/desk/i18n.ts', 'utf8');
const BACKEND = readFileSync('../minibt/desk/lsp.py', 'utf8');

describe('LSP 长任务取消 / 超时降级', () => {
    it('前端请求按方法设置超时预算', () => {
        expect(LSP).toContain('timeoutForMethod');
        expect(LSP).toContain("method === 'textDocument/rename'");
        expect(LSP).toContain('return 9000;');
        expect(LSP).toContain('return 6000;');
        expect(LSP).toContain('return 4000;');
        expect(LSP).toContain('timeoutForMethod(method)');
    });

    it('签名请求：文档版本变化丢弃，超时清理 tooltip', () => {
        expect(BUNDLE).toContain('const version = docVersion;');
        expect(BUNDLE).toContain('version !== docVersion');
        expect(BUNDLE).toContain('if (seq === signatureSeq) clearSignature();');
    });

    it('诊断看门狗：超时提示并保留上次结果', () => {
        expect(BUNDLE).toContain('diagWatchdog');
        expect(BUNDLE).toContain("t('editor.lsp.diagTimeout')");
        expect(BUNDLE).toContain('diagAtVersion');
        expect(I18N).toContain('editor.lsp.diagTimeout');
        expect(I18N).toContain('Diagnostics timed out');
    });

    it('后端：超时降级 info 诊断 + 过期结果丢弃 + 大文件跳过', () => {
        expect(BACKEND).toContain('MINIBT_DESK_LSP_DIAG_TIMEOUT');
        expect(BACKEND).toContain('MINIBT_DESK_LSP_DIAG_MAX_CHARS');
        expect(BACKEND).toContain('MINIBT_DESK_LSP_FIX_TIMEOUT');
        expect(BACKEND).toContain('ruff_timed_out');
        expect(BACKEND).toContain("self.ruff_skip_reason = 'large'");
        expect(BACKEND).toContain('_diag_seq');
        expect(BACKEND).toContain('latest_text != text');
    });
});
