/** 实时图表页（ChartPage）懒加载包（IIFE → 全局 `DeskChartBundle`）✓ */
import { ChartPage } from './chart-page';

const bundle = { ChartPage };

(window as unknown as { DeskChartBundle?: typeof bundle })
    .DeskChartBundle = bundle;
