// 9.7 N1 资讯多源接线护栏：注册表 / 统一事件 / 来源状态 / 设置页启停 ✓
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const app = readFileSync('src/desk/app.ts', 'utf8');
const info = readFileSync('src/desk/info-page.ts', 'utf8');
const settings = readFileSync('src/desk/settings-page.ts', 'utf8')
    + readFileSync('src/desk/settings-pages-panel.ts', 'utf8');
const sources = readFileSync('../minibt/desk/info/sources.py', 'utf8');
const commands = readFileSync('../minibt/desk/commands_info.py', 'utf8');
const providers = readFileSync('../minibt/desk/info/providers.py', 'utf8');
const cache = readFileSync('../minibt/desk/info/cache.py', 'utf8');
const service = readFileSync('../minibt/desk/info/service.py', 'utf8');
const symbolInfo = readFileSync('src/desk/symbol-info.ts', 'utf8');
const prefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');
const chartPage = readFileSync('src/desk/chart-page.ts', 'utf8');
const localChart = readFileSync('src/desk/local-chart-page.ts', 'utf8');
const chartShared = readFileSync('src/desk/chart-page-shared.ts', 'utf8');

describe('资讯多源注册表（9.7 N1）', () => {
    it('后端注册表 / 统一 Event / 去重 / 配置命令', () => {
        expect(sources).toContain('class InfoSource');
        expect(sources).toContain('class AkshareFlashSource');
        expect(sources).toContain('class AkshareCalendarSource');
        expect(sources).toContain('def make_news_event');
        expect(sources).toContain('def make_calendar_event');
        expect(sources).toContain('def dedupe_events');
        expect(sources).toContain('def fetch_calendar_events');
        expect(sources).toContain('def fetch_news_events');
        expect(sources).toContain('def set_source_config');
        expect(sources).toContain('def status_items');
        expect(sources).toContain("'sina'");
        expect(sources).toContain("'cls'");
        expect(sources).toContain("'ws'");
        expect(sources).toContain("'baidu'");
        expect(providers).toContain('fetch_calendar_events');
        expect(providers).toContain('fetch_news_events');
        expect(cache).toContain('source_ids');
        expect(cache).toContain('importance_level');
        expect(commands).toContain('def _on_info_sources');
        expect(commands).toContain('def _on_source_config');
        expect(commands).toContain("'info_sources': '_on_info_sources'");
        expect(commands).toContain("'source_config': '_on_source_config'");
    });

    it('前端：来源状态提示 + 设置页启停', () => {
        expect(app).toContain("case 'info_sources':");
        expect(info).toContain('sourceStatus');
        expect(info).toContain("type === 'info_sources'");
        expect(info).toContain('数据源');
        expect(settings).toContain('infoSources');
        expect(settings).toContain('source_config');
        expect(settings).toContain('独立来源');
        expect(settings).toContain('info_sources');
    });

    it('N2：筛选条 / 来源多选 / 日历双栏 / 窄屏堆叠', () => {
        expect(info).toContain('desk-info-filters');
        expect(info).toContain('data-info-filter="region"');
        expect(info).toContain('data-info-filter="importance"');
        expect(info).toContain('data-info-filter="category"');
        expect(info).toContain('data-info-source');
        expect(info).toContain('newsSources');
        expect(info).toContain('calendarSources');
        expect(info).toContain('_renderFilterBar');
        expect(info).toContain('_renderSideFlash');
        expect(info).toContain('desk-info-body');
        expect(info).toContain('desk-info-side');
        expect(info).toContain("range === 'custom'");
        expect(info).toContain('only_watchlist');
        const css = readFileSync('src/desk/desk.css', 'utf8');
        expect(css).toContain('.desk-info-filters');
        expect(css).toContain('.desk-info-body.dual');
        expect(css).toContain('@media (max-width: 900px)');
        expect(service).toContain('def _row_region_hit');
        expect(service).toContain('def _row_importance_hit');
        expect(service).toContain('def _row_category_hit');
        expect(commands).toContain('only_watchlist');
        expect(commands).toContain("payload.get('from')");
    });

    it('N3：API Key 管理 / 个股事件联动 / 本地历史保留', () => {
        expect(settings).toContain('数据源 API Key');
        expect(settings).toContain("type = 'password'");
        expect(settings).toContain('clear_key');
        expect(settings).toContain('历史保留天数');
        expect(settings).toContain('info_history_days');
        expect(symbolInfo).toContain('info_symbol_events');
        expect(symbolInfo).toContain('_renderEvents');
        expect(symbolInfo).toContain('desk-symbol-events');
        expect(symbolInfo).toContain('相关事件');
        expect(app).toContain('this.symbolInfoPage?.apply(patch)');
        expect(cache).toContain('def retention_days');
        expect(cache).toContain('def prune');
        expect(service).toContain('def prune_history');
        expect(service).toContain('def _symbol_event');
        expect(prefs).toContain('info_history_days');
        const css = readFileSync('src/desk/desk.css', 'utf8');
        expect(css).toContain('.desk-symbol-event');
    });

    it('N4：图表事件 marker 对齐 / 重要度 / 可开关 + 告警联动', () => {
        expect(chartShared).toContain('_symbolEventBarTime');
        expect(chartShared).toContain('dayBars');
        for (const page of [chartPage, localChart]) {
            expect(page).toContain('_symbolEventBarTime(dayBars');
            expect(page).toContain("badge.classList.add(`imp-${level}`)");
            expect(page).toContain('badge.dataset.importance = level');
            expect(page).toContain("this._cellSnapshot(0).events");
            expect(page).toContain('row.text || row.title');
        }
        const css = readFileSync('src/desk/desk.css', 'utf8');
        expect(css).toContain('.desk-cal-badge.imp-high');
        expect(css).toContain('.desk-cal-badge.imp-medium');
        // 事件图标 / 数量角标最外层圆形描边：主题色（支持透明度）✓
        expect(css).toContain('box-shadow: 0 0 0 2px var(--desk-accent-bg)');
        expect(css).toContain('border: 1.5px solid var(--desk-accent-bg)');
        const appPy = readFileSync('../minibt/desk/app.py', 'utf8')
            + readFileSync('../minibt/desk/commands_alert.py', 'utf8');
        expect(appPy).toContain("row.get('importance_level')");
        expect(appPy).toContain("row.get('source')");
    });
});
