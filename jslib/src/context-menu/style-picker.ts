import { LineStyle } from "lightweight-charts";
import { GlobalParams } from "../general/global-params";
import { Drawing } from "../drawing/drawing";
import { drawingMenuText } from "./language";

declare const window: GlobalParams;


export class StylePicker {
    private static readonly _styles = [
        {name: 'Solid', var: LineStyle.Solid},
        {name: 'Dotted', var: LineStyle.Dotted},
        {name: 'Dashed', var: LineStyle.Dashed},
        {name: 'Large Dashed', var: LineStyle.LargeDashed},
        {name: 'Sparse Dotted', var: LineStyle.SparseDotted},
    ]

    public _div: HTMLDivElement;
    private _saveDrawings: Function;

    constructor(saveDrawings: Function) {
        this._saveDrawings = saveDrawings

        this._div = document.createElement('div');
        this._div.classList.add('context-menu');
        StylePicker._styles.forEach((style) => {
            this._div.appendChild(this._makeTextBox(
                drawingMenuText(style.name, style.name), style.var))
        })
        // ★ 同上：挂 body + fixed（`#container` 在 desk 里是 0×0 且 overflow:hidden，
        //   挂在里面 = 线型面板看不见 ✗）
        this._div.style.position = 'fixed'
        document.body.appendChild(this._div);
    }

    private _makeTextBox(text: string, style: LineStyle) {
        const item = document.createElement('span');
        item.classList.add('context-menu-item');
        item.innerText = text
        item.addEventListener('click', () => {
            Drawing.lastHoveredObject?.applyOptions({lineStyle: style});
            this._saveDrawings();
        })
        return item
    }

    openMenu(rect: DOMRect) {
        this._div.style.display = 'block'
        const size = this._div.getBoundingClientRect()
        const left = Math.min(rect.right + 2,
                              window.innerWidth - size.width - 8)
        const top = Math.min(rect.top - 30,
                             window.innerHeight - size.height - 8)
        this._div.style.top = `${Math.max(8, top)}px`
        this._div.style.left = `${Math.max(8, left)}px`

        setTimeout(() => document.addEventListener('mousedown', (event: MouseEvent) => {
            if (!this._div.contains(event.target as Node)) {
                this.closeMenu()
            }
        }), 10)
    }
    closeMenu() {
        document.removeEventListener('click', this.closeMenu)
        this._div.style.display = 'none'
    }
}