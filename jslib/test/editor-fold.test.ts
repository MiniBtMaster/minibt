/**
 * 折叠快捷键的离线兜底（`src/desk/editor-fold.ts`）✓
 *
 * 这里用**真的 CodeMirror 状态**（`@codemirror/state` + `@codemirror/language`，
 * 不需要 DOM）验证：LSP 没给 foldingRange 时，`Ctrl+K Ctrl+0 / J / 1 / 2`
 * 依然能折 / 能展 ✓
 */
import { describe, expect, it } from 'vitest';
import { EditorState } from '@codemirror/state';
import {
    codeFolding, foldService, foldable, foldEffect, unfoldEffect,
    foldedRanges,
} from '@codemirror/language';
import {
    fallbackFoldSpans, foldDepths, foldLevelSelection,
} from '../src/desk/editor-fold';

const SAMPLE = [
    'def f(a):',            // 1
    '    if a:',            // 2
    '        x = {',       // 3
    "            'k': 1,", // 4
    '        }',           // 5
    '        return x',    // 6
    '    return 0',        // 7
    '',                     // 8
    'y = 2',                // 9
].join('\n');

/** 和 `editor-bundle.ts` 里的 foldProvider 一模一样的算法 ✓ */
function serviceFor(spans: Array<{ from: number; to: number }>) {
    const map = new Map<number, number>();
    for (const span of spans) {
        if (!map.has(span.from - 1)) map.set(span.from - 1, span.to - 1);
    }
    return (state: EditorState, lineStart: number, lineEnd: number) => {
        const line = state.doc.lineAt(lineStart).number - 1;
        const end = map.get(line);
        if (end === undefined) return null;
        const target = state.doc.line(Math.min(end + 1, state.doc.lines));
        return { from: lineEnd, to: target.to };
    };
}

function folded(text: string) {
    const spans = fallbackFoldSpans(text);
    const state = EditorState.create({
        doc: text,
        extensions: [codeFolding(), foldService.of(serviceFor(spans))],
    });
    return { spans, state };
}

describe('fallbackFoldSpans — 不靠 LSP 也能折', () => {
    it('Python 缩进块（def / if）+ 跨行 dict 都能折', () => {
        const spans = fallbackFoldSpans(SAMPLE);
        const has = (from: number, to: number) =>
            spans.some((s) => s.from === from && s.to === to);
        expect(has(1, 7)).toBe(true);     // def f(a): → 到 return 0
        expect(has(2, 6)).toBe(true);     // if a: → 到 return x
        expect(has(3, 5)).toBe(true);     // x = { … }
        expect(has(9, 9)).toBe(false);    // 一行折不了 ✓
    });

    it('字符串 / 注释 / 文档字符串里的括号不算折叠', () => {
        const text = [
            'MSG = """',        // 1
            'def fake():',      // 2（在文档字符串里 → 不该折）
            '    pass',         // 3
            '"""',              // 4
            "s = '('",          // 5
            '# if x:',          // 6
            'z = 1',            // 7
        ].join('\n');
        expect(fallbackFoldSpans(text)).toEqual([]);
    });

    it('块中间有空行也不会被切断 ✓', () => {
        const text = ['class A:', '    def f(self):', '        pass', '',
            '    def g(self):', '        pass'].join('\n');
        const spans = fallbackFoldSpans(text);
        expect(spans.some((s) => s.from === 1 && s.to === 6)).toBe(true);
        expect(spans.some((s) => s.from === 2 && s.to === 3)).toBe(true);
        expect(spans.some((s) => s.from === 5 && s.to === 6)).toBe(true);
    });
});

describe('foldDepths / foldLevelSelection — 折叠到第 N 层', () => {
    it('深度：最外层 = 1，被包住的 +1 ✓', () => {
        const spans = [{ from: 1, to: 7 }, { from: 2, to: 6 }, { from: 3, to: 5 }];
        expect(foldDepths(spans).map((s) => s.depth)).toEqual([1, 2, 3]);
    });

    it('level 0 = 全折；level 1 = 只折内部；level 2 = 只折第 3 层', () => {
        const spans = [{ from: 1, to: 7 }, { from: 2, to: 6 }, { from: 3, to: 5 }];
        const l0 = foldLevelSelection(spans, 0);
        expect(l0.folds.map((s) => s.from)).toEqual([1, 2, 3]);
        expect(l0.unfolds).toEqual([]);

        const l1 = foldLevelSelection(spans, 1);
        expect(l1.folds.map((s) => s.from)).toEqual([2, 3]);
        expect(l1.unfolds.map((s) => s.from)).toEqual([1]);

        const l2 = foldLevelSelection(spans, 2);
        expect(l2.folds.map((s) => s.from)).toEqual([3]);
        expect(l2.unfolds.map((s) => s.from)).toEqual([1, 2]);
    });
});

describe('CodeMirror 真状态：Ctrl+K Ctrl+1 / 2 / 0', () => {
    const apply = (state: EditorState, level: number) => {
        const spans = fallbackFoldSpans(state.doc.toString());
        const lines: Array<{ from: number; to: number }> = [];
        const seen = new Set<string>();
        for (let n = 1; n <= state.doc.lines; n += 1) {
            const line = state.doc.line(n);
            const range = foldable(state, line.from, line.to);
            if (!range || range.to <= range.from) continue;
            const key = `${range.from}:${range.to}`;
            if (seen.has(key)) continue;
            seen.add(key);
            if (state.doc.lineAt(range.from).number !== n) continue;
            lines.push({ from: range.from, to: range.to });
        }
        expect(lines.length).toBeGreaterThan(0);
        expect(lines.length).toBe(spans.length);
        const picked = foldLevelSelection(lines, level);
        return state.update({
            effects: [
                ...picked.unfolds.map((s) => unfoldEffect.of(s)),
                ...picked.folds.map((s) => foldEffect.of(s)),
            ],
        }).state;
    };
    const rangesOf = (state: EditorState) => {
        const out: Array<[number, number]> = [];
        foldedRanges(state).between(0, state.doc.length,
            (from, to) => { out.push([from, to]); });
        return out;
    };

    it('Ctrl+K Ctrl+1：只把内层折掉（最外层仍展开）✓', () => {
        const { state } = folded(SAMPLE);
        const next = apply(state, 1);
        const ranges = rangesOf(next);
        expect(ranges.length).toBe(2);          // if 块 + dict 块
        expect(ranges.some(([from]) =>
            from === state.doc.line(2).to)).toBe(true);
    });

    it('Ctrl+K Ctrl+2：第 1 层的折过之后能**展开**回来 ✓', () => {
        const { state } = folded(SAMPLE);
        const first = apply(apply(state, 0), 1);   // 先全折 → 再折到第 1 层
        const second = apply(first, 2);            // 再按 Ctrl+K Ctrl+2
        expect(rangesOf(second).length).toBe(1);   // 只剩 dict 那一块
    });

    it('Ctrl+K Ctrl+J（level 99）：全部展开 ✓', () => {
        const { state } = folded(SAMPLE);
        const all = apply(apply(state, 0), 0);
        expect(rangesOf(all).length).toBe(3);
        expect(rangesOf(apply(all, 99)).length).toBe(0);
    });
});
