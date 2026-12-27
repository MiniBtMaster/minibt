/**
 * PI 助手设置（设置 → PI 助手）✓
 *
 * 集中限制聊天记录 / 渲染 / 工具输出 / 输入框尺寸，避免长任务时卡顿或
 * 内存持续增长；所有值都有安全范围，后端 `user_prefs.SETTING_KEYS` 持久化。
 */
export interface PiAssistantSettings {
    /** 界面最多渲染多少条消息（只影响页面显示，不影响大模型上下文） */
    maxUiMessages: number;
    /** 界面超过上限时裁剪到多少条（只影响页面显示） */
    pruneUiMessages: number;
    /** 流式合并刷新间隔（ms） */
    streamPaintMs: number;
    /** 输入框最大高度（px） */
    inputMaxHeight: number;
    /** 对话 / 输入框字号（px） */
    fontSize: number;
    /** 工具参数最多显示 / 传递字符数 */
    toolArgsMaxChars: number;
    /** 工具结果最多显示字符数（后端事件也按此截断） */
    toolResultMaxChars: number;
    /** 思考内容最多显示字符数 */
    thinkingMaxChars: number;
    /** 每个会话输入框 ↑↓ 历史最多保存多少条（默认 10） */
    historyLimit: number;
    /** 是否压缩图片（默认开）；关闭时所有图片直接内联发送 */
    imageCompress: boolean;
    /** 图片压缩阈值（字节，默认 1MB）；超过这个大小才压缩 */
    imageCompressSize: number;
}

export const PI_ASSISTANT_DEFAULTS: PiAssistantSettings = {
    maxUiMessages: 600,
    pruneUiMessages: 400,
    streamPaintMs: 80,
    inputMaxHeight: 600,
    fontSize: 12.5,
    toolArgsMaxChars: 12000,
    toolResultMaxChars: 200000,
    thinkingMaxChars: 20000,
    historyLimit: 10,
    imageCompress: true,
    imageCompressSize: 1024 * 1024,
};

export const PI_ASSISTANT_SETTING_KEYS = [
    'pi_max_ui_messages',
    'pi_prune_ui_messages',
    'pi_stream_paint_ms',
    'pi_input_max_height',
    'pi_chat_font_size',
    'pi_tool_args_max_chars',
    'pi_tool_result_max_chars',
    'pi_thinking_max_chars',
    'pi_input_history_limit',
    'pi_image_compress',
    'pi_image_compress_size',
] as const;

function intValue(raw: unknown, fallback: number, min: number, max: number):
number {
    const number = Number(raw);
    if (!Number.isFinite(number)) return fallback;
    return Math.max(min, Math.min(max, Math.round(number)));
}

function numValue(raw: unknown, fallback: number, min: number, max: number):
number {
    const number = Number(raw);
    if (!Number.isFinite(number)) return fallback;
    return Math.max(min, Math.min(max, number));
}

/**
 * 归一化设置：兼容 snake_case（后端 settings）与 camelCase（PiChat 内部）✓
 */
export function normalizePiAssistantSettings(
        values?: Record<string, unknown> | PiAssistantSettings | null):
PiAssistantSettings {
    const v = (values || {}) as Record<string, unknown>;
    const pick = (snake: string, camel: string): unknown => (
        v[snake] !== undefined ? v[snake] : v[camel]);
    const maxUiMessages = intValue(
        pick('pi_max_ui_messages', 'maxUiMessages'),
        PI_ASSISTANT_DEFAULTS.maxUiMessages, 50, 5000);
    const pruneDefault = Math.min(
        PI_ASSISTANT_DEFAULTS.pruneUiMessages, maxUiMessages - 1);
    const pruneUiMessages = intValue(
        pick('pi_prune_ui_messages', 'pruneUiMessages'),
        pruneDefault, 20, Math.max(20, maxUiMessages - 1));
    return {
        maxUiMessages,
        pruneUiMessages: Math.min(pruneUiMessages, maxUiMessages - 1),
        streamPaintMs: intValue(
            pick('pi_stream_paint_ms', 'streamPaintMs'),
            PI_ASSISTANT_DEFAULTS.streamPaintMs, 30, 1000),
        inputMaxHeight: intValue(
            pick('pi_input_max_height', 'inputMaxHeight'),
            PI_ASSISTANT_DEFAULTS.inputMaxHeight, 160, 1200),
        fontSize: numValue(
            pick('pi_chat_font_size', 'fontSize'),
            PI_ASSISTANT_DEFAULTS.fontSize, 10, 24),
        toolArgsMaxChars: intValue(
            pick('pi_tool_args_max_chars', 'toolArgsMaxChars'),
            PI_ASSISTANT_DEFAULTS.toolArgsMaxChars, 1000, 200000),
        toolResultMaxChars: intValue(
            pick('pi_tool_result_max_chars', 'toolResultMaxChars'),
            PI_ASSISTANT_DEFAULTS.toolResultMaxChars, 5000, 1000000),
        thinkingMaxChars: intValue(
            pick('pi_thinking_max_chars', 'thinkingMaxChars'),
            PI_ASSISTANT_DEFAULTS.thinkingMaxChars, 1000, 200000),
        historyLimit: intValue(
            pick('pi_input_history_limit', 'historyLimit'),
            PI_ASSISTANT_DEFAULTS.historyLimit, 1, 100),
        imageCompress: (() => {
            const raw = pick('pi_image_compress', 'imageCompress');
            if (raw === undefined || raw === null || raw === '') return true;
            return !(raw === false || raw === 0 || raw === '0'
                || String(raw).toLowerCase() === 'false');
        })(),
        imageCompressSize: intValue(
            pick('pi_image_compress_size', 'imageCompressSize'),
            PI_ASSISTANT_DEFAULTS.imageCompressSize,
            100 * 1024, 30 * 1024 * 1024),
    };
}

/** 归一化一个会话的输入历史（只保留非空字符串 + 最新 limit 条）✓ */
export function normalizeInputHistory(items: unknown, limit = 10):
string[] {
    const max = Math.max(1, Math.min(1000, Math.round(Number(limit) || 10)));
    if (!Array.isArray(items)) return [];
    const rows = items
        .filter((item): item is string => typeof item === 'string'
            && !!item.trim())
        .map((item) => item);
    return rows.slice(-max);
}
