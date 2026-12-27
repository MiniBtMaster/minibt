/** 比较蜡烛图设置（无导航；主体 / 边框 / 影线 + 统一透明度）✓ */
import {
    DEFAULT_COMPARE_CANDLE_STYLE, normalizeCompareCandleStyle,
    type CompareCandleStyle,
} from './compare-core';

const STYLE_ID = 'desk-compare-candle-style';
const CSS = `
.desk-cc-mask { position: fixed; inset: 0; z-index: 16000;
  background: rgba(0,0,0,.36); display: flex; align-items: center;
  justify-content: center; }
.desk-cc-card { width: 340px; border: 1px solid var(--desk-border);
  border-radius: 8px; background: var(--desk-panel); color: var(--desk-text);
  box-shadow: 0 18px 46px rgba(0,0,0,.48); padding: 12px 14px;
  font-size: 12px; }
.desk-cc-head { display: flex; align-items: center; justify-content: space-between;
  font-weight: 600; margin-bottom: 9px; }
.desk-cc-close { border: 0; background: transparent; color: var(--desk-muted);
  cursor: pointer; font-size: 15px; }
.desk-cc-row { display: flex; align-items: center; gap: 8px;
  min-height: 28px; color: var(--desk-muted); }
.desk-cc-row .k { width: 72px; }
.desk-cc-row input[type=color] { width: 38px; height: 23px; padding: 2px;
  border: 1px solid var(--desk-border); border-radius: 4px;
  background: var(--desk-bg); cursor: pointer; }
.desk-cc-row input[type=range] { flex: 1; }
.desk-cc-check { display: flex; align-items: center; gap: 6px;
  margin: 3px 0 8px; color: var(--desk-text); cursor: pointer; }
.desk-cc-group { font-weight: 600; margin: 9px 0 2px; }
.desk-cc-actions { display: flex; justify-content: flex-end; gap: 7px;
  margin-top: 12px; }
.desk-cc-btn { height: 27px; padding: 0 12px; border-radius: 4px;
  border: 1px solid var(--desk-border); background: transparent;
  color: var(--desk-text); cursor: pointer; }
.desk-cc-btn.primary { background: var(--desk-accent);
  border-color: var(--desk-accent); color: var(--desk-accent-ink, #fff); }
.desk-cc-btn.reset { margin-right: auto; }
`;

function ensureStyle(): void {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = CSS;
    document.head.appendChild(style);
}

function color(value: string, onChange: (v: string) => void): HTMLInputElement {
    const input = document.createElement('input');
    input.type = 'color';
    input.value = /^#[0-9a-f]{6}$/i.test(value) ? value : '#2196f3';
    input.addEventListener('input', () => onChange(input.value));
    return input;
}

export function openCompareCandleDialog(
        current: CompareCandleStyle | undefined,
        onApply: (style: CompareCandleStyle) => void): void {
    ensureStyle();
    const style = normalizeCompareCandleStyle(current);
    const mask = document.createElement('div');
    mask.className = 'desk-cc-mask';
    const card = document.createElement('div');
    card.className = 'desk-cc-card';
    card.innerHTML = `
        <div class="desk-cc-head"><span>比较蜡烛图设置</span>
            <button class="desk-cc-close" type="button">✕</button></div>
        <label class="desk-cc-check"><input class="default" type="checkbox">
            默认（使用当前叠加蜡烛图设置）</label>
        <div class="desk-cc-group">主体</div>
        <div class="desk-cc-row"><span class="k">上涨颜色</span><span data-k="bodyUp"></span></div>
        <div class="desk-cc-row"><span class="k">下跌颜色</span><span data-k="bodyDown"></span></div>
        <div class="desk-cc-group">边框</div>
        <div class="desk-cc-row"><span class="k">上涨颜色</span><span data-k="borderUp"></span></div>
        <div class="desk-cc-row"><span class="k">下跌颜色</span><span data-k="borderDown"></span></div>
        <div class="desk-cc-group">影线</div>
        <div class="desk-cc-row"><span class="k">上涨颜色</span><span data-k="wickUp"></span></div>
        <div class="desk-cc-row"><span class="k">下跌颜色</span><span data-k="wickDown"></span></div>
        <div class="desk-cc-row"><span class="k">透明度</span>
            <input class="opacity" type="range" min="0" max="1" step="0.01"
                value="${style.opacity}">
            <span class="opacity-text">${Math.round(style.opacity * 100)}%</span></div>
        <div class="desk-cc-actions">
            <button class="desk-cc-btn reset" type="button">恢复默认</button>
            <button class="desk-cc-btn cancel" type="button">取消</button>
            <button class="desk-cc-btn primary apply" type="button">应用</button>
        </div>`;
    const defaults = DEFAULT_COMPARE_CANDLE_STYLE;
    const controls: HTMLElement[] = [];
    const inputs: Record<string, HTMLInputElement> = {};
    for (const key of ['bodyUp', 'bodyDown', 'borderUp', 'borderDown',
        'wickUp', 'wickDown'] as Array<keyof CompareCandleStyle>) {
        const holder = card.querySelector(`[data-k="${key}"]`) as HTMLElement;
        const input = color(String(style[key]), (value) => {
            (style as unknown as Record<string, unknown>)[key] = value;
        });
        holder.appendChild(input);
        controls.push(input);
        inputs[String(key)] = input;
    }
    const defaultBox = card.querySelector('.default') as HTMLInputElement;
    const opacity = card.querySelector('.opacity') as HTMLInputElement;
    const opacityText = card.querySelector('.opacity-text') as HTMLElement;
    defaultBox.checked = style.useDefault;
    const sync = () => {
        const disabled = defaultBox.checked;
        controls.forEach((input) => { (input as HTMLInputElement).disabled = disabled; });
        opacity.disabled = disabled;
        opacityText.textContent = `${Math.round(Number(opacity.value) * 100)}%`;
        opacity.style.opacity = disabled ? '.45' : '1';
    };
    defaultBox.addEventListener('change', sync);
    opacity.addEventListener('input', sync);
    sync();
    mask.addEventListener('contextmenu', (event) => {
        event.preventDefault();
        event.stopPropagation();
    }, true);
    (card.querySelector('.reset') as HTMLElement)
        .addEventListener('click', () => {
            (style as unknown as Record<string, unknown>).useDefault =
                defaults.useDefault;
            for (const key of ['bodyUp', 'bodyDown', 'borderUp', 'borderDown',
                'wickUp', 'wickDown'] as Array<keyof CompareCandleStyle>) {
                (style as unknown as Record<string, unknown>)[key] =
                    defaults[key];
                inputs[String(key)].value = String(defaults[key]);
            }
            style.opacity = defaults.opacity;
            defaultBox.checked = defaults.useDefault;
            opacity.value = String(defaults.opacity);
            sync();
        });
    const close = () => mask.remove();
    (card.querySelector('.desk-cc-close') as HTMLElement)
        .addEventListener('click', close);
    (card.querySelector('.cancel') as HTMLElement)
        .addEventListener('click', close);
    (card.querySelector('.apply') as HTMLElement)
        .addEventListener('click', () => {
            const result = normalizeCompareCandleStyle({
                ...style,
                useDefault: defaultBox.checked,
                opacity: Number(opacity.value),
            });
            close();
            onApply(result);
        });
    mask.appendChild(card);
    document.body.appendChild(mask);
    void defaults;
}
