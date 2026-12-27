/** B1：统一数据管理页（Library / Sources / Get data）接线 ✓ */
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

function read(relative: string): string {
    return readFileSync(join(__dirname, '..', 'src', relative), 'utf8');
}

describe('B1 数据管理页', () => {
    it('分成 Library / Sources / Get data 三个页签', () => {
        const source = read('desk/suite-pages.ts');
        expect(source).toContain('data-dh-tab="library"');
        expect(source).toContain('data-dh-tab="sources"');
        expect(source).toContain('data-dh-tab="get"');
        expect(source).toContain('data-dh-panel="library"');
        expect(source).toContain('data-dh-panel="sources"');
        expect(source).toContain('data-dh-panel="get"');
        expect(source).toContain('setTab(tab: string)');
        expect(source).toContain('syncTab(): void');
    });

    it('包含数据源 / 治理 / 覆盖 / 取数估算 / 任务状态', () => {
        const source = read('desk/suite-pages.ts');
        for (const token of (
            'datahub_coverage', 'datahub_estimate_fetch', 'datahub_governance',
            'data-dh-auto-update', 'data-dh-plan-confirm', 'dh-get-status',
            'dh-sources-summary', 'dh-coverage', 'dh-estimate-result',
            'dh-policy', 'dh-detail',
        )) {
            expect(source).toContain(token);
        }
        expect(source).toContain("type === 'datahub_coverage'");
        expect(source).toContain("type === 'datahub_governance'");
        expect(source).toContain("type === 'datahub_estimate'");
    });

    it('App 路由覆盖新增补丁并支持按分区打开', () => {
        const app = read('desk/app.ts');
        for (const token of (
            "case 'datahub_coverage'", "case 'datahub_governance'",
            "case 'datahub_estimate'", "case 'datahub_market'",
            "case 'datahub_resolve'", "openDataHub(section = '')",
            'initialTab: tab', 'created.setTab?.(tab)',
        )) {
            expect(app).toContain(token);
        }
        expect(app).toContain("{ label: '数据管理', hint: 'Library / Sources / Get data'");
    });
});

describe('B2 数据治理二期页面', () => {
    it('Sources 有市场 / 时区 / 日切 / 节假日设置', () => {
        const source = read('desk/suite-pages.ts');
        for (const token of (
            'data-dh-market-save', 'data-dh="market-market"',
            'data-dh="market-timezone"', 'data-dh="market-cut"',
            'data-dh="market-holidays"', 'dh-market', 'datahub_set_market',
        )) {
            expect(source).toContain(token);
        }
        expect(source).toContain('renderMarket(fill = false)');
        expect(source).toContain("type === 'datahub_market'");
        expect(source).toContain("'[data-dh=\"market-market\"]'");
        expect(source).toContain('America/New_York');
    });

    it('Get data 有本地解析 / Fill gaps 表单与结果', () => {
        const source = read('desk/suite-pages.ts');
        for (const token of (
            'data-dh-resolve', 'data-dh="resolve-name"',
            'data-dh="resolve-period"', 'data-dh="resolve-length"',
            'data-dh-resolve-fill', 'data-dh-resolve-persist',
            'data-dh-resolve-confirm', 'data-dh-resolve-mix',
            'dh-resolve-result', 'datahub_resolve',
        )) {
            expect(source).toContain(token);
        }
        expect(source).toContain('renderResolve(): void');
        expect(source).toContain("type === 'datahub_resolve'");
        expect(source).toContain('guarded_fetch');
    });
});

describe('B3 品种主数据页面', () => {
    it('Sources 有品种列表 / 保存 / 绑定本地 / 改名 / 解析', () => {
        const source = read('desk/suite-pages.ts');
        for (const token of (
            'data-dh-inst-save', 'data-dh-inst-link',
            'data-dh-inst-rename', 'data-dh-inst-resolve',
            'data-dh-inst-refresh', 'data-dh="inst-real"',
            'data-dh="inst-aliases"', 'data-dh="inst-local"',
            'data-dh="inst-renamed-to"', 'dh-instruments',
            'dh-instruments-summary', 'dh-instruments-result',
            'instrument_save', 'instrument_link_local',
            'instrument_rename', 'instrument_resolve',
        )) {
            expect(source).toContain(token);
        }
        expect(source).toContain('renderInstruments(): void');
        expect(source).toContain("type === 'instruments'");
    });

    it('App 路由 instruments 补丁', () => {
        const app = read('desk/app.ts');
        expect(app).toContain("case 'instruments'");
    });
});

describe('派生数据 Sidecar 页面', () => {
    it('支持 provider symbol / start / end 与近期错误展示', () => {
        const source = read('desk/suite-pages.ts');
        for (const token of (
            'data-dh="sidecar-symbol"', 'data-dh="sidecar-start"',
            'data-dh="sidecar-end"', 'data-dh-sidecar-generate',
            'renderSidecarResult(): void', 'sidecarErrors',
            '近期 sidecar 错误（最近 5 条）',
        )) {
            expect(source).toContain(token);
        }
        const rust = readFileSync(
            join(__dirname, '..', '..', 'minibt', 'desk', 'commands_datahub.py'),
            'utf8');
        expect(rust).toContain("symbol = str(payload.get('symbol') or name)");
    });
});
