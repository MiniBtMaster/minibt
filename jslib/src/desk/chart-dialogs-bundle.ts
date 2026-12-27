/** 图表低频对话框按需 chunk（IIFE → 全局 `DeskChartDialogs`）✓
 *
 * 由 `chart-dialogs-lazy.ts` 在首次打开预警 / 指标选择器 / 模板 / 商品搜索时
 * 动态加载；不进入 desk-chart-core.js 首屏 ✓
 */
import { AlertDialog } from '../panels/alert-dialog';
import { IndicatorPicker } from '../panels/indicator-picker';
import { TemplatePicker } from '../panels/template-picker';
import { SymbolSearch } from '../panels/symbol-search';
import { KeyboardSprite } from './keyboard-sprite';
// ★ 指标参数菜单（策略实验室也复用 ✓）：随对话框 chunk 一起懒加载
import { openIndicatorParams } from './indicator-settings';

const bundle = {
    AlertDialog, IndicatorPicker, TemplatePicker, SymbolSearch,
    KeyboardSprite, openIndicatorParams,
};

(window as unknown as { DeskChartDialogs?: typeof bundle })
    .DeskChartDialogs = bundle;
