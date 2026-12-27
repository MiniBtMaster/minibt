/** 成交量分布（VP）自绘层运行时（IIFE → 全局 `DeskChartVp`）✓ */
import * as vp from './vp-overlay';

(window as unknown as { DeskChartVp?: typeof vp }).DeskChartVp = vp;
