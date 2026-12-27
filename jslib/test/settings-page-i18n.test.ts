/**
 * Phase 1：设置页 12 个子页中英双语覆盖 ✓
 *
 * 做法：构造 SettingsPage（真实渲染逻辑）→ 遍历所有子页收集文本 / title /
 * placeholder → 用 `translateUiText`（已注册 SETTINGS_EN 页面词典 + UI_EN）
 * 模拟 en 下的 DOM 翻译 → 断言：
 *  - en：所有文本 / 属性都不再含中文（专有名词 / 白名单除外），且不为空；
 *  - zh：保持原中文；
 *  - 动态状态（worker / info sources / alerts / sim / equity）与自定义主题、
 *    工具默认值、空状态等分支都被覆盖。
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';
import { setAppLanguage } from '../src/desk/app-language';
import { translateUiText } from '../src/desk/ui-i18n';
import { registerUiEnBundle } from '../src/desk/ui-i18n-client';
import { SETTINGS_EN } from '../src/desk/i18n/settings-dict';
import { setLazyEnDict } from '../src/desk/i18n/en-dict-global';

// ★ 设置页英文词典已拆到懒加载包 `desk-settings-en.js`：单测直接预置共享全局 ✓
registerUiEnBundle(SETTINGS_EN);
setLazyEnDict('settings', SETTINGS_EN);

const KEYS = [
    'files', 'personal', 'info-sources', 'alerts', 'feeds', 'worker',
    'risk', 'about', 'sim', 'pi-assistant', 'editor-shortcuts',
    'chart-config',
];

const CJK = /[\u4e00-\u9fff]/;

/** en 下允许保留的中文（专有名词 / 用户数据 / 后端原文） */
const EN_ALLOW = [
    /finnhub/i,
    /^HTTP 401/,
    /^last fail raw$/,
    /^test title$/,
    /^rb2601$/,
    /^进程崩溃$/,
    /进程崩溃/, // 后端 worker reason 原文（后端消息 Phase 9 收口）
];

function collect(el: any, out: Set<string>): void {
    if (!el || typeof el !== 'object') return;
    const tag = String(el.tagName || '').toLowerCase();
    const own = typeof el._text === 'string' ? el._text : '';
    if (own && tag !== 'style' && tag !== 'script') out.add(own);
    for (const prop of ['title', 'placeholder']) {
        const value = el[prop];
        if (typeof value === 'string' && value.trim()) {
            out.add(`@${prop}:${value}`);
        }
    }
    for (const child of el.children || []) collect(child, out);
}

function splitAttr(raw: string): { attr: string; text: string } {
    if (raw.startsWith('@')) {
        const at = raw.indexOf(':');
        return { attr: raw.slice(0, at), text: raw.slice(at + 1) };
    }
    return { attr: '', text: raw };
}

function samplePayloads(): {
    values: Record<string, unknown>;
    rules: Array<Record<string, unknown>>;
    sources: Array<Record<string, unknown>>;
} {
    const rules = [
        { id: 'trade_reject', source: '交易', label: '拒单 / 下单失败', desc: '保证金不足、平仓超量、被柜台拒绝 —— 最需要立刻知道的一条', level: 'warning', enabled: true, min_interval: 0 },
        { id: 'trade_fill', source: '交易', label: '成交回报', desc: '成交 / 部分成交（做日内的话建议开，长线可以关）', level: 'info', enabled: false, min_interval: 0 },
        { id: 'price_alert', source: '预警', label: '价格 / 指标预警', desc: '预警中心里「到价 / 上穿下穿 / 指标信号」命中', level: 'info', enabled: true, min_interval: 0 },
        { id: 'data_stale', source: '行情', label: '行情停更 / 断线', desc: '交易时段里 K 线 N 秒没更新（登录掉线最常见）', level: 'warning', enabled: true, min_interval: 600 },
        { id: 'task_error', source: '定时任务', label: '定时任务失败', desc: '不看界面也能知道任务挂了（推送里带错误原文）', level: 'warning', enabled: true, min_interval: 0 },
        { id: 'position_risk', source: '持仓', label: '持仓浮亏超阈值', desc: '单个持仓浮亏占市值超过阈值（默认 5%）—— 该减仓时提醒你', level: 'warning', enabled: true, min_interval: 1800, threshold: 5, threshold_label: '浮亏占市值', threshold_unit: '%' },
        { id: 'order_stale', source: '交易', label: '挂单超时未成交', desc: '限价单挂了 N 分钟还没成交（默认 10 分钟）', level: 'info', enabled: false, min_interval: 0, threshold: 10, threshold_label: '等待时长', threshold_unit: '分钟' },
        { id: 'login_lost', source: '交易', label: '交易连接掉线', desc: '天勤 / 富途从「已连接」变成断开（下单会失败，先提醒你）', level: 'warning', enabled: true, min_interval: 300 },
        { id: 'strategy_live', source: '策略', label: '策略实盘启停', desc: '启动 / 停止策略实盘时推一条（确认"到底有没有跑起来"）', level: 'info', enabled: true, min_interval: 0 },
        { id: 'strategy_error', source: '策略', label: '策略实盘异常', desc: '子进程报错 / 异常退出 / 启动失败（带错误原文）', level: 'warning', enabled: true, min_interval: 60 },
        { id: 'strategy_drawdown', source: '策略', label: '策略回撤超阈值', desc: '实盘净值回撤超过阈值（默认 10%，需要账户有净值数据）', level: 'warning', enabled: false, min_interval: 3600, threshold: 10, threshold_label: '回撤', threshold_unit: '%' },
        { id: 'backtest_done', source: '策略', label: '回测完成', desc: '单策略回测跑完推一条（长回测时可以去干别的）', level: 'info', enabled: false, min_interval: 0 },
        { id: 'optimize_done', source: '策略', label: '参数优化完成', desc: '参数优化 / 网格搜完推一条（带最优组的核心指标）', level: 'info', enabled: false, min_interval: 0 },
        { id: 'news_macro', source: '资讯', label: '重要宏观临近', desc: '财经日历里「重要」事件 N 分钟内开始（默认 15 分钟）', level: 'info', enabled: false, min_interval: 0, threshold: 15, threshold_label: '提前', threshold_unit: '分钟' },
        { id: 'news_keyword', source: '资讯', label: '自选 / 持仓相关新闻', desc: '快讯 / 要闻里命中自选或持仓的标题（同一 条只推一次）', level: 'info', enabled: false, min_interval: 0 },
        { id: 'system_error', source: '系统', label: '后台异常', desc: '刷新失败 / 索引重建失败等内部错误', level: 'error', enabled: false, min_interval: 300 },
        { id: 'external_signal', source: '外部', label: '外部信号', desc: '外部脚本 / 交易系统通过本机回环 webhook 推送的信号', level: 'info', enabled: true, min_interval: 0 },
    ];
    const sources = [
        { name: 'sina', label: '新浪财经', kinds: ['news'], billing: 'free', enabled: true, healthy: true, last_ok: 1700000000, latency_ms: 120, api_key_set: false },
        { name: 'cls', label: '财联社', kinds: ['news'], billing: 'free', enabled: true, healthy: true, last_ok: 0, latency_ms: 0, api_key_set: false },
        { name: 'fh', label: 'Finnhub', kinds: ['news', 'calendar'], billing: 'free', enabled: false, healthy: false, last_error: 'HTTP 401', requires_key: true, api_key_set: true, api_key_hint: '••••abcd' },
        { name: 'announcements', label: '公告（东财 / 巨潮 / 交易所）', kinds: ['events'], billing: 'free', enabled: true, healthy: true, last_ok: 1700000000, api_key_set: false },
        { name: 'earnings', label: '财报披露', kinds: ['events'], billing: 'free', enabled: true, healthy: true, last_ok: 1700000000, api_key_set: false },
        { name: 'corporate_actions', label: '公司行动', kinds: ['events'], billing: 'free', enabled: true, healthy: true, last_ok: 1700000000, api_key_set: false },
    ];
    const values = {
        app_theme: 'graphite', app_lang: 'zh', theme_accent: '#123456',
        info_history_days: 60,
        drawing_tool_defaults: {
            TrendLine: { color: '#ff0000', lineStyle: 2, width: 2, params: { extendRight: true } },
        },
        drawing_defaults: { lineColor: '#1E80F0', lineStyle: 0, width: 4, opacity: 1, fillOpacity: 1 },
        pi_max_ui_messages: 600, pi_stream_paint_ms: 80, editor_keymap: 'vscode',
    };
    return { values, rules, sources };
}

async function buildPage(empty = false) {
    const { SettingsPage } = await import('../src/desk/settings-page');
    const panel = await import('../src/desk/settings-chart-panel');
    const pages = await import('../src/desk/settings-pages-panel');
    const simPanel = await import('../src/desk/settings-sim-panel');
    const { values, rules, sources } = samplePayloads();
    const page = new SettingsPage({
        theme: 'dark', version: '1.2.3', values,
        onSetting: () => undefined, onCommand: () => undefined,
        onToast: () => undefined,
    });
    // 图表配置 / 图表颜色子页已拆为懒加载 chunk：i18n 测试直接预置渲染器
    (page as any)._chartRenderers = {
        chartConfig: panel.renderChartConfig,
        chartColors: panel.renderChartColors,
    };
    (page as any)._pageRenderers = {
        sim: simPanel.renderSim,
        alerts: pages.renderAlerts,
        infoSources: pages.renderInfoSources,
    };
    if (empty) {
        page.setInfoStatus({ installed: false, cache: {}, sources: [] } as any);
        page.setWorkerStatus({ mode: 'thread', overall: 'starting', workers: {} } as any);
        page.setSim({} as any);
        return page;
    }
    page.setInfoStatus({
        installed: true, version: '1.17.0',
        cache: { news: 12, calendar: 3, last_fetch: 1700000000, retention_days: 60 },
        sources,
    } as any);
    page.setNotify({
        config: {
            xtuis: { enabled: true, token: 'tok', url: '' },
            wecom: { webhook: 'https://x' },
            email: { host: 'smtp.qq.com', port: 465, user: 'u@qq.com', to: 't@qq.com' },
            webhook: { url: 'https://y', template: '{}' },
        },
        last_error: 'last fail raw',
        history: [{ at: 1700000000, title: 'test title', results: [{ channel: 'wecom', ok: true }] }],
        alert_rules: rules,
        alert_settings: {
            quiet: { enabled: true, start: '23:00', end: '08:00', allow_level: 'error' },
            digest: { enabled: true, at: '16:00' },
            keywords: ['降息', '抛储'],
        },
    } as any);
    page.setEquity({
        stats: {
            points_list: [[1, 100000], [2, 100100]],
            current: 100100, peak: 101000, drawdown: 0.9,
            max_drawdown: 1.2, today_pnl: 12,
        },
    } as any);
    page.setWorkerStatus({
        mode: 'process', overall: 'ok',
        workers: {
            indicators: { status: 'ok', pid: 123, pending: 1, restarts: 0, alive: true },
            strategy: { status: 'down', alive: false, reason: '进程崩溃' },
        },
    } as any);
    page.setSim({
        settings: { initial_cash: 100000, fee_mode: 'percent', fee_value: 0.5 },
        summary: { balance: 100100, realized: 120, commission: 3.5, trades: 5, closes: 3, wins: 2 },
        equity: [[1, 100000], [2, 100100]],
        series: [{ name: 'rb2601', color: '#2962ff', points: [['1', 10], ['2', -5]] }],
        table: {
            columns: ['品种', '交易次数', '平仓次数', '胜率', '平仓盈亏', '手续费', '净盈亏'],
            rows: [['rb2601', '5', '3', '66.7%', '120.00', '3.50', '116.50']],
        },
    } as any);
    return page;
}

function dumpPage(page: any, key: string): string[] {
    page.show(key);
    const set = new Set<string>();
    collect(page.element, set);
    return [...set];
}

function translateCollected(rawList: string[]): Array<{ attr: string; source: string; out: string }> {
    return rawList.map((raw) => {
        const { attr, text } = splitAttr(raw);
        return { attr, source: text, out: translateUiText(text) };
    });
}

describe('Phase 1：设置页中英双语 ✓', () => {
    let previousLang: string | undefined;
    beforeEach(() => {
        installDom();
        (StubElement.prototype as any).getContext = () => null;
        previousLang = (globalThis as any).__deskI18nState?.lang;
        // 注意：不清空 __deskUiEnBundles —— settings-page 只在首次 import 时注册词典 ✓
    });
    afterEach(() => {
        if (previousLang === undefined) delete (globalThis as any).__deskI18nState?.lang;
        else setAppLanguage(previousLang);
    });

    it('en：12 个子页（含动态状态）全部为英文，无中文残留', async () => {
        setAppLanguage('en');
        const page = await buildPage(false);
        const leftovers: string[] = [];
        const emptyOut: string[] = [];
        for (const key of KEYS) {
            for (const item of translateCollected(dumpPage(page, key))) {
                const { attr, source, out } = item;
                const allow = EN_ALLOW.some((re) => re.test(source) || re.test(out));
                if (CJK.test(out) && !allow) {
                    leftovers.push(`${key} ${attr} ${JSON.stringify(source)} → ${JSON.stringify(out)}`);
                }
                if (attr === '@placeholder' && !out.trim()) emptyOut.push(`${key}:${source}`);
            }
        }
        const pageEmpty = await buildPage(true);
        for (const key of KEYS) {
            for (const item of translateCollected(dumpPage(pageEmpty, key))) {
                if (CJK.test(item.out)
                    && !EN_ALLOW.some((re) => re.test(item.out))) {
                    leftovers.push(`empty:${key} ${item.attr} ${JSON.stringify(item.source)} → ${JSON.stringify(item.out)}`);
                }
            }
        }
        const { SettingsPage } = await import('../src/desk/settings-page');
        const pages = await import('../src/desk/settings-pages-panel');
        const simPanel = await import('../src/desk/settings-sim-panel');
        const fixed = new SettingsPage({
            theme: 'dark', values: { app_lang: 'zh' },
            onSetting: () => undefined, onCommand: () => undefined,
        });
        (fixed as any)._pageRenderers = {
            sim: simPanel.renderSim,
            alerts: pages.renderAlerts,
            infoSources: pages.renderInfoSources,
        };
        fixed.setSim({
            settings: { initial_cash: 50000, fee_mode: 'fixed', fee_value: 5 },
            summary: {}, equity: [], series: [], table: {},
        } as any);
        for (const item of translateCollected(dumpPage(fixed, 'sim'))) {
            if (CJK.test(item.out)) {
                leftovers.push(`fixed:sim ${item.attr} ${JSON.stringify(item.source)} → ${JSON.stringify(item.out)}`);
            }
        }
        expect(emptyOut).toEqual([]);
        expect(leftovers).toEqual([]);
    });

    it('zh：保持原中文（不出现英文整句），关键中文文案仍在', async () => {
        setAppLanguage('zh');
        const page = await buildPage(false);
        const out = new Set<string>();
        for (const key of KEYS) {
            for (const raw of dumpPage(page, key)) out.add(splitAttr(raw).text);
        }
        const all = [...out].join('\n');
        expect(all).toContain('设置');
        expect(all).toContain('个性化');
        expect(all).toContain('个性化');
        expect(all).toContain('资讯数据源');
        expect(all).toContain('告警规则（哪些事要推手机）');
        expect(all).toContain('交易（4）');
        expect(all).toContain('状态：运行中 · PID：123 · 待处理：1 · 重启次数：0');
        expect(all).toContain('当前 100100 · 峰值 101000 · 回撤 0.9% · 近 30 天最大回撤 1.2% · 今日 +12');
        expect(all).toContain('图表配置');
        // 不应整句变成英文
        expect(all).not.toContain('Personalization');
        expect(all).not.toContain('Alert Rules');
    });

    it('en：动态数据行（来源 / 告警 / worker / tool default）逐条英文', async () => {
        setAppLanguage('en');
        const page = await buildPage(false);
        const texts = new Set<string>();
        for (const key of ['info-sources', 'alerts', 'worker', 'chart-config']) {
            for (const item of translateCollected(dumpPage(page, key))) {
                texts.add(item.out);
            }
        }
        const all = [...texts].join('\n');
        expect(all).toContain('Installed 1.17.0 ·');
        expect(all).toContain('News 12 · Calendar 3');
        expect(all).toContain('Type: news');
        expect(all).toContain('Never fetched');
        expect(all).toContain('Finnhub (error)');
        expect(all).toContain('API Key: set (••••abcd)');
        expect(all).toContain('Alert Rules');
        expect(all).toContain('Status: Running · PID: 123 · Pending: 1 · Restarts: 0');
        expect(all).toContain('Default · Trend Line');
        expect(all).toContain('Default Line Style');
        expect(all).toContain('Saved per-tool defaults (1): TrendLine');
        expect(all).toContain('Trend Line default color');
    });
});