/** 图表视图弹窗（K 线标记 / 背景色调）：按需加载的图表扩展 ✓ */
import {
    MARKER_POSITIONS, MARKER_SHAPES,
    type BackgroundShade, type ChartViewSettings,
    type MarkerPick, type MarkerPosition, type MarkerShape,
} from './chart-view';

/* --------------------------------------------------------------- dialogs */

const STYLE_ID = 'desk-chart-view-style';
const CSS = `
.desk-cv-mask { position: fixed; inset: 0; z-index: 16000;
  background: rgba(0,0,0,.36); display: flex; align-items: center;
  justify-content: center; }
.desk-cv-card { width: 330px; max-width: calc(100vw - 28px);
  border: 1px solid var(--desk-border); border-radius: 8px;
  background: var(--desk-panel); color: var(--desk-text);
  box-shadow: 0 18px 46px rgba(0,0,0,.48); padding: 12px 14px;
  font-size: 12px; }
.desk-cv-head { display: flex; align-items: center;
  justify-content: space-between; font-weight: 600; margin-bottom: 10px; }
.desk-cv-close { border: 0; background: transparent; color: var(--desk-muted);
  cursor: pointer; font-size: 15px; }
.desk-cv-row { display: flex; align-items: center; gap: 8px;
  margin: 8px 0; color: var(--desk-muted); }
.desk-cv-row > .k { min-width: 58px; }
.desk-cv-row input[type=text], .desk-cv-row textarea,
.desk-cv-row input[type=color], .desk-cv-row select,
.desk-cv-row input[type=range] {
  min-width: 0; height: 25px; border: 1px solid var(--desk-border);
  border-radius: 4px; background: var(--desk-bg); color: var(--desk-text);
  padding: 0 6px; }
.desk-cv-row input[type=color] { width: 34px; padding: 2px; cursor: pointer; }
.desk-cv-row select { flex: 1; }
.desk-cv-row input[type=text], .desk-cv-row textarea {
  flex: 1; height: 38px; padding: 4px 6px; resize: vertical;
}
.desk-cv-row input[type=range] { flex: 1; padding: 0; }
.desk-cv-icons { display: flex; gap: 6px; margin: 3px 0 8px; }
.desk-cv-icon { width: 34px; height: 30px; border: 1px solid var(--desk-border);
  border-radius: 5px; background: var(--desk-bg); color: var(--desk-muted);
  font-size: 18px; cursor: pointer; }
.desk-cv-icon.on { border-color: var(--desk-accent); color: var(--desk-text);
  background: var(--desk-active); }
.desk-cv-actions { display: flex; justify-content: flex-end; gap: 7px;
  margin-top: 12px; }
.desk-cv-btn { height: 27px; padding: 0 12px; border-radius: 4px;
  border: 1px solid var(--desk-border); background: transparent;
  color: var(--desk-text); cursor: pointer; }
.desk-cv-btn.primary { background: var(--desk-accent);
  border-color: var(--desk-accent); color: #fff; }
.desk-cv-hint { color: var(--desk-muted); font-size: 10.5px;
  margin-top: 5px; }
.desk-cv-font { width: 55px; }
.desk-cv-bold { display: inline-flex; align-items: center; gap: 3px;
  color: var(--desk-muted); }
.desk-user-marker-layer { position: absolute; inset: 0; z-index: 12;
  pointer-events: none; overflow: hidden; }
.desk-user-marker-text { position: absolute; transform: translateX(-50%);
  white-space: pre; text-align: center; line-height: 1.25;
  text-shadow: 0 1px 2px rgba(0,0,0,.65); pointer-events: none; }
`;

function ensureStyle(): void {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = CSS;
    document.head.appendChild(style);
}

function closeMask(mask: HTMLElement): void { mask.remove(); }

export function openMarkerDialog(
        anchor: HTMLElement | null,
        onStart: (pick: MarkerPick) => void,
        onClear?: () => void): void {
    ensureStyle();
    const mask = document.createElement('div');
    mask.className = 'desk-cv-mask';
    const card = document.createElement('div');
    card.className = 'desk-cv-card';
    card.innerHTML = `
        <div class="desk-cv-head"><span>K线图标记</span>
            <button class="desk-cv-close" type="button">✕</button></div>
        <div class="desk-cv-row"><span class="k">图标</span>
            <div class="desk-cv-icons"></div></div>
        <div class="desk-cv-row"><span class="k">颜色</span>
            <input class="desk-cv-color" type="color" value="#2962ff">
            <span class="desk-cv-hint">标记颜色</span></div>
        <div class="desk-cv-row"><span class="k">图标大小</span>
            <input class="desk-cv-size" type="number" min="0.5" max="10"
                step="0.5" value="1">
            <span class="desk-cv-hint">1 = 默认大小</span></div>
        <div class="desk-cv-row"><span class="k">位置</span>
            <select class="desk-cv-pos">
                ${MARKER_POSITIONS.map((item) =>
                    `<option value="${item.value}">${item.label}</option>`).join('')}
            </select></div>
        <div class="desk-cv-row"><span class="k">文本</span>
            <textarea class="desk-cv-text" rows="2"
                placeholder="可选，支持换行"></textarea></div>
        <div class="desk-cv-row"><span class="k">字号</span>
            <input class="desk-cv-font" type="number" min="8" max="40" value="13">
            <label class="desk-cv-bold"><input type="checkbox"> 粗体</label></div>
        <div class="desk-cv-hint">K 线图标记位置固定为 3 种：K 线上方 / 下方 / 内部（与 TradingView 的自由拖放不同）。选择样式后点「开始添加」，再点击 K 线放置。</div>
        <div class="desk-cv-actions">
            ${onClear ? '<button class="desk-cv-btn clear" type="button">清除标记</button>' : ''}
            <button class="desk-cv-btn cancel" type="button">取消</button>
            <button class="desk-cv-btn primary start" type="button">开始添加</button>
        </div>`;
    const icons = card.querySelector('.desk-cv-icons') as HTMLElement;
    let shape: MarkerShape = 'arrowUp';
    for (const item of MARKER_SHAPES) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = `desk-cv-icon${item.value === shape ? ' on' : ''}`;
        button.title = item.label;
        button.textContent = item.value === 'none' ? ''
            : item.value === 'arrowUp' ? '↑'
                : item.value === 'arrowDown' ? '↓'
                    : item.value === 'circle' ? '●' : '■';
        button.addEventListener('click', () => {
            shape = item.value;
            icons.querySelectorAll('.desk-cv-icon').forEach((node) => {
                node.classList.toggle('on', node === button);
            });
        });
        icons.appendChild(button);
    }
    const color = card.querySelector('.desk-cv-color') as HTMLInputElement;
    const size = card.querySelector('.desk-cv-size') as HTMLInputElement;
    const pos = card.querySelector('.desk-cv-pos') as HTMLSelectElement;
    const text = card.querySelector('.desk-cv-text') as HTMLTextAreaElement;
    const font = card.querySelector('.desk-cv-font') as HTMLInputElement;
    const bold = card.querySelector('.desk-cv-bold input') as HTMLInputElement;
    const close = () => closeMask(mask);
    (card.querySelector('.desk-cv-close') as HTMLElement)
        .addEventListener('click', close);
    (card.querySelector('.cancel') as HTMLElement)
        .addEventListener('click', close);
    (card.querySelector('.start') as HTMLElement)
        .addEventListener('click', () => {
            if (shape === 'none' && !text.value.trim()) {
                text.focus();
                return;
            }
            close();
            onStart({
                shape, color: color.value,
                position: pos.value as MarkerPosition,
                text: text.value,
                iconSize: Math.max(0.5, Math.min(10,
                    Number(size.value) || 1)),
                fontSize: Math.max(8, Math.min(40,
                    Number(font.value) || 13)),
                fontWeight: bold.checked ? 'bold' : 'normal',
            });
        });
    const clear = card.querySelector('.clear') as HTMLElement | null;
    clear?.addEventListener('click', () => { close(); onClear?.(); });
    mask.addEventListener('mousedown', (event) => {
        if (event.target === mask) close();
    });
    mask.appendChild(card);
    (anchor?.closest('.desk-chart-page') || document.body).appendChild(mask);
}

export function openBackgroundDialog(
        view: ChartViewSettings, anchor: HTMLElement | null,
        onApply: (background: BackgroundShade) => void): void {
    ensureStyle();
    const bg = view.background;
    const mask = document.createElement('div');
    mask.className = 'desk-cv-mask';
    const card = document.createElement('div');
    card.className = 'desk-cv-card';
    card.innerHTML = `
        <div class="desk-cv-head"><span>背景色调</span>
            <button class="desk-cv-close" type="button">✕</button></div>
        <div class="desk-cv-row"><span class="k">类型</span>
            <select class="desk-cv-mode">
                <option value="none">关闭（跟随主题）</option>
                <option value="solid">单色</option>
                <option value="gradient">双色渐变</option>
            </select></div>
        <div class="desk-cv-row"><span class="k">颜色 1</span>
            <input class="desk-cv-color1" type="color" value="${bg.color1}">
            <span class="desk-cv-hint">单色 / 渐变上方</span></div>
        <div class="desk-cv-row grad"><span class="k">颜色 2</span>
            <input class="desk-cv-color2" type="color" value="${bg.color2}">
            <span class="desk-cv-hint">渐变下方</span></div>
        <div class="desk-cv-row"><span class="k">透明度</span>
            <input class="desk-cv-opacity" type="range" min="0" max="1"
                step="0.01" value="${bg.opacity}">
            <span class="desk-cv-opacity-text">${Math.round(bg.opacity * 100)}%</span>
        </div>
        <div class="desk-cv-hint">作用于整个画布（主图和副图同时生效）。</div>
        <div class="desk-cv-actions">
            <button class="desk-cv-btn cancel" type="button">取消</button>
            <button class="desk-cv-btn primary apply" type="button">应用</button>
        </div>`;
    const mode = card.querySelector('.desk-cv-mode') as HTMLSelectElement;
    const color1 = card.querySelector('.desk-cv-color1') as HTMLInputElement;
    const color2 = card.querySelector('.desk-cv-color2') as HTMLInputElement;
    const opacity = card.querySelector('.desk-cv-opacity') as HTMLInputElement;
    const opacityText = card.querySelector('.desk-cv-opacity-text') as HTMLElement;
    const grad = card.querySelector('.grad') as HTMLElement;
    mode.value = bg.mode;
    const sync = () => {
        grad.style.opacity = mode.value === 'gradient' ? '1' : '.35';
        opacityText.textContent = `${Math.round(Number(opacity.value) * 100)}%`;
    };
    const ensureMode = () => {
        if (mode.value === 'none') mode.value = 'solid';
        sync();
    };
    mode.addEventListener('change', sync);
    color1.addEventListener('input', ensureMode);
    color2.addEventListener('input', () => {
        mode.value = 'gradient';
        sync();
    });
    opacity.addEventListener('input', ensureMode);
    sync();
    const close = () => closeMask(mask);
    (card.querySelector('.desk-cv-close') as HTMLElement)
        .addEventListener('click', close);
    (card.querySelector('.cancel') as HTMLElement)
        .addEventListener('click', close);
    (card.querySelector('.apply') as HTMLElement)
        .addEventListener('click', () => {
            close();
            onApply({
                mode: mode.value as BackgroundShade['mode'],
                color1: color1.value, color2: color2.value,
                opacity: Math.max(0, Math.min(1, Number(opacity.value))),
            });
        });
    mask.addEventListener('mousedown', (event) => {
        if (event.target === mask) close();
    });
    mask.appendChild(card);
    (anchor?.closest('.desk-chart-page') || document.body).appendChild(mask);
}
