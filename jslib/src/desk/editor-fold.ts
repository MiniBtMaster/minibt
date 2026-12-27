/**
 * 代码折叠的**离线兜底**（不依赖 Python LSP ✓）
 *
 * 背景：`editor-bundle.ts` 的折叠范围以前**只来自** LSP
 * （`textDocument/foldingRange`）。语言服务没起来 / 断线 / 文件不是 Python
 * 时 `foldRanges` 是空的 → `foldable()` 一律返回 null →
 * `Ctrl+K Ctrl+0 / J / 1 / 2` 和 `Ctrl+Shift+[ ]` **按了没反应** ✗
 *
 * 这里给一份纯函数兜底（无 DOM、无 CodeMirror 依赖，方便单测 ✓）：
 *
 *   1. **缩进块**：以 `:` 结尾的行（Python 的 def / class / if / for / try…），
 *      块 = 后面所有缩进更深的连续行（空行跳过，不算断块 ✓）
 *   2. **跨行括号**：`(` `[` `{` 在本行没闭合、后面几行才闭合 → 也能折
 *      （Python 多行调用 / dict / JS 的 `{}` ✓）
 *
 * 字符串（含跨行 `"""` 文档字符串）和 `#` 注释里的 `:` / 括号**都不算** ✓
 * 行号统一是 **1 基**（和 CodeMirror `doc.line(n)` 对齐 ✓）
 */
export interface FoldSpan {
    /** 起始行（1 基，块的第一行） */
    from: number;
    /** 结束行（1 基，**闭区间**） */
    to: number;
}

export interface FoldSpanDepth extends FoldSpan {
    /** 嵌套深度：1 = 最外层 ✓ */
    depth: number;
}

/** 制表符按 4 个空格算（和编辑器默认缩进宽度一致 ✓） */
const TAB_WIDTH = 4;

function indentOf(line: string): number {
    let width = 0;
    for (let i = 0; i < line.length; i += 1) {
        const ch = line[i];
        if (ch === ' ') width += 1;
        else if (ch === '\t') width += TAB_WIDTH;
        else break;
    }
    return width;
}

/** 这一行的「代码部分」是不是以 `:` 结尾（块的开头）✓ */
function opensBlock(code: string): boolean {
    const text = String(code || '').replace(/\s+$/, '');
    return text.endsWith(':');
}

/**
 * 把每一行「去掉字符串和注释」→ 只剩代码骨架（缩进保留 ✓）
 *
 * 跨行的 `"""` / `'''` 文档字符串会一直吃到闭合那一行；那种行返回空串，
 * 后面按「空行」处理（既不算块开头，也不会把别人的块切断 ✓）
 */
function codeLines(lines: string[]): string[] {
    const out: string[] = [];
    let triple = '';                       // 正在跨行的三引号
    for (const line of lines) {
        let code = '';
        let quote = '';
        let i = 0;
        while (i < line.length) {
            const ch = line[i];
            if (triple) {
                if (ch === '\\') { i += 2; continue; }
                if (line.startsWith(triple, i)) { triple = ''; i += 3; continue; }
                i += 1;
                continue;
            }
            if (quote) {
                if (ch === '\\') { i += 2; continue; }
                if (ch === quote) { quote = ''; i += 1; continue; }
                i += 1;
                continue;
            }
            if (ch === '#') break;                       // 注释到行尾 ✓
            const head = line.slice(i, i + 3);
            if (head === '"""' || head === "'''") {
                triple = head;
                i += 3;
                code += ' ';
                continue;
            }
            if (ch === '"' || ch === "'") {
                quote = ch;
                i += 1;
                code += ' ';
                continue;
            }
            code += ch;
            i += 1;
        }
        out.push(code);
    }
    return out;
}

/**
 * 兜底折叠范围（缩进块 + 跨行括号）✓
 *
 * 返回按 `from` 升序（同 `from` 时大范围在前）排好序的、**去重**的范围。
 */
export function fallbackFoldSpans(text: string): FoldSpan[] {
    const raw = String(text ?? '').split(/\r?\n/);
    const lines = codeLines(raw);
    const spans: FoldSpan[] = [];
    const seen = new Set<string>();
    const add = (from: number, to: number) => {
        if (to <= from) return;              // 一行折不了 ✓
        const key = `${from}:${to}`;
        if (seen.has(key)) return;
        seen.add(key);
        spans.push({ from, to });
    };

    // ① Python 缩进块：`:` 结尾的行 → 到缩进回到 <= 自己之前的最后一行
    for (let i = 0; i < lines.length; i += 1) {
        const line = lines[i];
        if (!line.trim() || !opensBlock(line)) continue;
        const base = indentOf(line);
        let end = -1;
        for (let j = i + 1; j < lines.length; j += 1) {
            if (!lines[j].trim()) continue;          // 空行不算断块 ✓
            if (indentOf(lines[j]) <= base) break;   // 缩进回来 → 块结束
            end = j;
        }
        if (end > i) add(i + 1, end + 1);
    }

    // ② 跨行括号：一行开了没闭合的 ( [ { → 到闭合那一行
    const stack: Array<{ ch: string; line: number }> = [];
    for (let i = 0; i < lines.length; i += 1) {
        const line = lines[i];
        for (let k = 0; k < line.length; k += 1) {
            const ch = line[k];
            if (ch === '(' || ch === '[' || ch === '{') {
                stack.push({ ch, line: i });
                continue;
            }
            if (ch === ')' || ch === ']' || ch === '}') {
                const top = stack.pop();
                if (top && top.line < i) add(top.line + 1, i + 1);
            }
        }
    }

    spans.sort((a, b) => (a.from - b.from) || (b.to - a.to));
    return spans;
}

/** 算嵌套深度：被多少个**更大**的范围包住 + 1 → 1 = 最外层 ✓ */
export function foldDepths(spans: FoldSpan[]): FoldSpanDepth[] {
    const list = Array.isArray(spans) ? spans : [];
    return list.map((item) => {
        let outer = 0;
        for (const other of list) {
            if (other === item) continue;
            if (other.from <= item.from && other.to >= item.to
                && (other.from < item.from || other.to > item.to)) {
                outer += 1;
            }
        }
        return { from: item.from, to: item.to, depth: outer + 1 };
    });
}

/**
 * 「折叠到第 N 层」要折哪些 / 要展开哪些 ✓
 *
 * `level = 0` → 全折（和 `Ctrl+K Ctrl+0` 一致）；
 * `level = N` → **保留前 N 层展开**，`depth > N` 的折掉 ✓
 *
 * 返回的 `unfolds` 很重要：上一次 `Ctrl+K Ctrl+1` 折过之后，再按
 * `Ctrl+K Ctrl+2` 必须把第 2 层的块**展开**（否则看着像「没反应」✗）
 */
export function foldLevelSelection(
    spans: FoldSpan[], level: number,
): { folds: FoldSpan[]; unfolds: FoldSpan[] } {
    const cut = Math.max(0, Math.floor(Number(level) || 0));
    const folds: FoldSpan[] = [];
    const unfolds: FoldSpan[] = [];
    for (const item of foldDepths(spans)) {
        if (item.depth > cut) folds.push({ from: item.from, to: item.to });
        else unfolds.push({ from: item.from, to: item.to });
    }
    return { folds, unfolds };
}
