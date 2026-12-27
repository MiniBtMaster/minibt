/** 设置页懒加载包（IIFE → 全局 `DeskSettingsBundle`）✓ */
import { SettingsPage } from './settings-page';

const bundle = { SettingsPage };

(window as unknown as { DeskSettingsBundle?: typeof bundle })
    .DeskSettingsBundle = bundle;
