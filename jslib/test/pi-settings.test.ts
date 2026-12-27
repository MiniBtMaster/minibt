import { describe, expect, it } from 'vitest';

import {
    PI_ASSISTANT_DEFAULTS, normalizeInputHistory,
    normalizePiAssistantSettings,
} from '../src/desk/pi-settings';

describe('PiAssistantSettings', () => {
    it('uses defaults open / save', () => {
        const s = normalizePiAssistantSettings({});
        expect(s.maxUiMessages).toBe(600);
        expect(s.pruneUiMessages).toBe(400);
        expect(s.streamPaintMs).toBe(80);
        expect(s.inputMaxHeight).toBe(600);
        expect(s.fontSize).toBe(12.5);
        expect(s.toolArgsMaxChars).toBe(12000);
        expect(s.toolResultMaxChars).toBe(200000);
        expect(s.thinkingMaxChars).toBe(20000);
        expect(s.historyLimit).toBe(10);
        expect(s.imageCompress).toBe(true);
        expect(s.imageCompressSize).toBe(1024 * 1024);
        expect(s.maxUiMessages).toBe(PI_ASSISTANT_DEFAULTS.maxUiMessages);
    });

    it('reads snake_case backend settings and clamps ranges', () => {
        const s = normalizePiAssistantSettings({
            pi_max_ui_messages: '200',
            pi_prune_ui_messages: '999',
            pi_stream_paint_ms: '5',
            pi_input_max_height: '9999',
            pi_chat_font_size: '99',
            pi_tool_args_max_chars: '1',
            pi_tool_result_max_chars: '99999999',
            pi_thinking_max_chars: '1',
            pi_input_history_limit: '999',
            pi_image_compress: 'false',
            pi_image_compress_size: '999999999',
        });
        expect(s.maxUiMessages).toBe(200);
        expect(s.pruneUiMessages).toBe(199);       // 必须小于 max
        expect(s.streamPaintMs).toBe(30);
        expect(s.inputMaxHeight).toBe(1200);
        expect(s.fontSize).toBe(24);
        expect(s.toolArgsMaxChars).toBe(1000);
        expect(s.toolResultMaxChars).toBe(1000000);
        expect(s.thinkingMaxChars).toBe(1000);
        expect(s.historyLimit).toBe(100);
        expect(s.imageCompress).toBe(false);
        expect(s.imageCompressSize).toBe(30 * 1024 * 1024);
    });

    it('accepts camelCase runtime settings', () => {
        const s = normalizePiAssistantSettings({
            maxUiMessages: 1000,
            pruneUiMessages: 600,
            streamPaintMs: 200,
            inputMaxHeight: 400,
            fontSize: 14,
            toolArgsMaxChars: 8000,
            toolResultMaxChars: 50000,
            thinkingMaxChars: 10000,
            historyLimit: 25,
            imageCompress: false,
            imageCompressSize: 2 * 1024 * 1024,
        });
        expect(s.maxUiMessages).toBe(1000);
        expect(s.pruneUiMessages).toBe(600);
        expect(s.streamPaintMs).toBe(200);
        expect(s.fontSize).toBe(14);
        expect(s.historyLimit).toBe(25);
        expect(s.imageCompress).toBe(false);
        expect(s.imageCompressSize).toBe(2 * 1024 * 1024);
    });

    it('normalizes per-session input history to the latest N non-empty items', () => {
        expect(normalizeInputHistory(
            ['问题1', '', '  ', '问题2', '问题3'], 2)).toEqual(['问题2', '问题3']);
        expect(normalizeInputHistory('bad', 10)).toEqual([]);
        expect(normalizeInputHistory(['a', 'b', 'c'], 1)).toEqual(['c']);
    });
});
