/**
 * 资讯中心懒加载包（IIFE → 全局 `DeskInfoBundle`）✓
 */
import { InfoPage } from './info-page';

const bundle = { InfoPage };

(window as unknown as { DeskInfoBundle?: typeof bundle })
    .DeskInfoBundle = bundle;
