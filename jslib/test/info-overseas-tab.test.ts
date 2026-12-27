// 资讯中心：「海外」页签（英文快讯）+ 宏观页「地区 / 类别」筛选分组（2026-12-26）
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const SRC = resolve(process.cwd(), 'src', 'desk');
const read = (name: string): string =>
    readFileSync(resolve(SRC, name), 'utf8').replace(/\r\n/g, '\n');

describe('资讯中心「海外」页签', () => {
    const page = read('info-page.ts');

    it('InfoKind / KIND_LABEL / 页签循环都有 overseas', () => {
        expect(page).toContain("type InfoKind = 'flash' | 'market' | 'overseas'");
        expect(page).toContain("overseas: '海外',");
        expect(page).toContain(
            "for (const kind of ['flash', 'market', 'overseas', 'calendar',");
    });

    it('迟到的 overseas 补丁不再被丢掉（以前只认 flash/market/calendar）', () => {
        expect(page).toContain("kind !== 'overseas'");
        expect(page).toContain("this.kind === 'overseas' || this.kind === "
                              + "'calendar'");
    });

    it('海外 tab 也算「新闻类」→ 搜索框 / 筛选条显示', () => {
        // 搜索框：newsKind 把 overseas 算进来
        expect(page).toContain("|| this.kind === 'overseas' "
                              + "|| this.kind === 'calendar';");
        // 筛选条：visible 也要认 overseas
        expect(page).toContain("|| this.kind === 'overseas' "
                              + "|| this.kind === 'calendar';");
        expect((page.match(/'overseas'/g) || []).length).toBeGreaterThan(3);
    });

    it('英文词典里有「海外」→ Overseas（phase8 大词典）', () => {
        const dict = read('i18n/phase8-dict.ts');
        expect(dict).toContain('"海外": "Overseas",');
    });
});

describe('宏观页：地区 / 类别 筛选 + 分组', () => {
    const page = read('info-page.ts');

    it('筛选状态 + 选择器 + 绑定都在', () => {
        expect(page).toContain('private macroRegion = \'\';');
        expect(page).toContain('private macroKind = \'\';');
        expect(page).toContain("private _macroChoices(field: 'region' | 'kind'");
        expect(page).toContain('private _bindMacroChips(): void {');
        expect(page).toContain('data-macro-region');
        expect(page).toContain('data-macro-kind');
    });

    it('按地区分组 + 卡片带类别徽标', () => {
        expect(page).toContain("String(item.region_label || item.region "
                              + "|| '其它')");
        expect(page).toContain('class="macro-kind"');
        expect(page).toContain('private _macroCardHtml(');
        // 原来的「最新：{v1}」翻译键不能丢 ✓
        expect(page).toContain("p8T('最新：{v1}'");
    });

    it('样式：筛选条 / 徽标 / 分组计数', () => {
        const css = read('desk.css');
        expect(css).toContain('.desk-info-chips {');
        expect(css).toContain('.desk-info-chip.on {');
        expect(css).toContain('.desk-info-macro .macro-kind {');
        expect(css).toContain('.desk-info-day .macro-count {');
    });
});

describe('宏观页英文标签（后端给的是中文 label → 前端 p8T 翻）', () => {
    const page = read('info-page.ts');
    const dict = read('i18n/phase8-dict.ts');

    it('地区名 / 类别名 / 筛选条都过 p8T', () => {
        expect(page).toContain("out.push({ key, label: p8T(String(item[labelField] || key)) });");
        expect(page).toContain("esc(p8T(label))");
        expect(page).toContain("const kindLabel = p8T(String(item.kind_label || ''));");
        expect(page).toContain("${p8T(title)}·${p8T('全部')}");
        expect(page).toContain("p8T('没有符合筛选条件的宏观序列')");
    });

    it('词典补齐 9 个地区 + 9 个类别 + 全部/其它/空提示', () => {
        for (const [zh, en] of [
            ['加拿大', 'Canada'], ['澳大利亚', 'Australia'],
            ['瑞士', 'Switzerland'], ['央行利率', 'Policy rate'],
            ['CPI 通胀', 'CPI inflation'], ['核心 CPI', 'Core CPI'],
            ['货币供应', 'Money supply'], ['就业', 'Employment'],
            ['央行资产负债表', 'Central bank balance sheet'],
            ['全部', 'All'], ['其它', 'Other'],
            ['没有符合筛选条件的宏观序列',
             'No macro series match the filter'],
        ]) {
            expect(dict).toContain(`"${zh}": "${en}"`);
        }
        // 已经在词典里的那几个（不能重复定义 → TS 会报错）
        for (const zh of ['中国', '美国', '欧元区', '德国', '英国', '日本']) {
            const hits = dict.split(`"${zh}":`).length - 1;
            expect(hits, zh).toBe(1);
        }
    });
});
