/**
 * Desk 工具栏图标 —— 单色 SVG（`currentColor`）✓
 *
 * 以前用 emoji（🗑 🧹 ✏️ 📷 🔔）：**颜色由系统字体决定，不跟主题**，
 * 浅色主题下又淡又花（用户反馈“图标描边比较淡”✗）。
 * 现在和 miniqt 一样用**线条图标**，颜色跟着工具栏文字色走 → 深浅主题都对 ✓
 */

const wrap = (body: string, size = 14): string => `<svg width="${size}"
    height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"
    aria-hidden="true">${body}</svg>`;

/** 🗑 删除指标 */
export const ICON_TRASH = wrap(
    '<path d="M3 6h18"/><path d="M8 6V4h8v2"/>'
    + '<path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6M14 11v6"/>');

/** ⤵ 把会话摘要合并到当前会话（pi-agent-web 的 merge 图标 ✓） */
export const ICON_MERGE = wrap(
    '<path d="M4 7h7a3 3 0 0 1 3 3v7"/>'
    + '<path d="M14 17l-3-3M14 17l3-3"/>'
    + '<path d="M4 12h4"/><path d="M4 17h4"/>');

/** 🧹 清除画线（橡皮擦） */
export const ICON_ERASER = wrap(
    '<path d="M7 21h10"/><path d="M5 15l6-6a2 2 0 0 1 2.8 0l3.2 3.2a2 2 0 0 1 0 2.8'
    + 'L14 18H9l-4-4z"/>');

/** 🔍 全局搜索（顶栏；圆形镜片 + 手柄，方框里视觉居中 ✓） */
export const ICON_SEARCH = wrap(
    '<circle cx="11" cy="11" r="6.4"/><path d="M15.7 15.7 20 20"/>');

/** ⌘ 全局命令面板（顶栏） */
export const ICON_COMMAND = wrap(
    '<path d="M9 6V6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3z"/>');

/** 🗒 运行日志（顶栏：带行文的文档 ✓） */
export const ICON_LOG = wrap(
    '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>'
    + '<path d="M9 12h6M9 16h4"/>');

/** 🌐 官网（顶栏：地球经纬网 ✓） */
export const ICON_GLOBE = wrap(
    '<circle cx="12" cy="12" r="8.6"/><path d="M3.4 12h17.2"/>'
    + '<path d="M12 3.4c2.6 2.4 2.6 14.8 0 17.2"/>'
    + '<path d="M12 3.4c-2.6 2.4-2.6 14.8 0 17.2"/>');

/** ⚙ 设置（顶栏：齿轮 ✓） */
export const ICON_GEAR = wrap(
    '<circle cx="12" cy="12" r="3.1"/>'
    + '<path d="M12 3.2v2.4M12 18.4v2.4M4.8 7.8l2 1.2M17.2 15l2 1.2'
    + 'M4.8 16.2l2-1.2M17.2 9l2-1.2"/>');

/** ◐ 切换主题（顶栏：左半实心圆 ✓） */
export const ICON_THEME = `<svg width="14" height="14" viewBox="0 0 24 24"
    aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7"
    stroke-linejoin="round"><circle cx="12" cy="12" r="8.4"/>
    <path d="M12 3.6a8.4 8.4 0 0 1 0 16.8z" fill="currentColor"
    stroke="none"/></svg>`;

/** ⬇ 下载绿色版（顶栏下载按钮；系统浏览器下载 GitHub Release ✓） */
export const ICON_DOWNLOAD = wrap(
    '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 20h14"/>');

/** 💬 微信（顶栏交流群按钮；两个对话气泡的经典轮廓 ✓） */
export const ICON_WECHAT = `<svg width="14" height="14" viewBox="0 0 24 24"
    aria-hidden="true" fill="currentColor">
    <path d="M9.3 3C5.3 3 2 5.7 2 9c0 1.9 1.1 3.6 2.8 4.7l-.7 2.1 2.4-1.2c.6.2 1.3.3 2 .4-.2-.5-.3-1-.3-1.6
        0-3 2.9-5.4 6.5-5.4.4 0 .8 0 1.2.1C15.3 5.1 12.6 3 9.3 3Zm-2.6 3.2a.95.95 0 1 1 0 1.9.95.95 0 0 1
        0-1.9Zm5.2 0a.95.95 0 1 1 0 1.9.95.95 0 0 1 0-1.9Z"/>
    <path d="M22 13.2c0-2.7-2.7-4.9-5.9-4.9s-5.9 2.2-5.9 4.9 2.7 4.9 5.9 4.9c.6 0 1.2-.1 1.7-.2l2 1-.6-1.8
        c1.7-.9 2.8-2.3 2.8-3.9Zm-7.8-1.5a.85.85 0 1 1 0 1.7.85.85 0 0 1 0-1.7Zm4.2 0a.85.85 0 1 1 0
        1.7.85.85 0 0 1 0-1.7Z"/>
</svg>`;

/** 〈/〉源码（指标和策略页工具栏「查看原始码」✓） */
export const ICON_CODE = wrap(
    '<path d="M9 7 4 12l5 5"/><path d="m15 7 5 5-5 5"/>');

/** ✏️ 画线工具 */
export const ICON_PENCIL = wrap(
    '<path d="M4 20h4L20 8a2.8 2.8 0 0 0-4-4L4 16v4z"/>'
    + '<path d="M14 6l4 4"/>');

/** ⊕ 比较商品（圆圈加号） */
export const ICON_COMPARE = wrap(
    '<circle cx="12" cy="12" r="8.5"/><path d="M12 8v8M8 12h8"/>');

/** 🔗 联动（多图时间轴 / 十字线同步） */
export const ICON_LINK = wrap(
    '<path d="M10 13a5 5 0 0 0 7.1 0l2-2a5 5 0 0 0-7.1-7.1l-1.1 1.1"/>'
    + '<path d="M14 11a5 5 0 0 0-7.1 0l-2 2A5 5 0 0 0 12 20.1l1.1-1.1"/>');

/** 买卖盘：交易票据 + 一买一卖方向箭头 ✓ */
export const ICON_ORDER_BOOK = wrap(
    '<rect x="3" y="4" width="18" height="16" rx="2.5"/>'
    + '<path d="M8.5 9.5 11 7l2.5 2.5"/><path d="M11 7v6"/>'
    + '<path d="m15.5 14.5-2.5 2.5-2.5-2.5"/><path d="M13 17v-6"/>');

/** ▣ 交易 / 编辑器（底部面板） */
export const ICON_PANEL = wrap(
    '<rect x="3" y="5" width="18" height="14" rx="2"/>'
    + '<path d="M3 14h18"/><path d="M7 9h4M7 17h5"/>');

/** 二级报价：左右对称的深度阶梯 ✓ */
export const ICON_DEPTH = wrap(
    '<path d="M12 3v18"/>'
    + '<path d="M3 6h6M3 10h4M3 14h7M3 18h5"/>'
    + '<path d="M21 6h-6M21 10h-4M21 14h-7M21 18h-5"/>');

/** 📷 截图 */
export const ICON_CAMERA = wrap(
    '<path d="M4 8h3l1.5-2h7L17 8h3v11H4z"/>'
    + '<circle cx="12" cy="13" r="3.2"/>');

/** 🔔 价格预警 */
export const ICON_BELL = wrap(
    '<path d="M18 15V10a6 6 0 1 0-12 0v5l-1.6 2.4h15.2L18 15z"/>'
    + '<path d="M10 19a2 2 0 0 0 4 0"/>');

/** ↻ 刷新（编辑器工具栏） */
export const ICON_REFRESH = `<svg width="14" height="14" viewBox="0 0 16 16"
    aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round">
    <path d="M13.5 8a5.5 5.5 0 1 1-1.9-4.16"/>
    <path d="M13.6 1.9v3.2h-3.2"/></svg>`;

/** ⧉ 复制（复制全部代码，不是相机 ✓） */
export const ICON_COPY = `<svg width="14" height="14" viewBox="0 0 16 16"
    aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round">
    <rect x="5.2" y="5.2" width="8.6" height="8.6" rx="1.4"/>
    <path d="M10.8 5.2V3.6A1.4 1.4 0 0 0 9.4 2.2H3.6A1.4 1.4 0 0 0 2.2 3.6v5.8"
    /><path d="M2.2 9.4v0"/></svg>`;

/** ↦ 前进一根（回放工具条） */
export const ICON_STEP = `<svg width="14" height="14" viewBox="0 0 16 16"
    aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6"
    stroke-linecap="round" stroke-linejoin="round">
    <path d="M2 8h9"/><path d="M8 4.5 L11.5 8 L8 11.5"/></svg>`;

/** ↶ 撤销（TradingView 回放右侧：当前页面内容上一步） */
export const ICON_UNDO = `<svg width="14" height="14" viewBox="0 0 16 16"
    aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6"
    stroke-linecap="round" stroke-linejoin="round">
    <path d="M5.5 4.5 2.5 7.5l3 3"/><path d="M2.8 7.5h6.1a4.1 4.1 0 0 1 0 8.2H7"/>
    </svg>`;

/** ↷ 重做 */
export const ICON_REDO = `<svg width="14" height="14" viewBox="0 0 16 16"
    aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6"
    stroke-linecap="round" stroke-linejoin="round">
    <path d="m10.5 4.5 3 3-3 3"/><path d="M13.2 7.5H7.1a4.1 4.1 0 0 0 0 8.2H9"/>
    </svg>`;

/** ⏮ 回放（miniqt 的 rewind：两个向左三角） */
export const ICON_REWIND = `<svg width="14" height="14" viewBox="0 0 16 16"
    aria-hidden="true"><g fill="currentColor" stroke="none">
    <path d="M1.5 3 L1.5 13 L7.5 8 Z"/><path d="M8 3 L8 13 L14 8 Z"/>
    </g></svg>`;


/** ▶ 播放（回放工具条，实心） */
export const ICON_PLAY = `<svg width="14" height="14" viewBox="0 0 16 16"
    aria-hidden="true"><path d="M4 2.5 L13 8 L4 13.5 Z"
    fill="currentColor" stroke="none"/></svg>`;

/** ⏸ 暂停（回放工具条，实心） */
export const ICON_PAUSE = `<svg width="14" height="14" viewBox="0 0 16 16"
    aria-hidden="true"><g fill="currentColor" stroke="none">
    <rect x="3.5" y="2.5" width="3.5" height="11" rx=".6"/>
    <rect x="9" y="2.5" width="3.5" height="11" rx=".6"/>
    </g></svg>`;

/** ✂ 剪切（右键菜单） */
export const ICON_CUT = `<svg width="14" height="14" viewBox="0 0 16 16"
    aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4"
    stroke-linecap="round" stroke-linejoin="round">
    <circle cx="4.2" cy="12" r="1.9"/><circle cx="11.8" cy="12" r="1.9"/>
    <path d="M5.5 10.6 12 2.2"/><path d="M10.5 10.6 4 2.2"/></svg>`;

/** 📋 粘贴（右键菜单） */
export const ICON_PASTE = `<svg width="14" height="14" viewBox="0 0 16 16"
    aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4"
    stroke-linecap="round" stroke-linejoin="round">
    <rect x="3.2" y="3.4" width="9.6" height="10.6" rx="1.6"/>
    <path d="M6 3.4V2.6h4v.8"/><path d="M5.8 7.6h4.4M5.8 10.4h4.4"/></svg>`;
