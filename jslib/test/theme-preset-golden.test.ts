/**
 * 5 套内置预设的**黄金基线**（用户 2026-12-26）✓
 *
 * 主题派生这套东西的前提是：**不设覆盖时，5 套预设必须一像素都不变**
 * （`themeTokens(id)` 直返内置色板、`themeCssVars(id)` 恰好 14 个变量）。
 * 这里把那一刻的取值钉死，以后谁改色板 / 改 `themeCssVars` 都会立刻暴露 ✓
 *
 * 重新生成基线（确实要改预设色板时）：
 *     WRITE_THEME_GOLDEN=1 npx vitest run test/theme-preset-golden.test.ts
 * （Windows PowerShell：`$env:WRITE_THEME_GOLDEN='1'; npx vitest run …`）
 */
import { describe, expect, it } from 'vitest';
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { setThemeOverrideState, themeCssVars, themeTokens } from '../src/desk/theme';

const HERE = dirname(fileURLToPath(import.meta.url));
const GOLDEN = join(HERE, 'theme-preset.golden.json');
const IDS = ['graphite', 'dark', 'light', 'nord', 'solarized-light'];

function snapshot(): Record<string, { vars: Record<string, string>;
    tokens: unknown }> {
    const out: Record<string, { vars: Record<string, string>;
        tokens: unknown }> = {};
    for (const id of IDS) {
        out[id] = { vars: themeCssVars(id), tokens: themeTokens(id) };
    }
    return out;
}

describe('内置预设：黄金基线（不设覆盖 = 逐字节不变）✓', () => {
    it('5 套预设的 CSS 变量与色板 == 基线', () => {
        setThemeOverrideState({ contrast: 50, background: null, accent: null,
            polarity: '' });
        const current = snapshot();
        if (process.env.WRITE_THEME_GOLDEN) {
            writeFileSync(GOLDEN,
                JSON.stringify(current, null, 1), 'utf-8');
            return;
        }
        const golden = JSON.parse(readFileSync(GOLDEN, 'utf-8'));
        for (const id of IDS) {
            expect(current[id].vars, `${id} CSS 变量变了`)
                .toEqual(golden[id].vars);
            expect(current[id].tokens, `${id} 色板 token 变了`)
                .toEqual(golden[id].tokens);
        }
    });

    it('CSS 变量恒为 14 个（多一个都会改到既有样式）', () => {
        setThemeOverrideState({ contrast: 50, background: null, accent: null,
            polarity: '' });
        for (const id of IDS) {
            expect(Object.keys(themeCssVars(id)).length).toBe(14);
        }
    });

    it('覆盖生效时才会多出额外变量（预设本身不受影响）', () => {
        const before = themeCssVars('graphite');
        setThemeOverrideState({ contrast: 50, background: '#F7F4EE',
            accent: null, polarity: 'light' });
        const after = themeCssVars('graphite');
        expect(Object.keys(after).length).toBeGreaterThan(14);
        // 回到默认 → 又只剩 14 个，且和基线一致 ✓
        setThemeOverrideState({ contrast: 50, background: null, accent: null,
            polarity: '' });
        expect(themeCssVars('graphite')).toEqual(before);
    });
});
