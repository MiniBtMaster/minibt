/** PI 对话窗口懒加载包（IIFE → 全局 `DeskPiBundle`）✓ */
import { PiChat } from './pi-chat';

const bundle = { PiChat };

(window as unknown as { DeskPiBundle?: typeof bundle }).DeskPiBundle = bundle;
