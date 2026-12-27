/**
 * 交易账户面板要**跟着行情 / 账户变化刷新**（用户 2026-12-24）
 *
 * 现场（`~/.minibt/desk_account_diag.log`）：
 *   [10:50:52] dock-drawn
 *     cards="静态权益14,216.04账户权益18,534.00持仓盈亏-680.00…"
 *     vals=[pre_balance=14216.04,balance=18672.98,position_profit=-540]
 * → 后端补丁每秒都是新的，卡片文字却一直停在第一帧 ✗
 * 根因：`_renderCards()` 的 `KeyedList.update` **闭包捕获了第一次的 `values`**
 * （`cardList` 只建一次 → update 也是那一次 → 永远读旧值）
 *
 * 还有：持仓从 1 手变 2 手时，持仓表要跟着更新 ✓
 */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

const FIELDS = [
    { key: 'pre_balance', title: '静态权益' },
    { key: 'balance', title: '账户权益' },
    { key: 'position_profit', title: '持仓盈亏' },
];

function positions(volume: number): any {
    return {
        columns: ['合约', '买卖', '总仓', '可用'],
        rows: [['DCE.pp2701', '卖', String(volume), String(volume)]],
        raw: [{ symbol: 'DCE.pp2701', side: '卖', volume }],
        total: 1,
    };
}

async function makeDock(): Promise<any> {
    installDom();
    const { AccountDock } = await import('../src/desk/account-dock');
    const { flushFrames } = await import('../src/desk/schedule-frame');
    const sent: Array<[string, unknown]> = [];
    const dock: any = new AccountDock((cmd: string, payload?: unknown) => {
        sent.push([cmd, payload]);
    });
    dock.sent = sent;
    dock.flush = flushFrames;
    return dock;
}

function cardText(dock: any, index: number): string {
    const cards = dock.element.querySelectorAll('.desk-dock-card');
    return String(cards[index]?.textContent || '');
}

function rows(dock: any): string[] {
    return dock.element.querySelectorAll('.desk-dock-tr')
        .map((node: any) => String(node.textContent || ''));
}

/** 持仓那一行的**每一格**文本（避开控制台编码问题 ✓） */
function positionCells(dock: any): string[] {
    const tr = dock.element.querySelectorAll('.desk-dock-tr')
        .find((node: any) =>
            String(node.textContent || '').includes('DCE.pp2701'));
    if (!tr) return [];
    return tr.children.map((child: any) => String(child.textContent || ''));
}

describe('交易账户面板：卡片 / 持仓表要随数据刷新', () => {
    it('第二次补丁的「账户权益 / 持仓盈亏」要写进卡片（不再停在第一帧）✓',
        async () => {
            const dock = await makeDock();
            dock.setAccount({
                type: 'account', key: 'real', fields: FIELDS,
                values: { pre_balance: 14216.04, balance: 18534,
                    position_profit: -680 },
                tables: { positions: positions(1) },
            });
            dock.flush();
            expect(cardText(dock, 1)).toContain('18,534.00');
            expect(cardText(dock, 2)).toContain('-680.00');

            dock.setAccount({
                type: 'account', key: 'real', fields: FIELDS,
                values: { pre_balance: 14216.04, balance: 18672.99,
                    position_profit: -540.5 },
                tables: { positions: positions(1) },
            });
            dock.flush();
            expect(cardText(dock, 1)).toContain('18,672.99');
            expect(cardText(dock, 2)).toContain('-540.50');
            // 静态权益没变 → 也不能被写错 ✓
            expect(cardText(dock, 0)).toContain('14,216.04');
        });

    it('持仓 1 手 → 2 手：表格行要更新 ✓', async () => {
        const dock = await makeDock();
        dock.setAccount({
            type: 'account', key: 'real', fields: FIELDS,
            values: { pre_balance: 14216.04, balance: 18534,
                position_profit: -680 },
            tables: { positions: positions(1) },
        });
        dock.flush();
        expect(positionCells(dock)).toEqual(
            ['DCE.pp2701', '卖', '1', '1']);

        dock.setAccount({
            type: 'account', key: 'real', fields: FIELDS,
            values: { pre_balance: 14216.04, balance: 18534,
                position_profit: -680 },
            tables: { positions: positions(2) },
        });
        dock.flush();
        expect(positionCells(dock)).toEqual(
            ['DCE.pp2701', '卖', '2', '2']);
    });

    it('切换账户（key 变了）→ 卡片 + 表格都换成新账户的数据 ✓',
        async () => {
            const dock = await makeDock();
            dock.setCatalog?.({
                items: [
                    { key: 'kq', label: '快期模拟', available: true },
                    { key: 'real', label: 'TqAccount', available: true },
                ],
                active: 'kq',
            });
            dock.setAccount({
                type: 'account', key: 'kq', fields: FIELDS,
                values: { pre_balance: 100000, balance: 100000,
                    position_profit: 0 },
                tables: { positions: positions(0) },
            });
            dock.flush();
            expect(cardText(dock, 1)).toContain('100,000.00');

            dock.setAccount({
                type: 'account', key: 'real', fields: FIELDS,
                values: { pre_balance: 14216.04, balance: 18672.99,
                    position_profit: -540.5 },
                tables: { positions: positions(2) },
            });
            dock.flush();
            expect(cardText(dock, 1)).toContain('18,672.99');
            expect(positionCells(dock).slice(2)).toEqual(['2', '2']);
        });

    it('卡片渲染抛错也不能挡住持仓表刷新 ✓', async () => {
        const dock = await makeDock();
        dock._renderCards = () => {
            throw new Error('boom');
        };
        dock.setAccount({
            type: 'account', key: 'real', fields: FIELDS,
            values: { pre_balance: 1, balance: 2, position_profit: 0 },
            tables: { positions: positions(3) },
        });
        dock.flush();
        expect(positionCells(dock)).toEqual(
            ['DCE.pp2701', '卖', '3', '3']);
    });

    it('源码：`_renderCards` 的 update 不再闭包旧 values ✓', async () => {
        const { readFileSync } = await import('node:fs');
        const src = readFileSync('src/desk/account-dock.ts', 'utf8')
            .replace(/\r\n/g, '\n');
        const start = src.indexOf('private _renderCards(');
        const block = src.slice(start, src.indexOf('private _renderAccounts(', start));
        expect(block).not.toContain('const raw = values[field.key];');
        expect(block).toContain("(this.payload.values || {}) as Record");
    });
});
