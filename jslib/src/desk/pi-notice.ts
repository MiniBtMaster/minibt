/**
 * PI 助手「任务完成」全局提醒的文案判定 ✓
 *
 * 用户 2026-12-17 要求：
 *   「请为 PI 助手添加一个全局的右上角完成对话任务的提醒，并不是在 PI 助手
 *    页面，即当前在其它页面中，当 PI 助手完成任务后也能看到这个完成任务的
 *    提醒，这样让用户在进行其它操作或看盘时都可以看到对话完成」
 *
 * 这里只做纯判定（`pi_event` 补丁 → 要不要提醒 / 提醒什么文字），
 *  DOM 卡片在 `app.ts` 的 `showPiNotice()` 里画 ✓
 */
export interface PiTaskNotice {
    /** done / stopped / error */
    event: string;
    /** 会话 id（点卡片直接跳过去 ✓） */
    sessionId: string;
    /** 卡片标题：「PI 助手 · 任务已完成」 */
    title: string;
    /** 卡片刻度 / 副标题（有 note 就显示 note） */
    text: string;
    /** 出错（橙色边框） */
    failed: boolean;
    /** 被用户中途停止 */
    cancelled: boolean;
}

/**
 * `pi_event` 补丁 → 提醒内容；不是「任务结束」事件 → `null` ✓
 *
 * * `done`（`cancelled: true` = 用户按了停止）/ `stopped` → 完成或已停止；
 * * `error` → 出错了（同样要提醒，别让用户白等）；
 * * 其它（delta / thinking / tool / usage / start …）→ 不提醒。
 */
export function piTaskNotice(
        patch: Record<string, unknown> | null | undefined): PiTaskNotice | null {
    if (!patch || typeof patch !== 'object') return null;
    if (String(patch.type || 'pi_event') !== 'pi_event') return null;
    const event = String(patch.event || '');
    const sessionId = String(patch.id || '');
    const note = String(patch.note || '').trim();
    if (event === 'done') {
        const cancelled = patch.cancelled === true;
        return {
            event, sessionId, cancelled, failed: false,
            title: cancelled ? 'PI 助手 · 已停止' : 'PI 助手 · 任务已完成',
            text: cancelled ? (note || '本轮已停止') : (note || '点这里查看结果'),
        };
    }
    if (event === 'stopped') {
        return {
            event, sessionId, cancelled: true, failed: false,
            title: 'PI 助手 · 已停止',
            text: note || '本轮已停止',
        };
    }
    if (event === 'error') {
        return {
            event, sessionId, cancelled: false, failed: true,
            title: 'PI 助手 · 出错了',
            text: String(patch.error || note || '出错了，点这里看看'),
        };
    }
    return null;
}
