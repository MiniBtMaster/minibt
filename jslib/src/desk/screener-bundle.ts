/**
 * 筛选器懒加载包（IIFE → 全局 `DeskScreenerBundle`）✓
 */
import { ScreenerPage } from './screener-page';

const bundle = { ScreenerPage };

(window as unknown as { DeskScreenerBundle?: typeof bundle })
    .DeskScreenerBundle = bundle;
