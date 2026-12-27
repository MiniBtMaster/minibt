/** ToolBox 宿主工厂（默认实现：直接构造，供库构建 / 测试使用）✓
 *
 * desk 的 `desk-chart-core.js` 在 Rollup 构建时会把本模块替换成
 * `src/desk/chart-toolbox-lazy.ts`，从而把画线工具箱拆到按需 chunk；
 * pylightcharts 独立库仍走这里，保持同步创建行为不变。
 */
import { ToolBox } from './toolbox';

export type { ToolBox };

export function createHandlerToolBox(
    id: string,
    handler: unknown,
    series: unknown,
    commandFunctions: Function[],
): ToolBox {
    return new ToolBox(
        id,
        handler as never,
        series as never,
        commandFunctions,
    );
}
