/** 「指标和策略」列表页懒加载包（IIFE → 全局 `DeskTvBundle`）✓ */
import { TvPage } from './tv-page';

const bundle = { TvPage };

(window as unknown as { DeskTvBundle?: typeof bundle })
    .DeskTvBundle = bundle;
