import { describe, expect, it } from 'vitest';
import {
    drawingMenuText, normalizeDrawingMenuLanguage, setDrawingMenuLanguage,
} from '../src/context-menu/language';

describe('画线右键菜单翻译', () => {
    it('默认中文，英文恢复原版文案', () => {
        setDrawingMenuLanguage(undefined);
        expect(normalizeDrawingMenuLanguage(undefined)).toBe('zh');
        expect(drawingMenuText('lineColor', 'Line Color')).toBe('线条颜色');
        expect(drawingMenuText('lineStyle', 'Line Style')).toBe('线条样式');
        expect(drawingMenuText('DeleteDrawing', 'Delete Drawing')).toBe('删除画线');
        expect(drawingMenuText('Opacity', 'Opacity')).toBe('透明度');
        expect(drawingMenuText('Solid', 'Solid')).toBe('实线');
        // 更多画线工具颜色项（仓位 / 矩形 / 斐波那契 / 测量 / 通道 / 江恩）
        expect(drawingMenuText('profitFillColor', 'Profit Fill Color'))
            .toBe('盈利填充颜色');
        expect(drawingMenuText('lossFillColor', 'Loss Fill Color'))
            .toBe('亏损填充颜色');
        expect(drawingMenuText('profitLineColor', 'Profit Line Color'))
            .toBe('盈利线条颜色');
        expect(drawingMenuText('lossLineColor', 'Loss Line Color'))
            .toBe('亏损线条颜色');
        expect(drawingMenuText('textColor', 'Text Color')).toBe('文字颜色');
        expect(drawingMenuText('fillColor', 'Fill Color')).toBe('填充颜色');
        expect(drawingMenuText('backgroundColor', 'Background Color'))
            .toBe('背景颜色');
        expect(drawingMenuText('highlightColor', 'Highlight Color'))
            .toBe('高亮颜色');
        setDrawingMenuLanguage('en');
        expect(drawingMenuText('lineColor', 'Line Color')).toBe('Line Color');
        expect(drawingMenuText('lineStyle', 'Line Style')).toBe('Line Style');
        expect(drawingMenuText('DeleteDrawing', 'Delete Drawing')).toBe('Delete Drawing');
        expect(drawingMenuText('Opacity', 'Opacity')).toBe('Opacity');
        expect(drawingMenuText('Solid', 'Solid')).toBe('Solid');
        expect(drawingMenuText('profitFillColor', 'Profit Fill Color'))
            .toBe('Profit Fill Color');
        expect(drawingMenuText('textColor', 'Text Color'))
            .toBe('Text Color');
        expect(drawingMenuText('highlightColor', 'Highlight Color'))
            .toBe('Highlight Color');
        setDrawingMenuLanguage('zh');
    });
});
