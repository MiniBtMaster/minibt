/** 高级告警：多条件组合（AND / OR）弹窗回填与提交 ✓ */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

describe('AlertDialog 高级告警：多条件组合 ✓', () => {
    it('setAlert 回填附加条件与条件关系，提交 payload 带 conditions / cond_logic ✓', async () => {
        installDom();
        const { AlertDialog } = await import('../src/panels/alert-dialog');
        const dialog = new AlertDialog({ symbol: 'SHFE.rb2601', price: 100 });
        const created: any[] = [];
        dialog.onCreateCallback = (payload: any) => created.push(payload);
        dialog.setAlert({
            id: 9, symbol: 'SHFE.rb2601', price: 105, cross: '上穿',
            action: 'buy', qty: 2, message: '组合',
            conditions: [
                { kind: 'price', price: 120, cross: '下穿' },
                { kind: 'indicator_line', line_key: 'MA20',
                    line_label: 'MA20', indicator_label: 'MA',
                    price: 110, cross: '上穿' },
            ],
            cond_logic: 'or',
        });
        dialog.setEditing(true);
        const extraBox = dialog.element.querySelector('.pylc-al-extra') as any;
        expect(extraBox.children.length).toBe(2);
        const logicOn = dialog.element.querySelectorAll('.pylc-al-chip')
            .find((node) => String(node.textContent).includes('任一满足'));
        expect(logicOn!.classList.contains('on')).toBe(true);
        dialog.element.querySelector<HTMLButtonElement>('.pylc-al-btn.primary')!
            .click();
        expect(created).toHaveLength(1);
        expect(created[0].cond_logic).toBe('or');
        expect(created[0].conditions).toEqual([
            { kind: 'price', price: 120, cross: '下穿' },
            { kind: 'indicator_line', line_key: 'MA20', line_label: 'MA20',
                indicator_label: 'MA', price: 110, cross: '上穿' },
        ]);
    });

    it('添加附加条件按钮最多 2 条，非法条件不提交 ✓', async () => {
        installDom();
        const { AlertDialog } = await import('../src/panels/alert-dialog');
        const dialog = new AlertDialog({ symbol: 'SHFE.rb2601', price: 100 });
        const created: any[] = [];
        dialog.onCreateCallback = (payload: any) => created.push(payload);
        dialog.setExtraConditions([], 'and');
        // 点击后重新渲染：每次都要重新取按钮引用
        const findAdd = () => dialog.element.querySelectorAll('.pylc-al-chip')
            .find((node) => String(node.textContent).includes('添加条件'))!;
        findAdd().click();
        findAdd().click();
        findAdd().click();
        const extraBox = dialog.element.querySelector('.pylc-al-extra') as any;
        expect(extraBox.children.length).toBe(2);   // 最多 2 条
        dialog.element.querySelector<HTMLButtonElement>('.pylc-al-btn.primary')!
            .click();
        expect(created).toHaveLength(1);
        expect(created[0].conditions).toEqual([]);  // 空价格 → 不提交
        expect(created[0].cond_logic).toBe('and');
    });

    it('支持附加公式条件（返回 kind=formula 与 expr / label）✓', async () => {
        installDom();
        const { AlertDialog } = await import('../src/panels/alert-dialog');
        const dialog = new AlertDialog({ symbol: 'SHFE.rb2601', price: 100 });
        const created: any[] = [];
        dialog.onCreateCallback = (payload: any) => created.push(payload);
        dialog.setExtraConditions([{
            kind: 'formula',
            expr: "price('DCE.m2609', 300) > price('SHFE.rb2610', 300)",
            label: '跨合约',
        }], 'or');
        const extraBox = dialog.element.querySelector('.pylc-al-extra') as any;
        const row = extraBox.children[0] as any;
        const exprInput = row.querySelectorAll('.pylc-al-input')[1] as HTMLInputElement;
        expect(exprInput.value).toContain('DCE.m2609');
        dialog.element.querySelector<HTMLButtonElement>('.pylc-al-btn.primary')!
            .click();
        expect(created).toHaveLength(1);
        expect(created[0].cond_logic).toBe('or');
        expect(created[0].conditions).toEqual([{
            kind: 'formula',
            expr: "price('DCE.m2609', 300) > price('SHFE.rb2610', 300)",
            label: '跨合约',
        }]);
    });

    it('通知通道可多选并在提交 / 回填时生效 ✓', async () => {
        installDom();
        const { AlertDialog } = await import('../src/panels/alert-dialog');
        const dialog = new AlertDialog({ symbol: 'SHFE.rb2601', price: 100 });
        const created: any[] = [];
        dialog.onCreateCallback = (payload: any) => created.push(payload);
        const chip = (text: string) => dialog.element
            .querySelectorAll('.pylc-al-chip')
            .find((node) => String(node.textContent) === text)!;
        expect(chip('声音').classList.contains('on')).toBe(true);
        expect(chip('桌面').classList.contains('on')).toBe(true);
        expect(chip('Ops').classList.contains('on')).toBe(true);
        chip('桌面').click();
        dialog.element.querySelector<HTMLButtonElement>('.pylc-al-btn.primary')!
            .click();
        expect(created[0].notify_channels).toEqual(['sound', 'ops']);
        // 回填：只保留桌面通道
        dialog.setAlert({
            id: 3, symbol: 'SHFE.rb2601', price: 101, cross: '上穿',
            notify_channels: ['desktop'],
        });
        dialog.element.querySelector<HTMLButtonElement>('.pylc-al-btn.primary')!
            .click();
        expect(created[1].notify_channels).toEqual(['desktop']);
        // 默认（空数组）回填 → 三个通道全部开启
        dialog.setAlert({
            id: 4, symbol: 'SHFE.rb2601', price: 102, cross: '上穿',
            notify_channels: [],
        });
        dialog.element.querySelector<HTMLButtonElement>('.pylc-al-btn.primary')!
            .click();
        expect(created[2].notify_channels).toEqual([
            'sound', 'desktop', 'ops']);
    });
});
