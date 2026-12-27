/** PI 助手文件位置跟随：事件归一化 / 路径比较 / 文案 ✓ */
export interface PiFollowLocation {
    path: string;
    line: number;
    column: number;
    endLine: number;
    endColumn: number;
    action: string;
    tool: string;
    /** write_file 产生的检查点 id / 摘要（用于差异显示 + 回退）✓ */
    checkpoint?: string;
    summary?: string;
    added?: number;
    removed?: number;
}

export function normalizePiFollow(value: unknown): PiFollowLocation | null {
    if (!value || typeof value !== 'object') return null;
    const row = value as Record<string, unknown>;
    const path = String(row.file || row.path || '').trim();
    if (!path) return null;
    const line = Math.max(0, Math.floor(Number(row.line) || 0));
    const endRaw = Number(row.endLine);
    const checkpoint = String(row.checkpoint || '').trim();
    return {
        path,
        line,
        column: Math.max(0, Math.floor(Number(row.column) || 0)),
        endLine: Number.isFinite(endRaw) ? Math.max(line, Math.floor(endRaw)) : line,
        endColumn: Math.max(0, Math.floor(Number(row.endColumn) || 0)),
        action: String(row.action || 'read'),
        tool: String(row.tool || ''),
        ...(checkpoint ? {
            checkpoint,
            summary: String(row.summary || ''),
            added: Math.max(0, Number(row.added) || 0),
            removed: Math.max(0, Number(row.removed) || 0),
        } : {}),
    };
}

export function sameFsPath(left: string, right: string): boolean {
    const clean = (value: string): string => String(value || '')
        .replace(/\\/g, '/').replace(/\/+$/, '');
    const a = clean(left);
    const b = clean(right);
    if (!a || !b) return false;
    return a === b || a.toLowerCase() === b.toLowerCase();
}

export function followLabel(location: PiFollowLocation): string {
    const name = location.path.split(/[\\/]/).pop() || location.path;
    const line = location.line + 1;
    const action = location.action === 'edit' ? '编辑'
        : location.action === 'grep' ? '搜索'
            : location.action === 'create' ? '新建' : '读取';
    return `${action} ${name}:${line}`;
}
