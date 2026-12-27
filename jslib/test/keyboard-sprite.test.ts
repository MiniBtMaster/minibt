import { describe, expect, it, vi } from 'vitest';
import { KeyboardSprite } from '../src/desk/keyboard-sprite';
import { StubElement, installDom } from './dom';

describe('KeyboardSprite', () => {
    it('忽略旧搜索词的迟到结果，避免闪现“没有匹配项”', () => {
        installDom();
        (StubElement.prototype as unknown as {focus: () => void}).focus =
            () => undefined;
        (StubElement.prototype as unknown as {
            scrollIntoView: () => void;
        }).scrollIntoView = () => undefined;
        const picked: string[] = [];
        const sprite = new KeyboardSprite({
            onPick: (item) => picked.push(item.key),
        });
        sprite.open('');
        // 旧查询（KDJ）的结果迟到：当前 queryText 已是空串 → 丢弃
        sprite.setResults([{kind: 'indicator', key: 'KDJ', label: 'KDJ'}],
            '', 'KDJ');
        const input = document.body.querySelector(
            '.desk-sprite-input') as unknown as StubElement;
        input.dispatch('keydown', {key: 'Enter'});
        expect(picked).toEqual([]);
        // 当前查询结果正常显示 / 选中
        sprite.setResults([{kind: 'indicator', key: 'RSI', label: 'RSI'}],
            '', '');
        input.dispatch('keydown', {key: 'Enter'});
        expect(picked).toEqual(['RSI']);
    });

    it('关闭后再收到结果不重建 DOM', () => {
        installDom();
        (StubElement.prototype as unknown as {focus: () => void}).focus =
            () => undefined;
        (StubElement.prototype as unknown as {
            scrollIntoView: () => void;
        }).scrollIntoView = () => undefined;
        const sprite = new KeyboardSprite({onPick: vi.fn()});
        sprite.open('');
        sprite.close();
        sprite.setResults([{kind: 'indicator', key: 'KDJ', label: 'KDJ'}],
            '', '');
        expect(document.body.querySelector('.desk-sprite')).toBeNull();
    });
});
