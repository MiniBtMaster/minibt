/** 画线对象右键菜单语言（设置 → 图表配置 → 画线菜单翻译 ✓） */
import { getAppLanguage } from '../desk/app-language';

export type DrawingMenuLanguage = 'zh' | 'en';

let current: DrawingMenuLanguage = 'zh';

export const DRAWING_MENU_ZH: Record<string, string> = {
    // ContextMenu 主菜单
    lineColor: '线条颜色',
    lineStyle: '线条样式',
    width: '线宽',
    text: '文字',
    labelVisible: '显示标签',
    axisLabelVisible: '坐标轴标签',
    labelBackgroundColor: '标签背景色',
    labelTextColor: '标签文字颜色',
    labelFont: '标签字体',
    // 各画线工具额外颜色项（仓位 / 矩形 / 斐波那契 / 测量 / 通道 / 江恩等）✓
    profitFillColor: '盈利填充颜色',
    lossFillColor: '亏损填充颜色',
    profitLineColor: '盈利线条颜色',
    lossLineColor: '亏损线条颜色',
    textColor: '文字颜色',
    fillColor: '填充颜色',
    backgroundColor: '背景颜色',
    highlightColor: '高亮颜色',
    FrontDrawing: '置顶画线',
    BackDrawing: '置底画线',
    DeleteDrawing: '删除画线',
    SyncDrawing: '开启布局同步',
    StopSyncDrawing: '停止布局同步此画线',
    LockDrawing: '锁定画线',
    UnlockDrawing: '解锁画线',
    LockAllDrawings: '锁定全部画线',
    UnlockAllDrawings: '解锁全部画线',
    DeleteAllDrawings: '删除本格全部画线',
    EditPoint: '编辑锚点坐标…',
    DrawingSettings: '画线设置…',
    CopyDrawingStyle: '复制样式',
    PasteDrawingStyle: '粘贴样式',
    RotateLeft: '旋转 -15°',
    RotateRight: '旋转 +15°',
    ScaleUp: '放大 110%',
    ScaleDown: '缩小 90%',
    GridCopy: '网格复制 2×2',
    // ColorPicker
    Opacity: '透明度',
    // StylePicker
    Solid: '实线',
    Dotted: '点线',
    Dashed: '虚线',
    'Large Dashed': '长虚线',
    'Sparse Dotted': '稀疏点线',
    // camelToTitle 兜底
    'Line Color': '线条颜色',
    'Line Style': '线条样式',
    'Line Width': '线宽',
    'Text': '文字',
    'Label Visible': '显示标签',
    'Axis Label Visible': '坐标轴标签',
    'Label Background Color': '标签背景色',
    'Label Text Color': '标签文字颜色',
    'Label Font': '标签字体',
    'Profit Fill Color': '盈利填充颜色',
    'Loss Fill Color': '亏损填充颜色',
    'Profit Line Color': '盈利线条颜色',
    'Loss Line Color': '亏损线条颜色',
    'Text Color': '文字颜色',
    'Fill Color': '填充颜色',
    'Background Color': '背景颜色',
    'Highlight Color': '高亮颜色',
};

export function normalizeDrawingMenuLanguage(value: unknown): DrawingMenuLanguage {
    const text = String(value ?? '').trim().toLowerCase();
    return text === 'en' || text === 'english' ? 'en' : 'zh';
}

export function setDrawingMenuLanguage(value: unknown): void {
    current = normalizeDrawingMenuLanguage(value);
}

export function getDrawingMenuLanguage(): DrawingMenuLanguage {
    return current;
}

/** key 是内部名 / 英文默认文案；中文模式查表，英文模式用回原版文案 ✓ */
export function drawingMenuText(key: string, fallback?: string): string {
    const original = fallback ?? key;
    // 应用语言为英文时始终输出英文（避免独立「画线菜单翻译」开关残留中文 ✓）
    if (current === 'en' || getAppLanguage() === 'en') return original;
    return DRAWING_MENU_ZH[key] || original;
}
