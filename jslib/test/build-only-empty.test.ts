// `scripts/build.mjs`：`BUILD_ONLY` 为空时**必须**构建全部入口（2026-12-26 修）
//
// 以前 `''.split(',')` = `['']` → `Number('')` = 0 → `only = [0]` →
// `npm run build` 实际只建第 0 个入口（日志「1/53 个入口」）✗
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const SCRIPT = readFileSync(
    resolve(process.cwd(), 'scripts', 'build.mjs'), 'utf8');

/** 复刻 build.mjs 里的解析逻辑（同样是 Filter → Map → Filter 三连） */
function parseOnly(raw: string | undefined, total: number): number[] {
    return String(raw || '')
        .split(',').map((item) => item.trim())
        .filter((item) => item !== '')
        .map((item) => Number(item))
        .filter((item) => Number.isInteger(item) && item >= 0
            && item < total);
}

describe('build.mjs · BUILD_ONLY 解析', () => {
    it('空 / 未设置 → 空数组（= 全量构建 ✓）', () => {
        expect(parseOnly('', 53)).toEqual([]);
        expect(parseOnly(undefined, 53)).toEqual([]);
        expect(parseOnly('   ', 53)).toEqual([]);
    });

    it('显式列表照旧生效（含空格 / 越界过滤）', () => {
        expect(parseOnly('0,6,47', 53)).toEqual([0, 6, 47]);
        expect(parseOnly(' 2 , 5 ', 53)).toEqual([2, 5]);
        expect(parseOnly('99', 53)).toEqual([]);          // 越界 → 丢掉
        expect(parseOnly('abc', 53)).toEqual([]);         // 非数字 → 丢掉
    });

    it('build.mjs 里确实是「先滤空串再转数字」的顺序', () => {
        expect(SCRIPT).toContain(".filter((item) => item !== '')");
        const at = (needle: string) => SCRIPT.indexOf(needle);
        expect(at(".filter((item) => item !== '')"))
            .toBeLessThan(at('.map((item) => Number(item))'));
    });

    it('没有 BUILD_ONLY 时队列长度 = 入口总数（不是 1）', () => {
        const total = 53;
        const queue = (raw?: string) => {
            const only = parseOnly(raw, total);
            return only.length ? only : Array.from({ length: total },
                (_, i) => i);
        };
        expect(queue('').length).toBe(total);
        expect(queue('0').length).toBe(1);
    });
});
