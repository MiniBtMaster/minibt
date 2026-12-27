/**
 * 2026-12-27 三项修复行为测试：
 * 1. 热力图范围默认 All；非 All 空范围自动回退 All
 * 2. PI 助手发送按钮英文（→ Send / Send (Enter)）
 * 3. 图表断线消息行英文（按钮之外提醒文本也要翻译）
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { installDom, StubElement } from './dom';
import { setAppLanguage } from '../src/desk/app-language';
import { registerI18nBundle } from '../src/desk/ui-i18n';
import { PHASE8_EN } from '../src/desk/i18n/phase8-dict';
import { CHART_EN } from '../src/desk/i18n/chart-dict';
import { QuotePage } from '../src/desk/quote-page';
import { PiChat } from '../src/desk/pi-chat';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

let offPhase8: (() => void) | null = null;
let offChart: (() => void) | null = null;

beforeEach(() => {
    installDom();
    setAppLanguage('en');
    offPhase8 = registerI18nBundle(PHASE8_EN);
    offChart = registerI18nBundle(CHART_EN);
});

afterEach(() => {
    offPhase8?.(); offPhase8 = null;
    offChart?.(); offChart = null;
    setAppLanguage('zh');
});

describe('热力图范围默认 All', () => {
    it('表格筛选 / 筛选结果为空时自动回退 All；有数据时保留', () => {
        const page: any = Object.create(QuotePage.prototype);
        page.heatmapScope = 'table';
        page.heatmapScopeSelect = { value: 'table' };
        page.grid = { viewRows: [] };
        page.heatmapScreenerSymbols = [];
        page.heatmapDrill = ['x'];
        expect(page._ensureHeatmapScopeAvailable()).toBe(true);
        expect(page.heatmapScope).toBe('all');
        expect(page.heatmapScopeSelect.value).toBe('all');
        expect(page.heatmapDrill).toEqual([]);

        page.heatmapScope = 'table';
        page.grid = { viewRows: [{ symbol: 'A' }] };
        expect(page._ensureHeatmapScopeAvailable()).toBe(false);
        expect(page.heatmapScope).toBe('table');

        page.heatmapScope = 'screener';
        page.heatmapScreenerSymbols = [];
        expect(page._ensureHeatmapScopeAvailable()).toBe(true);
        expect(page.heatmapScope).toBe('all');

        page.heatmapScope = 'screener';
        page.heatmapScreenerSymbols = ['A'];
        expect(page._ensureHeatmapScopeAvailable()).toBe(false);
        expect(page.heatmapScope).toBe('screener');
    });

    it('加载设置时旧状态（如筛选结果）强制回默认 All', () => {
        const page: any = Object.create(QuotePage.prototype);
        page.heatmapScope = 'all';
        page.heatmapScopeSelect = { value: 'all' };
        page.heatmapViews = [];
        page._applyHeatmapState = function (state: any) {
            this.heatmapScope = String(state.scope || 'all');
        };
        page._syncTickerButton = () => undefined;
        page._applySnapshotPolicy = () => undefined;
        page._syncHeatmapStatusSuffixes = () => undefined;
        page._syncHeatmapTemplateUndoButton = () => undefined;
        page._normalizeTemplateUndoStack = () => [];
        page.setSettings({
            quote_heatmap_state: { scope: 'screener', metric: 'amount' },
        });
        expect(page.heatmapScope).toBe('all');
        expect(page.heatmapScopeSelect.value).toBe('all');
    });
});

describe('PI 助手发送按钮英文', () => {
    it('PI 交互页文字按钮显示 → Send / Send (Enter)（不再残留发送）', () => {
        const chat: any = Object.create(PiChat.prototype);
        chat.sendButton = new StubElement('button');
        chat.options = { iconChips: false };
        chat.streaming = false;
        chat._hasDraft = () => true;
        chat._syncSendButton();
        expect(chat.sendButton.textContent).toBe('→ Send');
        expect(chat.sendButton.title).toBe('Send (Enter)');

        chat.streaming = true;
        chat._hasDraft = () => true;
        chat._syncSendButton();
        expect(chat.sendButton.textContent).toBe('▾');
        expect(chat.sendButton.title).toBe(
            'Choose send mode: Queue / Send now / Append');

        chat._hasDraft = () => false;
        chat._syncSendButton();
        expect(chat.sendButton.textContent).toBe('■');
        expect(chat.sendButton.title).toBe('Stop current conversation');
    });
});

describe('图表断线提醒行英文', () => {
    it('提醒文本与重连按钮一起翻译为英文', () => {
        const host = document.createElement('div');
        const page: any = {
            marketDisconnected: {
                reason: '行情连接已断开（行情源未连接）',
                source: 'futures', symbol: 'SHFE.demo',
            },
            cells: [{}],
            options: { symbol: 'SHFE.demo' },
        };
        Object.setPrototypeOf(page, chartPageSharedMethods);
        page._syncMarketDisconnectRow(host, 0);
        const row = host.querySelector('.desk-market-disconnected-row')!;
        expect(row).toBeTruthy();
        expect(row.querySelector('.desk-market-disconnected-text')!.textContent)
            .toBe('Market disconnected · Market connection lost (feed not connected)');
        const button = row.querySelector('.desk-market-disconnected-btn')!;
        expect(button.textContent).toBe('Reconnect');
        expect(button.title).toBe(
            'Reconnect market data source (only retries when clicked)');
    });
});
