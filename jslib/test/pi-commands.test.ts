import { describe, expect, it } from 'vitest';
import {
    CONTEXT_WARN_PERCENT, LIVE_PAINT_MS, MAX_COMPOSER_HEIGHT, PI_COMMANDS,
    SLASH_KIND_LABEL,
} from '../src/desk/pi-chat';

describe('PI 输入框 / 命令（用户 2026-11 要求）', () => {
    it('输入框最高 600px、提醒阈值 95%', () => {
        expect(MAX_COMPOSER_HEIGHT).toBe(600);
        expect(CONTEXT_WARN_PERCENT).toBe(95);
    });

    it('`/` 命令表：本地动作 + 展开成提示词的都齐全', () => {
        const names = PI_COMMANDS.map((item) => item.name);
        for (const name of ['help', 'compress', 'model', 'skills', 'new',
                            'stop', 'init', 'review', 'explain', 'test']) {
            expect(names).toContain(name);
        }
        // 本地动作要带 action；prompt 类要带可发送的文字 ✓
        for (const item of PI_COMMANDS) {
            if (item.kind === 'local') expect(item.action).toBeTruthy();
            else expect(String(item.text || '').length).toBeGreaterThan(10);
        }
        // `/compress` 走本地动作（后端 `pi_compress` 命令）
        const compress = PI_COMMANDS.find((item) => item.name === 'compress');
        expect(compress?.action).toBe('compress');
        // 名字不能重复（否则点了会歧义 ✗）
        expect(new Set(names).size).toBe(names.length);
    });

    it('本地命令（不跟模型交互）与提示词（发给模型）**分成两类**', () => {
        // 两类都要有标签 + 分组标题（悬浮窗据此分组显示 ✓）
        expect(SLASH_KIND_LABEL.local.tag).toBe('本地');
        expect(SLASH_KIND_LABEL.prompt.tag).toBe('发送');
        expect(SLASH_KIND_LABEL.local.title).toContain('不发给模型');
        expect(SLASH_KIND_LABEL.prompt.title).toContain('发给模型');
        // 不跟模型交互的必须是 local（不花钱、不占上下文）✓
        const localNames = PI_COMMANDS.filter((item) => item.kind === 'local')
            .map((item) => item.name);
        for (const name of ['help', 'compress', 'model', 'skills', 'new',
                            'stop']) {
            expect(localNames).toContain(name);
        }
        // 提示词类不能是 local（它们会真发给模型 ✓）
        const promptNames = PI_COMMANDS.filter((item) => item.kind === 'prompt')
            .map((item) => item.name);
        expect(promptNames.length).toBeGreaterThan(0);
        expect(promptNames).not.toContain('help');
    });

    it('流式渲染要节流（用户 2026-11：执行命令时整个界面卡死）', () => {
        // delta 不再每个都重画整轮 —— 80ms 一次，且结构没变时只改正文 ✓
        expect(LIVE_PAINT_MS).toBeGreaterThanOrEqual(50);
        expect(LIVE_PAINT_MS).toBeLessThanOrEqual(200);
    });
});
