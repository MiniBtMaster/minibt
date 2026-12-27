/**
 * 自选行右键 →「自定义下单」弹窗 ✓
 *
 * 字段：方向 / 手数 / 价格（留空=市价）/ 止损价 / 止盈价。
 * 止损止盈由后端在下单成功后自动转成「触发平仓」预警（见
 * `minibt/desk/app.py::_create_bracket_alerts`）；本地图表走本地模拟。
 */
export interface WatchOrderDialogOptions {
    symbol: string;
    name?: string;
    side?: 'buy' | 'sell';
    price?: number | null;
    referencePrice?: number | null;
    decimals?: number;
    step?: number;
    qty?: number;
    qtyLabel?: string;
    onSubmit: (order: {
        symbol: string;
        side: 'buy' | 'sell';
        qty: number;
        price: number;
        stopLoss: number;
        takeProfit: number;
    }) => void;
}

export function openWatchOrderDialog(options: WatchOrderDialogOptions): void {
    const decimals = Math.max(0, Math.min(6,
        Math.round(Number(options.decimals ?? 2) || 0)));
    const overlay = document.createElement('div');
    overlay.className = 'desk-modal-overlay';
    const box = document.createElement('div');
    box.className = 'desk-modal desk-watch-order';

    const title = document.createElement('div');
    title.className = 'desk-modal-title';
    title.textContent = '下单';

    const makeRow = (label: string, control: HTMLElement): HTMLDivElement => {
        const row = document.createElement('div');
        row.className = 'desk-local-ticket-row';
        const key = document.createElement('span');
        key.className = 'k';
        key.textContent = label;
        row.append(key, control);
        return row;
    };
    const info = document.createElement('div');
    info.className = 'desk-watch-order-symbol';
    info.textContent = `${options.symbol}`
        + (options.name ? `（${options.name}）` : '');

    const side = document.createElement('select');
    side.className = 'pylc-al-input desk-watch-order-side';
    for (const [value, label] of [['buy', '买入 / 开多'],
                                  ['sell', '卖出 / 开空']] as const) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = label;
        side.appendChild(option);
    }
    side.value = options.side === 'sell' ? 'sell' : 'buy';

    const qty = document.createElement('input');
    qty.type = 'number';
    qty.min = '1';
    qty.step = '1';
    qty.className = 'desk-watch-order-qty';
    qty.value = String(Math.max(1, Math.round(Number(options.qty) || 1)));
    qty.dataset.field = 'qty';

    const price = document.createElement('input');
    price.type = 'number';
    price.min = '0';
    const step = Number(options.step);
    price.step = Number.isFinite(step) && step > 0
        ? String(step) : String(Math.pow(10, -decimals));
    price.className = 'desk-watch-order-price';
    price.dataset.field = 'price';
    const initialPrice = Number(options.price);
    price.value = Number.isFinite(initialPrice) && initialPrice > 0
        ? String(initialPrice) : '';
    price.placeholder = '留空 = 市价 / 对手价';

    const stop = document.createElement('input');
    stop.type = 'number';
    stop.min = '0';
    stop.step = price.step;
    stop.className = 'desk-watch-order-stop';
    stop.dataset.field = 'stop';
    stop.placeholder = '可选：触发后市价平仓';

    const take = document.createElement('input');
    take.type = 'number';
    take.min = '0';
    take.step = price.step;
    take.className = 'desk-watch-order-take';
    take.dataset.field = 'take';
    take.placeholder = '可选：触发后市价平仓';

    const hint = document.createElement('div');
    hint.className = 'desk-modal-tip desk-watch-order-hint';
    hint.textContent = '止损 / 止盈会自动转成「触发平仓」预警，可在预警面板查看';

    const foot = document.createElement('div');
    foot.className = 'desk-modal-foot';
    const cancel = document.createElement('button');
    cancel.type = 'button';
    cancel.className = 'desk-book-btn plain';
    cancel.textContent = '取消';
    const submit = document.createElement('button');
    submit.type = 'button';
    submit.className = 'desk-book-btn flat desk-watch-order-submit';
    submit.textContent = '下单';
    foot.append(cancel, submit);

    box.append(title, info, makeRow('方向', side), makeRow(
        options.qtyLabel || '手数', qty), makeRow('价格', price),
        makeRow('止损价', stop), makeRow('止盈价', take), foot, hint);
    overlay.appendChild(box);

    const close = (): void => {
        overlay.remove();
        document.removeEventListener('keydown', onKey);
    };
    function onKey(event: KeyboardEvent): void {
        if (event.key === 'Escape') close();
        if (event.key === 'Enter') submit.click();
    }
    cancel.addEventListener('click', close);
    overlay.addEventListener('click', (event) => {
        if (event.target === overlay) close();
    });
    document.addEventListener('keydown', onKey);

    submit.addEventListener('click', () => {
        const volume = Math.round(Number(qty.value));
        if (!Number.isFinite(volume) || volume <= 0) {
            qty.classList.add('bad');
            qty.focus();
            hint.textContent = '手数必须大于 0';
            return;
        }
        const rawPrice = Number(price.value);
        const orderPrice = Number.isFinite(rawPrice) && rawPrice > 0
            ? rawPrice : 0;
        const rawRef = orderPrice > 0
            ? orderPrice : Number(options.referencePrice || 0);
        const sl = Number(stop.value);
        const tp = Number(take.value);
        const stopLoss = Number.isFinite(sl) && sl > 0 ? sl : 0;
        const takeProfit = Number.isFinite(tp) && tp > 0 ? tp : 0;
        const direction = side.value === 'sell' ? 'sell' : 'buy';
        if (rawRef > 0) {
            if (stopLoss > 0) {
                const bad = direction === 'buy'
                    ? stopLoss >= rawRef : stopLoss <= rawRef;
                if (bad) {
                    stop.classList.add('bad');
                    stop.focus();
                    hint.textContent = direction === 'buy'
                        ? `止损价需低于参考价 ${rawRef}`
                        : `止损价需高于参考价 ${rawRef}`;
                    return;
                }
            }
            if (takeProfit > 0) {
                const bad = direction === 'buy'
                    ? takeProfit <= rawRef : takeProfit >= rawRef;
                if (bad) {
                    take.classList.add('bad');
                    take.focus();
                    hint.textContent = direction === 'buy'
                        ? `止盈价需高于参考价 ${rawRef}`
                        : `止盈价需低于参考价 ${rawRef}`;
                    return;
                }
            }
        }
        options.onSubmit({
            symbol: options.symbol,
            side: direction,
            qty: volume,
            price: orderPrice,
            stopLoss,
            takeProfit,
        });
        close();
    });

    document.body.appendChild(overlay);
    qty.focus();
    qty.select?.();
}
