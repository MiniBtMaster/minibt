/**
 * 策略实验室懒加载包（IIFE → 全局 `DeskLabBundle`）✓
 *
 * `desk.js` 是 IIFE，Rollup 不能在 IIFE 里做代码分割。策略实验室
 * （`lab-page.ts`，1.1 万行）是首屏最大的一块，但**只有点「策略实验室」才用**，
 * 所以单独打成 `desk-lab.js`：第一次打开时由 `lab-loader.ts` 插 `<script>` 加载 ✓
 *
 * 结果：首屏 `desk.js` 少 ~0.9MB（gzip 后约 200KB），启动更快 ✓
 */
import { LabPage } from './lab-page';

const factory = {
    create(options: Record<string, unknown>): LabPage {
        return new LabPage(options as never);
    },
};

(window as unknown as { DeskLabBundle?: typeof factory }).DeskLabBundle =
    factory;
