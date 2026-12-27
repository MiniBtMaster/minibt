/** 右侧二级报价面板（QuotePanel）：首次打开二级报价时加载 ✓ */
import * as book from './quote-panel';

(window as unknown as { DeskChartBook?: typeof book }).DeskChartBook = book;
