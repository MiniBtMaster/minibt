/**
 * 源码覆盖守卫：已迁移页面清单 + 双语接线检查 ✓
 *
 * 说明：Phase 2–8 的页面大量采用 `zh ? '中文' : 'English'` 与 `t('中文键')`
 * 两种写法，中文字面量仍作为运行时 key / 中文分支保留在源码里，因此这里不再
 * 机械要求「源码中文字面量为 0」，而是锁定已迁移文件清单并验证每个文件确实
 * 接入了翻译层（并逐步只增不减）；词典键覆盖由各 Phase 测试与
 * `scripts/i18n_scan.py` 负责。
 */
import { describe, expect, it } from 'vitest';
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const SRC = resolve(__dirname, '..', 'src', 'desk');

/** 已迁移页面 / 共享模块（只增不减；新页面完成后追加）✓ */
const MIGRATED_FILES = [
    // Phase 0–2：基础层 / 设置页 / 应用外壳 / 工作台辅助页 / 引导 / 分享报告 / 登录框
    'app-language.ts',
    'ui-i18n.ts',
    'i18n/backend-i18n.ts',
    'settings-page.ts',
    'home-page.ts',
    'workspace-pages.ts',
    'onboarding.ts',
    'share-report.ts',
    'login-dialog.ts',
    // Phase 3：行情报价页 / 报价面板 / 筛选器
    'quote-page.ts',
    'screener-page.ts',
    // Phase 4–5：图表共用层 / 图表页 / 本地图表页
    'chart-common.ts',
    'chart-page.ts',
    'local-chart-page.ts',
    'tv-page.ts',
    // Phase 6：指标 / 策略库与代码编辑器
    'editor-panel.ts',
    // Phase 7：策略实验室 / 回测优化 / 扩展页
    'lab-page.ts',
    'strategy-lab-page.ts',
    'suite-pages.ts',
    // Phase 8：资讯中心 / 标的资讯 / 日志 / 工作台 / PI 助手
    'info-page.ts',
    'symbol-info.ts',
    'log-page.ts',
    'pi-chat.ts',
    'pi-panel.ts',
    'pi-skills.ts',
    'pi-models.ts',
    'overlays-loader.ts',
    // Phase 9：后端消息词典 / 懒加载 / 主应用统一渲染
    'i18n/phase9-dict.ts',
    'phase9-en-bundle.ts',
    'phase9-en-loader.ts',
];

const HOOKS = [
    'translateUiText(', 't(', 'T(', 'pT(', 'p2T(', 'p3T(', 'p4T(', 'p5T(',
    'p6T(', 'p7T(', 'p8T(', 'screenerT(', 'tvT(', 'chartT', 'zh ?', 'isZh', 'backendText(',
    'backendTranslateText(', 'registerUiEnBundle(', 'export const PHASE9_EN',
];

describe('i18n 源码覆盖守卫 ✓', () => {
    it('MIGRATED_FILES 全部存在（清单只增不减）', () => {
        expect(MIGRATED_FILES.length).toBeGreaterThanOrEqual(30);
        expect(new Set(MIGRATED_FILES).size).toBe(MIGRATED_FILES.length);
        const missing = MIGRATED_FILES.filter((rel) => !existsSync(resolve(SRC, rel)));
        expect(missing).toEqual([]);
        for (const required of [
            'settings-page.ts', 'chart-page.ts', 'info-page.ts', 'pi-chat.ts',
            'i18n/phase9-dict.ts', 'i18n/backend-i18n.ts',
        ]) {
            expect(MIGRATED_FILES).toContain(required);
        }
    });

    it('每个已迁移文件都接入了翻译 / 双语分支', () => {
        const failures: string[] = [];
        for (const rel of MIGRATED_FILES) {
            const text = readFileSync(resolve(SRC, rel), 'utf8');
            const hooked = HOOKS.some((hook) => text.includes(hook));
            if (!hooked) failures.push(rel);
            if (/TODO\s*\(?\s*i18n/i.test(text)) failures.push(`${rel} (TODO i18n)`);
        }
        expect(failures).toEqual([]);
    });

    it('关键页面不再使用未翻译的原生 alert / confirm 文案', () => {
        const failures: string[] = [];
        for (const rel of ['settings-page.ts', 'home-page.ts', 'login-dialog.ts', 'onboarding.ts']) {
            const text = readFileSync(resolve(SRC, rel), 'utf8');
            if (/(?:window\.)?(?:alert|confirm)\(\s*['"`][^'"`]*[\u4e00-\u9fff]/.test(text)
                || /(?:window\.)?(?:alert|confirm)\(\s*`[^`]*[\u4e00-\u9fff]/.test(text)) {
                failures.push(rel);
            }
        }
        expect(failures).toEqual([]);
    });
});