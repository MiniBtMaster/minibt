/**
 * 图表页低频公共模块：多布局画线同步（DrawingsSync）+ 回放交易控件
 * （buildReplayTicket）✓
 *
 * 两个页面包（desk-chart.js / desk-local-chart.js）都通过 Rollup external
 * 复用本 chunk 的全局 `DeskChartCommonExtra`，避免各自重复打包 ~50KB 源码；
 * 由 chart-loader / local-chart-loader 在页面包之前按序加载 ✓
 */
export { DrawingsSync } from './drawings-sync';
export {
    buildReplayTicket, type ReplayTicket, type TicketOrder,
} from './replay-ticket';
