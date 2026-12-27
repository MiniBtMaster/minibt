import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

/**
 * 模型对话框「高级」里的上下文限制（用户 2026-12-20）✓
 *
 * ★ 新增 `trim`：1 = 自动压缩 / 裁剪（默认）/ 0 = **不裁剪**（保留全部历史）。
 *   以前只有 60% 压缩 / 95% 硬裁，没有关掉的办法 → 超了就把更早的消息删了 ✗
 */
const SRC = readFileSync(
    resolve(__dirname, '../src/desk/pi-models.ts'), 'utf8');

describe('模型对话框 · 高级限制', () => {
    it('limits 里带 trim（默认 1 = 自动）', () => {
        expect(SRC).toContain('trim: Number(limits.trim ?? 1)');
    });

    it('高级下拉里有「上下文裁剪」两档（自动 / 不裁剪）', () => {
        expect(SRC).toContain("pick('trim', '上下文裁剪");
        expect(SRC).toContain('不裁剪（保留全部历史）');
        expect(SRC).toContain('自动（到 90% 压缩，95% 裁剪）');
    });
});
