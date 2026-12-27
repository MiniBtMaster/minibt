/**
 * desk 多图布局的**规格表**（纯数据 / 纯函数，不碰 DOM ✓）
 *
 * 单独一个文件是为了能直接单测（`jslib/test/desk-layout-flow.test.ts`）：
 * `chart-page.ts` 会 import `Handler`，那玩意在模块级就读 `window`，
 * 在 node 环境下根本 import 不进来 ✗
 */
export interface DeskLayoutSpec {
    key: string;
    label: string;
    /** CSS 网格的**物理轨道数**（流式布局会把列再细分 → 比"逻辑列数"大 ✓） */
    cols: number;
    rows: number;
    cells: Array<[number, number, number, number]>;
    /** 流式布局的**逻辑列数**（关掉一格后"保持几列"用它 ✓） */
    flowCols?: number;
}

/** 回放初始窗口：显示最近多少根（和右边留白 ✓） */
export const REPLAY_WINDOW = 200;
export const REPLAY_PADDING = 3;

export const DESK_LAYOUTS: DeskLayoutSpec[] = [
    { key: 'single', label: '单图', cols: 1, rows: 1,
      cells: [[0, 0, 1, 1]] },
    { key: 'h2', label: '左右两图', cols: 2, rows: 1,
      cells: [[0, 0, 1, 1], [1, 0, 1, 1]] },
    { key: 'v2', label: '上下两图', cols: 1, rows: 2,
      cells: [[0, 0, 1, 1], [0, 1, 1, 1]] },
    { key: 't1b2', label: '上下左下右（上 1 下 2）', cols: 2, rows: 2,
      cells: [[0, 0, 2, 1], [0, 1, 1, 1], [1, 1, 1, 1]] },
    { key: 't2b1', label: '上左上右下（上 2 下 1）', cols: 2, rows: 2,
      cells: [[0, 0, 1, 1], [1, 0, 1, 1], [0, 1, 2, 1]] },
    { key: 'h3', label: '横排三个', cols: 3, rows: 1,
      cells: [[0, 0, 1, 1], [1, 0, 1, 1], [2, 0, 1, 1]] },
    { key: 'v3', label: '竖排三个', cols: 1, rows: 3,
      cells: [[0, 0, 1, 1], [0, 1, 1, 1], [0, 2, 1, 1]] },
    { key: 'grid4', label: '四图', cols: 2, rows: 2,
      cells: [[0, 0, 1, 1], [1, 0, 1, 1], [0, 1, 1, 1], [1, 1, 1, 1]] },
    // ★ 多于 4 个合约（用户 2026-11-26）：用网格排，一格一个合约 ✓
    { key: 'v4', label: '竖排四个', cols: 1, rows: 4,
      cells: [[0, 0, 1, 1], [0, 1, 1, 1], [0, 2, 1, 1], [0, 3, 1, 1]] },
    { key: 'h5', label: '横排五个', cols: 5, rows: 1,
      cells: [[0, 0, 1, 1], [1, 0, 1, 1], [2, 0, 1, 1], [3, 0, 1, 1],
              [4, 0, 1, 1]] },
    { key: 'h6', label: '横排六个', cols: 6, rows: 1,
      cells: [[0, 0, 1, 1], [1, 0, 1, 1], [2, 0, 1, 1], [3, 0, 1, 1],
              [4, 0, 1, 1], [5, 0, 1, 1]] },
    { key: 'grid6', label: '六图 2×3', cols: 2, rows: 3,
      cells: [[0, 0, 1, 1], [1, 0, 1, 1], [0, 1, 1, 1], [1, 1, 1, 1],
              [0, 2, 1, 1], [1, 2, 1, 1]] },
    { key: 'grid9', label: '九图 3×3', cols: 3, rows: 3,
      cells: [[0, 0, 1, 1], [1, 0, 1, 1], [2, 0, 1, 1],
              [0, 1, 1, 1], [1, 1, 1, 1], [2, 1, 1, 1],
              [0, 2, 1, 1], [1, 2, 1, 1], [2, 2, 1, 1]] },
];

/**
 * 复刻 TradingView 的 46 个布局（01–46）。
 *
 * 每行是等宽字符网格；同一个字母代表一个跨格 cell。这样图标几何和实际
 * `cells` 规格共用一份数据，不会出现"图标画 2×2、点击却变成 3×2" ✗
 */
function _layoutFromRows(key: string, label: string,
                        rows: string[]): DeskLayoutSpec {
    const width = Math.max(...rows.map((row) => row.length));
    const bounds: Record<string, [number, number, number, number]> = {};
    rows.forEach((row, r) => {
        for (let c = 0; c < row.length; c += 1) {
            const id = row[c];
            if (!id || id === ' ') continue;
            const box = bounds[id];
            if (!box) bounds[id] = [c, r, c, r];
            else {
                box[0] = Math.min(box[0], c);
                box[1] = Math.min(box[1], r);
                box[2] = Math.max(box[2], c);
                box[3] = Math.max(box[3], r);
            }
        }
    });
    const cells = Object.keys(bounds).map((id) => {
        const [c0, r0, c1, r1] = bounds[id];
        return [c0, r0, c1 - c0 + 1, r1 - r0 + 1] as
            [number, number, number, number];
    });
    return {key, label, cols: width, rows: rows.length, cells};
}

const _tvPatterns: Array<[string, string, string[]]> = [
    // 1 图
    ['tv01', '单图', ['A']],
    // 2 图
    ['tv02', '左右两图', ['AB']],
    ['tv03', '上下两图', ['A', 'B']],
    // 3 图
    ['tv04', '横排三图', ['ABC']],
    ['tv05', '竖排三图', ['A', 'B', 'C']],
    ['tv06', '左大右二', ['AB', 'AC']],
    ['tv07', '右大左二', ['BA', 'CA']],
    ['tv08', '上大下二', ['AA', 'BC']],
    ['tv09', '上二下大', ['AB', 'CC']],
    // 4 图
    ['tv10', '四图 2×2', ['AB', 'CD']],
    ['tv11', '横排四图', ['ABCD']],
    ['tv12', '竖排四图', ['A', 'B', 'C', 'D']],
    ['tv13', '左大右三', ['AB', 'AC', 'AD']],
    ['tv14', '右大左三', ['BA', 'CA', 'DA']],
    ['tv15', '上大下三', ['AAA', 'BCD']],
    ['tv16', '上三下大', ['ABC', 'DDD']],
    ['tv17', '左上宽右高三', ['AAB', 'CDB']],
    ['tv18', '左高三右上宽', ['ABB', 'ACD']],
    ['tv19', '上宽下宽右二', ['AAB', 'CCD']],
    // 5 图
    ['tv20', '横排五图', ['ABCDE']],
    ['tv21', '竖排五图', ['A', 'B', 'C', 'D', 'E']],
    ['tv22', '上大下四', ['AAAA', 'BCDE']],
    ['tv23', '上四下大', ['ABCD', 'EEEE']],
    ['tv24', '左大右四', ['AB', 'AC', 'AD', 'AE']],
    ['tv25', '右大左四', ['BA', 'CA', 'DA', 'EA']],
    ['tv26', '上左宽下三', ['AAB', 'CDE']],
    ['tv27', '上右宽下三', ['ABB', 'CDE']],
    ['tv28', '上三下左宽', ['ABC', 'DDE']],
    ['tv29', '上三下右宽', ['ABC', 'DEE']],
    ['tv30', '上中下三大', ['AAA', 'BCD', 'EEE']],
    // 6 图
    ['tv31', '六图 3×2', ['ABC', 'DEF']],
    ['tv32', '横排六图', ['ABCDEF']],
    ['tv33', '竖排六图', ['A', 'B', 'C', 'D', 'E', 'F']],
    ['tv34', '上二下三底大', ['AAB', 'CDE', 'FFF']],
    ['tv35', '上大中三下二', ['AAA', 'BCD', 'EEF']],
    ['tv36', '上二下三右大', ['ABB', 'CDD', 'EEF']],
    // 7 图
    ['tv37', '七图 3×3 左上宽', ['AAB', 'CDE', 'FGG']],
    ['tv38', '竖排七图', ['A', 'B', 'C', 'D', 'E', 'F', 'G']],
    ['tv39', '七图 3×3 上大', ['AAA', 'BCD', 'EFG']],
    // 8 图
    ['tv40', '八图 4×2', ['ABCD', 'EFGH']],
    ['tv41', '八图 2×4', ['AB', 'CD', 'EF', 'GH']],
    ['tv42', '竖排八图', ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']],
    ['tv43', '横排八图', ['ABCDEFGH']],
    // 9 图
    ['tv44', '九图 3×3', ['ABC', 'DEF', 'GHI']],
    ['tv45', '竖排九图', ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I']],
    ['tv46', '横排九图', ['ABCDEFGHI']],
];

export const TV_LAYOUTS: DeskLayoutSpec[] = _tvPatterns.map(
    ([key, label, rows]) => _layoutFromRows(key, label, rows));

/** `cols × rows` → 等分布局（老调用 / 已保存布局都走它 ✓） */
export function layoutSpecOf(cols: number, rows: number,
                             key = ''): DeskLayoutSpec {
    const c = Math.max(1, Math.round(cols) || 1);
    const r = Math.max(1, Math.round(rows) || 1);
    const found = DESK_LAYOUTS.find((item) => item.cols === c
        && item.rows === r && item.key !== 't1b2' && item.key !== 't2b1');
    if (found && !key) return found;
    const cells: Array<[number, number, number, number]> = [];
    for (let row = 0; row < r; row += 1) {
        for (let col = 0; col < c; col += 1) cells.push([col, row, 1, 1]);
    }
    return { key: key || `grid${c}x${r}`, label: `${c}×${r}`, cols: c, rows: r,
        cells };
}

/** 布局 key → 规格（未知 key 返回单图 ✓） */
export function layoutSpecByKey(key: string): DeskLayoutSpec {
    return DESK_LAYOUTS.find((item) => item.key === key) || DESK_LAYOUTS[0];
}

/** 均衡列数：先让**空格最少**，再让长宽比接近 4:3 ✓ */
function _balancedCols(n: number): number {
    // ★ 只在 `ceil(sqrt(n))` 左右各试一个：否则"一列排开"永远空格最少，
    //   7 格会排成 1×7 ✗（7→4×2、8→4×2、10→5×2、11→3×4、12→4×3 ✓）
    const base = Math.max(1, Math.ceil(Math.sqrt(n)));
    const maxCols = Math.max(1, Math.min(n, 6));
    let best = base;
    let bestScore = Number.POSITIVE_INFINITY;
    for (const cols of [base - 1, base, base + 1]) {
        if (cols < 1 || cols > maxCols) continue;
        const rows = Math.ceil(n / cols);
        const score = (rows * cols - n) * 10 + Math.abs(cols / rows - 4 / 3);
        if (score < bestScore) {
            bestScore = score;
            best = cols;
        }
    }
    return best;
}

/**
 * `n` 格的**流式网格**：行数按 `cols` 推、最后一行的格子**拉宽铺满** ✓
 *
 * 为什么要它（用户 2026-11-27）：3×3（9 格）右键关掉一格 → 以前
 * `closeCell()` 用 `n<=3?n:2` 的糙公式 → 直接掉到 **2×2（4 格）**，
 * 一次丢 5 张图 ✗。现在按"**保持原来的列数**"重排 → 9 变 8 还是 3 列
 * （3+3+2，最后一行两张各占一半宽）✓
 *
 * `cols` 记的是 CSS **物理轨道数**：最后一行的 `k` 张要均分宽度时，
 * 把每列再切成 `k` 份 → 所有 `span` 都是整数（CSS 网格不接受小数 ✓）。
 */
export function layoutSpecFlow(count: number, preferCols = 0): DeskLayoutSpec {
    const n = Math.max(1, Math.round(count) || 1);
    const logical = Math.max(1, Math.min(n, Math.round(preferCols)
        || _balancedCols(n)));
    const rows = Math.ceil(n / logical);
    const last = n - (rows - 1) * logical;      // 最后一行的格子数
    const scale = last >= logical ? 1 : last;   // 每列再切几份
    const tracks = logical * scale;
    const cells: Array<[number, number, number, number]> = [];
    for (let index = 0; index < n; index += 1) {
        const row = Math.floor(index / logical);
        const col = index % logical;
        if (row < rows - 1) {
            cells.push([col * scale, row, scale, 1]);
        } else {
            const span = tracks / Math.max(1, last);
            cells.push([col * span, row, span, 1]);
        }
    }
    return {
        key: `flow${logical}x${rows}`, label: `${n} 图 ${logical}×${rows}`,
        cols: tracks, rows, cells, flowCols: logical,
    };
}

/**
 * 按格数挑布局：有**整格预设**就用预设，否则用流式网格（格数严格相等 ✓）
 *
 * `preferCols` 传"当前布局的逻辑列数" → 关掉一格后**保持列数**重排
 * （3×3 关一格还是 3 列 → 8 格，而不是掉回 2×2 ✓）。
 */
export function layoutSpecForCount(count: number,
                                   preferCols = 0): DeskLayoutSpec {
    const n = Math.max(1, Math.round(count) || 1);
    if (!preferCols) {
        const exact = DESK_LAYOUTS.filter((item) => item.cells.length === n);
        // ★ 3 格默认「上 1 下 2」（`t1b2`），和 pylightcharts 多格布局一致 ✓
        const prefer = ['single', 'h2', 't1b2', 'grid4', 'grid6', 'grid9'];
        for (const key of prefer) {
            const found = exact.find((item) => item.key === key);
            if (found) return found;
        }
        if (exact.length) return exact[0];
    }
    return layoutSpecFlow(n, preferCols);
}

