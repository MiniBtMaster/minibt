/** kline 补丁多格落位：WS 能力协商后同款多格合并为 `cells=[...]` ✓ */
export function klinePatchCells(patch: Record<string, unknown>): number[] {
    const raw = patch?.cells;
    if (!Array.isArray(raw)) return [];
    const out: number[] = [];
    for (const item of raw) {
        const cell = Number(item);
        if (!Number.isFinite(cell) || cell < 0) continue;
        const value = Math.trunc(cell);
        if (!out.includes(value)) out.push(value);
    }
    return out;
}
