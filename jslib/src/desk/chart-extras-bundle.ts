/** 图表二级扩展运行时（IIFE → 全局 `DeskChartExtras`）✓ */
import * as extras from './chart-extras';

(window as unknown as { DeskChartExtras?: typeof extras })
    .DeskChartExtras = extras;
