/** 比较商品序列（CompareSeries）：首次添加比较商品时加载 ✓ */
import * as compare from './compare';

(window as unknown as { DeskChartCompare?: typeof compare })
    .DeskChartCompare = compare;
