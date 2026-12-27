/** Item 7：属性栏公式输入（安全算术表达式，支持 value/tick/logical/price）✓ */
export function evaluatePropFormula(
    text: string, current: number, vars: Record<string, number> = {},
): number | null {
    let source = String(text ?? '').trim();
    if (!source) return null;
    // 纯数字直接返回
    const direct = Number(source);
    if (Number.isFinite(direct) && !/[a-zA-Z]/.test(source)) return direct;
    const allVars: Record<string, number> = {
        value: Number(current) || 0,
        tick: 1,
        logical: Number(current) || 0,
        price: Number(current) || 0,
        ...vars,
    };
    if (!/^[0-9+\-*/().\sA-Za-z_]+$/.test(source)) return null;
    try {
        source = source.replace(/[A-Za-z_]+/g, (name) => {
            if (!(name in allVars)
                    || !Number.isFinite(Number(allVars[name]))) {
                throw new Error('unknown');
            }
            return String(Number(allVars[name]));
        });
    } catch { return null; }
    if (/[A-Za-z_]/.test(source)) return null;
    try {
        // 仅剩数字 / 运算符 / 空白 / 括号
        const value = Function(`"use strict"; return (${source});`)();
        return Number.isFinite(Number(value)) ? Number(value) : null;
    } catch { return null; }
}
