/**
 * 策略回测 / 参数优化页面懒加载包（IIFE → 全局 `DeskStrategyBundle`）✓
 *
 * `strategy-lab-page.ts` 只有点「策略回测 / 参数优化」才用；拆出去后
 * 首屏 `desk.js` 不再携带它。
 */
import { StrategyLabPage } from './strategy-lab-page';

const bundle = { StrategyLabPage };

(window as unknown as { DeskStrategyBundle?: typeof bundle })
    .DeskStrategyBundle = bundle;
