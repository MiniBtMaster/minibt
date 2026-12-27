/** 编辑器语言服务（jedi / WebSocket LSP）按需 chunk ✓
 *
 * 与 `desk-editor.js` 共享 CodeMirror 运行时（通过 `__DeskEd*` 全局），
 * 编辑器先显示出来，再异步加载本 chunk 注入补全 / 悬停 / 诊断扩展 ✓ */
import type { Extension } from '@codemirror/state';
import type { EditorView } from '@codemirror/view';
import {
    LanguageServerClient, WebSocketTransport,
    formatDocument, languageServerWithTransport,
} from 'codemirror-languageserver';

export interface EditorLspSpec {
    path?: string;
    lsp?: { url: string; root: string };
    onLspStatus?: (text: string, level?: 'ok' | 'error' | 'off') => void;
    /** 翻译函数由 editor-bundle 传入（避免本 chunk 重复打包 i18n 字典 ✓） */
    t?: (key: string, params?: Record<string, string | number | boolean>) => string;
}

function translate(spec: EditorLspSpec,
                  key: string,
                  params?: Record<string, string | number | boolean>): string {
    return spec.t ? spec.t(key, params) : key;
}

export interface EditorLspBundle {
    createClient(spec: EditorLspSpec): LanguageServerClient | null;
    extensions(spec: EditorLspSpec,
               client: LanguageServerClient | null): Extension[];
    request(client: LanguageServerClient, method: string,
            params: Record<string, unknown>): Promise<unknown>;
    formatDocument(view: EditorView): void;
}

function languageIdOf(path?: string): string {
    const name = String(path || '').toLowerCase();
    if (!name || name.endsWith('.py') || name.endsWith('.pyi')) return 'python';
    if (name.endsWith('.md')) return 'markdown';
    if (name.endsWith('.json')) return 'json';
    return 'plaintext';
}

const BACKSLASH = String.fromCharCode(92);

function fileUri(path: string): string {
    const text = String(path || '').split(BACKSLASH).join('/');
    if (!text) return 'file:///';
    return text.startsWith('/') ? `file://${text}` : `file:///${text}`;
}

/** 不同方法的超时预算（长任务避免卡死；超时由调用方降级 ✓ 2026-12-24） */
function timeoutForMethod(method: string): number {
    if (method === 'textDocument/rename'
        || method === 'textDocument/prepareRename'
        || method === 'workspace/symbol') {
        return 9000;
    }
    if (method === 'textDocument/codeAction'
        || method === 'textDocument/formatting') {
        return 6000;
    }
    if (method === 'textDocument/signatureHelp'
        || method === 'textDocument/hover'
        || method === 'textDocument/definition'
        || method === 'textDocument/references') {
        return 4000;
    }
    return 4000;
}

/** 调 LSP 的 JSON-RPC（`LanguageServerClient.request` 是 protected，
 *  这里包一层；按方法超时避免长任务卡住 UI ✓） */
async function lspRequest(client: LanguageServerClient, method: string,
                          params: Record<string, unknown>): Promise<unknown> {
    const call = (client as unknown as {
        request: (m: string, p: Record<string, unknown>,
                  timeout?: number) => Promise<unknown>;
    }).request.bind(client);
    return call(method, params, timeoutForMethod(method));
}

/** 建 LSP 客户端（只有 Python 文件才有；其它文件返回 null 静默降级 ✓） */
function createClient(spec: EditorLspSpec): LanguageServerClient | null {
    if (languageIdOf(spec.path) !== 'python') return null;
    const info = spec.lsp;
    if (!info?.url) return null;
    try {
        return new LanguageServerClient({
            rootUri: fileUri(info.root || ''),
            workspaceFolders: info.root ? [{
                uri: fileUri(info.root), name: 'personal',
            }] : null,
            documentUri: fileUri(spec.path || ''),
            languageId: 'python',
            transport: new WebSocketTransport(info.url),
            onCapabilities: () => spec.onLspStatus?.(
                translate(spec, 'editor.lsp.connected'), 'ok'),
            onError: (error) => spec.onLspStatus?.(
                translate(spec, 'editor.lsp.error', { error: String(error) }), 'error'),
            onClose: () => spec.onLspStatus?.(
                translate(spec, 'editor.lsp.closed'), 'off'),
        });
    } catch (error) {
        spec.onLspStatus?.(translate(spec, 'editor.lsp.connectFailed', {
            error: String(error),
        }), 'error');
        return null;
    }
}

/** 把 client 变成 CodeMirror 扩展（补全 / 悬停 / 跳转 / 诊断 / F2 重命名 ✓） */
function lspExtensions(spec: EditorLspSpec,
                       client: LanguageServerClient | null): Extension[] {
    if (languageIdOf(spec.path) !== 'python') {
        spec.onLspStatus?.(translate(spec, 'editor.lsp.noService'), 'off');
        return [];
    }
    if (!client) {
        spec.onLspStatus?.(translate(spec, 'editor.lsp.notEnabled'), 'off');
        return [];
    }
    try {
        // ⚠ 必须用 `languageServerWithTransport`：`languageServer` 会**另建**
        //   一个 client（忽略传入的），那个 client 没挂到 view 上 →
        //   永远不发 `didOpen`，诊断 / 补全全哑 ✗
        return languageServerWithTransport({
            client,
            rootUri: fileUri(spec.lsp?.root || ''),
            workspaceFolders: spec.lsp?.root ? [{
                uri: fileUri(spec.lsp.root), name: 'personal',
            }] : null,
            documentUri: fileUri(spec.path || ''),
            languageId: 'python',
            // markdown 文档（jedi docstring）按 HTML 渲染，和 VS Code 一致 ✓
            allowHTMLContent: true,
        } as never) as Extension[];
    } catch (error) {
        spec.onLspStatus?.(translate(spec, 'editor.lsp.mountFailed', {
            error: String(error),
        }), 'error');
        return [];
    }
}

const bundle: EditorLspBundle = {
    createClient,
    extensions: lspExtensions,
    request: lspRequest,
    formatDocument: (view) => {
        (formatDocument as unknown as (v: EditorView) => unknown)(view);
    },
};

(window as unknown as { DeskEditorLsp?: EditorLspBundle })
    .DeskEditorLsp = bundle;
