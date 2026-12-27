/** 全站英文 UI 翻译层（中文源文案 → 英文 + 动态模式 + DOM 接线）✓ */
import { afterEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';
import { setAppLanguage } from '../src/desk/app-language';
import { UI_EN, translateUiText } from '../src/desk/ui-i18n';

const APP = readFileSync('src/desk/app.ts', 'utf8');

describe('UI English translation layer', () => {
    afterEach(() => { setAppLanguage('zh'); });

    it('translates common navigation / chart / settings phrases in English mode', () => {
        installDom();
        setAppLanguage('en');
        expect(translateUiText('首页')).toBe('Home');
        expect(translateUiText('设置')).toBe('Settings');
        expect(translateUiText('周期')).toBe('Interval');
        expect(translateUiText(' 关闭 ')).toBe(' Close ');
        expect(translateUiText('本地图表')).toBe('Local Chart');
        expect(translateUiText('1分')).toBe('1m');
        expect(translateUiText('确定')).toBe('OK');
        expect(translateUiText('恢复默认')).toBe('Restore Defaults');
        // 已经是英文 / 数字 / 代码文本 → 原样返回
        expect(translateUiText('SHFE.rb2601')).toBe('SHFE.rb2601');
        expect(translateUiText('MA20')).toBe('MA20');
    });

    it('translates dynamic status / count / countdown messages', () => {
        installDom();
        setAppLanguage('en');
        expect(translateUiText('非交易时段 / 休市，暂无新行情 · 53秒后自动关闭'))
            .toBe('Market closed / non-trading hours. No new market data. · Auto-close in 53s');
        expect(translateUiText('128 行')).toBe('128 rows');
        expect(translateUiText('12 秒')).toBe('12s');
        expect(translateUiText('行情已 120 秒无更新（休市 / 断线？）'))
            .toBe('No market update for 120s (market closed / disconnected?)');
        // zh 默认不改写
        setAppLanguage('zh');
        expect(translateUiText('首页')).toBe('首页');
        expect(translateUiText('128 行')).toBe('128 行');
    });

    it('contains broad desk UI coverage and app wires DOM observer + language refresh', () => {
        for (const phrase of ['首页', '设置', '指标', '画线', '回测', '回放',
            '预警', '登录', '行情报价', '已连接', '未连接', '导出', '删除']) {
            expect(UI_EN[phrase], phrase).toBeTruthy();
        }
        expect(APP).toContain('installDomI18n');
        expect(APP).toContain('refreshDomLanguage');
        expect(APP).toContain("key === 'app_lang'");
    });
});
