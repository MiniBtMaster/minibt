/** 指标线预警弹窗：选择指标线 + 上穿/下穿/穿过 + 数值 ✓ */
export interface IndicatorAlertLine {
    key: string;
    label: string;
    value: string;
}

export interface IndicatorAlertOptions {
    symbol: string;
    indicator: string;
    params: string;
    lines: IndicatorAlertLine[];
    onSave: (payload: {
        line: string; lineLabel: string; price: number;
        cross: '上穿' | '下穿' | '穿过'; message: string;
        action: string; qty: number; expire: number;
    }) => void;
}

export function openIndicatorAlertDialog(options: IndicatorAlertOptions): void {
    const overlay = document.createElement('div');
    overlay.className = 'desk-modal-overlay';
    const box = document.createElement('div');
    box.className = 'desk-modal desk-indicator-alert';
    const title = document.createElement('div');
    title.className = 'desk-modal-title';
    title.textContent = `指标线预警 · ${options.indicator} ${options.params}`;
    box.appendChild(title);

    const row = (label: string, control: HTMLElement): void => {
        const line = document.createElement('div');
        line.className = 'desk-local-ticket-row';
        const key = document.createElement('span');
        key.className = 'k';
        key.textContent = label;
        line.append(key, control);
        box.appendChild(line);
    };
    const select = document.createElement('select');
    select.className = 'pylc-al-input';
    for (const line of options.lines) {
        const option = document.createElement('option');
        option.value = line.key;
        option.textContent = `${line.label}（${line.value}）`;
        select.appendChild(option);
    }
    const value = document.createElement('input');
    value.type = 'number';
    value.className = 'pylc-al-input';
    value.step = 'any';
    const syncValue = () => {
        const line = options.lines.find((item) => item.key === select.value);
        const number = Number(line?.value);
        value.value = Number.isFinite(number) ? String(number) : '';
    };
    select.addEventListener('change', syncValue);
    syncValue();

    const cross = document.createElement('select');
    cross.className = 'pylc-al-input';
    for (const item of ['上穿', '下穿', '穿过']) {
        const option = document.createElement('option');
        option.value = item;
        option.textContent = item;
        cross.appendChild(option);
    }
    const message = document.createElement('input');
    message.className = 'pylc-al-input';
    message.placeholder = '可选：触发消息';
    const action = document.createElement('select');
    action.className = 'pylc-al-input';
    for (const [value, label] of [['none', '无操作'], ['buy', '买入'],
                                  ['sell', '卖出'], ['close', '平仓']] as const) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = label;
        action.appendChild(option);
    }
    const qty = document.createElement('input');
    qty.type = 'number';
    qty.min = '1';
    qty.step = '1';
    qty.className = 'pylc-al-input';
    qty.value = '1';
    const expire = document.createElement('select');
    expire.className = 'pylc-al-input';
    for (const [value, label] of [['86400', '1 天'], ['604800', '7 天'],
                                  ['0', '不过期']] as const) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = label;
        expire.appendChild(option);
    }

    row('指标线', select);
    row('条件', cross);
    row('数值', value);
    row('触发动作', action);
    row('手数', qty);
    row('到期', expire);
    row('消息', message);

    const foot = document.createElement('div');
    foot.className = 'desk-modal-foot';
    const cancel = document.createElement('button');
    cancel.className = 'desk-book-btn plain';
    cancel.textContent = '取消';
    const submit = document.createElement('button');
    submit.className = 'desk-book-btn flat';
    submit.textContent = '创建';
    foot.append(cancel, submit);
    box.appendChild(foot);
    overlay.appendChild(box);

    const close = () => {
        overlay.remove();
        document.removeEventListener('keydown', onKey);
    };
    function onKey(event: KeyboardEvent) {
        if (event.key === 'Escape') close();
        if (event.key === 'Enter') submit.click();
    }
    cancel.addEventListener('click', close);
    overlay.addEventListener('click', (event) => {
        if (event.target === overlay) close();
    });
    document.addEventListener('keydown', onKey);
    submit.addEventListener('click', () => {
        const price = Number(value.value);
        if (!Number.isFinite(price)) {
            value.focus();
            return;
        }
        const line = options.lines.find((item) => item.key === select.value);
        options.onSave({
            line: select.value,
            lineLabel: line?.label || select.value,
            price,
            cross: (cross.value as '上穿' | '下穿' | '穿过'),
            message: message.value.trim(),
            action: action.value,
            qty: Math.max(1, Math.round(Number(qty.value) || 1)),
            expire: Number(expire.value) || 0,
        });
        close();
    });
    document.body.appendChild(overlay);
    select.focus();
}
