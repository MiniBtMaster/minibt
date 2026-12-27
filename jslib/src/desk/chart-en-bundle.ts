/**
 * 图表共用层英文词典（懒加载 chunk `desk-chart-en.js`）✓
 *
 * `CHART_EN` ~1200 条（gzip ~35KB）：中文界面用不到，却一直跟着
 * `desk-chart-core.js` 下载。现在拆成本 chunk：
 *
 *  - 英文界面：`chart-loader.ts` / `local-chart-loader.ts` 打开图表前加载 ✓
 *  - 中文界面：永不下载（核心包直接轻装上阵 ✓）
 *  - 运行中切到英文：`app.ts` 调 `ensureChartEnDict()` 加载并触发 DOM 重扫 ✓
 */
import { CHART_EN } from './i18n/chart-dict';
import { setLazyEnDict } from './i18n/en-dict-global';
import { registerUiEnBundle } from './ui-i18n-client';

setLazyEnDict('chart', CHART_EN);
registerUiEnBundle(CHART_EN);

const bundle = { CHART_EN };

(window as unknown as { DeskChartEn?: typeof bundle }).DeskChartEn = bundle;
