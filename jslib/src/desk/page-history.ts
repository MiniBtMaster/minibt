/**
 * 当前图表页面的撤销 / 重做栈（复刻 TradingView 回放右侧的两个箭头 ✓）
 *
 * 只记录**图表内容编辑**，不记录浏览 / 缩放 / 切合约 / 切周期 / 回放：
 *  - 指标添加 / 删除 / 参数更新
 *  - 画线对象（新增 / 移动 / 删除 / 样式）
 *  - 图标 / 文字标记（新增 / 移动 / 缩放 / 删除 / 清除）
 *  - 比较商品（添加 / 切换 / 移除）
 *  - 图表类型（蜡烛 / 线 / 面积…）
 * 每个页面独立一条历史栈，最多保留 50 步。
 */

/** 触发「当前页面内容」历史记录的编辑命令 ✓ */
export const UNDOABLE_CHART_COMMANDS = new Set([
    'add_indicator', 'remove_indicator',
    'local_add_indicator', 'local_remove_indicator',
    'compare_load', 'compare_remove',
    'set_chart_type', 'layout_apply',
]);

export interface PageHistorySnapshot {
    indicators: Array<Array<Record<string, unknown>>>;
    drawings: Record<string, unknown[]>;
    markers: Record<string, unknown[]>;
    compare: Array<{ symbol: string; mode: string } | null>;
    /** 每格窗格 stretch 比例（主图 / 副图 / 副图间拖分隔线）✓ */
    panes?: number[][];
    /** 当前布局规格 / 每格合约 / 名称 / 周期（切布局 / 关闭窗口撤销 ✓） */
    layout?: {
        key: string; label: string; cols: number; rows: number;
        cells: Array<[number, number, number, number]>;
        flowCols?: number;
    };
    cellSymbols?: string[];
    cellNames?: string[];
    cellCycles?: number[];
    /** 多布局网格列 / 行比例（拖动图表之间的间隙线）✓ */
    gridCols?: number[];
    gridRows?: number[];
    chartType: string;
}

export interface PageHistoryOptions<T> {
    snapshot: () => T;
    restore: (snapshot: T) => void;
    onChange?: () => void;
    /** 合并同一操作的多次状态变化（拖拽 / 连续改样式）✓ */
    debounceMs?: number;
    maxSteps?: number;
}

function clone<T>(value: T): T {
    if (value === undefined) return value;
    try {
        return JSON.parse(JSON.stringify(value)) as T;
    } catch {
        return value;
    }
}

function stableKey(value: unknown): string {
    try {
        return JSON.stringify(value);
    } catch {
        return String(value);
    }
}

export class PageHistory<T> {
    private readonly undoStack: T[] = [];
    private readonly redoStack: T[] = [];
    private armed = false;
    private armedBase: T | null = null;
    private restoring = false;
    private timer: ReturnType<typeof setTimeout> | undefined;
    private readonly debounceMs: number;
    private readonly maxSteps: number;

    constructor(private readonly options: PageHistoryOptions<T>) {
        this.debounceMs = Math.max(0, options.debounceMs ?? 80);
        this.maxSteps = Math.max(1, options.maxSteps ?? 50);
    }

    get isRestoring(): boolean {
        return this.restoring;
    }

    get canUndo(): boolean {
        return this.undoStack.length > 0;
    }

    get canRedo(): boolean {
        return this.redoStack.length > 0;
    }

    get undoCount(): number {
        return this.undoStack.length;
    }

    get redoCount(): number {
        return this.redoStack.length;
    }

    /** 用户操作开始时调用：记住操作前的状态 ✓ */
    touch(): void {
        if (this.restoring) return;
        if (this.armed) return;
        this.armed = true;
        this.armedBase = clone(this.options.snapshot());
    }

    /** 状态变化后调用：防抖提交一步历史 ✓ */
    commitSoon(): void {
        if (this.restoring || !this.armed) return;
        if (this.timer !== undefined) clearTimeout(this.timer);
        this.timer = setTimeout(() => {
            this.timer = undefined;
            this.commit();
        }, this.debounceMs);
    }

    /** 立即提交（如果状态与操作前有差异）✓ */
    commit(): void {
        if (this.timer !== undefined) {
            clearTimeout(this.timer);
            this.timer = undefined;
        }
        if (this.restoring || !this.armed) return;
        const base = this.armedBase;
        this.armed = false;
        this.armedBase = null;
        const now = clone(this.options.snapshot());
        if (base === null || stableKey(base) === stableKey(now)) return;
        this.undoStack.push(base);
        if (this.undoStack.length > this.maxSteps) this.undoStack.shift();
        this.redoStack.length = 0;
        this.options.onChange?.();
    }

    undo(): boolean {
        this.commit();
        if (this.restoring) return false;
        const previous = this.undoStack.pop();
        if (previous === undefined) {
            this.options.onChange?.();
            return false;
        }
        const current = clone(this.options.snapshot());
        this.redoStack.push(current);
        this.restoring = true;
        try {
            this.options.restore(clone(previous));
        } finally {
            this.restoring = false;
        }
        this.options.onChange?.();
        return true;
    }

    redo(): boolean {
        this.commit();
        if (this.restoring) return false;
        const next = this.redoStack.pop();
        if (next === undefined) {
            this.options.onChange?.();
            return false;
        }
        const current = clone(this.options.snapshot());
        this.undoStack.push(current);
        this.restoring = true;
        try {
            this.options.restore(clone(next));
        } finally {
            this.restoring = false;
        }
        this.options.onChange?.();
        return true;
    }

    clear(): void {
        if (this.timer !== undefined) {
            clearTimeout(this.timer);
            this.timer = undefined;
        }
        this.undoStack.length = 0;
        this.redoStack.length = 0;
        this.armed = false;
        this.armedBase = null;
        this.options.onChange?.();
    }
}
