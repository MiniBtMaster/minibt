/**
 * 交易价格框：留空 = 市价，placeholder 继续显示**最新价** ✓
 *
 * 用户 2026-11-24：价格框原来默认用 placeholder 显示最新价；手动删除价格后
 * 输入框空了，但 placeholder 不再跟着行情更新。根因是 `touched=true` 后
 * 再也没有恢复；这里验证「删空 → 重新跟随最新价」。
 */
import { beforeEach, describe, expect, it } from 'vitest';

import { buildReplayTicket } from '../src/desk/replay-ticket';
import { installDom } from './dom';

interface PriceInput {
    value: string;
    placeholder: string;
    dispatch: (name: string, event?: Record<string, unknown>) => void;
}

beforeEach(() => {
    installDom();
});

function makeTicket() {
    return buildReplayTicket({
        onOrder: () => { /* no-op */ },
        onAction: () => { /* no-op */ },
    });
}

describe('ReplayTicket price placeholder', () => {
    it('keeps following latest price after the input is cleared', () => {
        const ticket = makeTicket();
        const price = ticket.element.querySelector(
            '.desk-local-ticket-price') as unknown as PriceInput;

        ticket.setPrice(3500.5);
        expect(price.placeholder).toBe('3500.5');

        // 用户手动输入 → 不再覆盖 ✓
        price.value = '3550';
        price.dispatch('input');
        ticket.setPrice(3600.5);
        expect(price.placeholder).toBe('3500.5');

        // 删空 → 立刻恢复 placeholder，并继续跟随最新价 ✓
        price.value = '';
        price.dispatch('input');
        expect(price.placeholder).toBe('3600.5');
        ticket.setPrice(3700.5);
        expect(price.placeholder).toBe('3700.5');
        expect(ticket.priceValue()).toBe(0);     // 空 = 市价 ✓
    });
});
