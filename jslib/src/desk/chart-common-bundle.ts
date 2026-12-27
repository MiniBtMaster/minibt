/** 公共图表引擎运行时（IIFE → 全局 `DeskChartCommon`）✓
 *
 * ChartPage / LocalChartPage 的共享底层模块（Handler / 指标 / 画线 / 面板 /
 * 主题 / 菜单等）只打包一次；两个页面包通过 Rollup external 引用这个全局，
 * 不再各自重复携带 ~数百 KB 代码 ✓
 */
import * as common from './chart-common';

// ★ 图表英文词典（CHART_EN，gzip ~35KB）已拆到懒加载包
//   `desk-chart-en.js`（仅英文界面加载；chart-loader 先 await 它 ✓）

(window as unknown as { DeskChartCommon?: typeof common })
    .DeskChartCommon = common;
