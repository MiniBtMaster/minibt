/** 图表二级扩展（指标 / 参数 / 交易相关低频弹窗）：由 `desk-chart-extras.js`
 *  按需加载，避免首屏图表打开就下载全部交互面板 ✓ */
export { openIndicatorSettings } from './indicator-settings';
export { openIndicatorGroupSettings } from './indicator-group-settings';
export { openIndicatorAlertDialog } from './indicator-alert';
export { openOrderModifyDialog } from './order-modify-dialog';
export { openCompareCandleDialog } from './compare-candle-dialog';
export { openChartIconPicker } from './chart-icon-picker';
export { showExportHistory } from './export-history';
export { openParamPopover } from './param-popover';
export { openWatchOrderDialog } from './watch-order-dialog';
export { showChartContextMenu } from './chart-context-menu';
