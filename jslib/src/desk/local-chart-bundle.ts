/** 本地图表页（LocalChartPage）懒加载包（IIFE → 全局 `DeskLocalChartBundle`）✓ */
import { LocalChartPage } from './local-chart-page';

const bundle = { LocalChartPage };

(window as unknown as { DeskLocalChartBundle?: typeof bundle })
    .DeskLocalChartBundle = bundle;
