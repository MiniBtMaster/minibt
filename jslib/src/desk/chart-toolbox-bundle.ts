/** 画线工具箱懒加载包（`desk-chart-toolbox.js`）✓
 *
 * 把 `ToolBox` 及画线工具 / 形状扫描链从 desk-chart-core.js 拆出，首次
 * 创建工具箱时再下载。共享基础模块（Drawing / 菜单等）通过
 * `DeskChartCommon` 复用，避免跨 chunk 复制静态状态。
 */
export { ToolBox } from '../general/toolbox';
