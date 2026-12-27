import { Drawing } from "../drawing/drawing";
import { DrawingTool } from "../drawing/drawing-tool";
import { DrawingOptions } from "../drawing/options";
import { GlobalParams } from "../general/global-params";
import { ColorPicker } from "./color-picker";
import { StylePicker } from "./style-picker";
import { drawingMenuText } from "./language";
import { ct } from "../desk/chart-text-i18n";


export function camelToTitle(inputString: string) {
    const result = [];
    for (const c of inputString) {
        if (result.length == 0) {
            result.push(c.toUpperCase());
        } else if (c == c.toUpperCase()) {
            result.push(' '+c);
        } else result.push(c);
    }
    return result.join('');
}

interface Item {
    elem: HTMLSpanElement;
    action: Function;
    closeAction: Function | null;
}

declare const window: GlobalParams;


export class ContextMenu {
    private div: HTMLDivElement
    private hoverItem: Item | null;
    private items: HTMLElement[] = []
    private handlers: {
        onEditPoint?: (drawing: Drawing) => void;
        onOpenSettings?: (drawing: Drawing) => void;
        onCopyStyle?: (drawing: Drawing) => void;
        onPasteStyle?: (drawing: Drawing) => void;
        onTransform?: (action: string, drawing: Drawing) => void;
    } = {}

    constructor(
        private saveDrawings: Function,
        private drawingTool: DrawingTool,
    ) {
        this._onRightClick = this._onRightClick.bind(this);
        this.div = document.createElement('div');
        this.div.classList.add('context-menu');
        document.body.appendChild(this.div);
        this.hoverItem = null;
        document.body.addEventListener('contextmenu', this._onRightClick);
    }

    setHandlers(handlers: typeof this.handlers): void {
        this.handlers = { ...this.handlers, ...handlers };
    }

    _handleClick = (ev: MouseEvent) => this._onClick(ev);

    private _onClick(ev: MouseEvent) {
        if (!ev.target) return;
        if (!this.div.contains(ev.target as Node)) {
            this.div.style.display = 'none';
            document.body.removeEventListener('click', this._handleClick);
        }
    }

    private _onRightClick(ev: MouseEvent) {
        let target: Drawing | null = null;
        try {
            const direct = (this.drawingTool as any)
                .pickDrawingAtClientPoint?.(ev.clientX, ev.clientY);
            if (direct) target = direct as Drawing;
        } catch { /* ignore */ }
        if (!target) {
            const hovered = Drawing.hoveredObject;
            if (hovered && this.drawingTool.drawings.includes(hovered)) {
                target = hovered;
            }
        }
        if (!target) return;
        // ★ 每个 ToolBox 都 new 了一个 ContextMenu，并各自在 body 上挂
        //   contextmenu 监听。切换布局 / 工作区恢复后旧监听还在：以前所有
        //   菜单都会弹出，点 Delete 时用的是**旧 drawingTool** → 删不掉
        //   （用户 2026-12-13 实测：实时图表重启恢复的画线删不掉 ✗）。
        //   只让「拥有这条画线」的工具打开菜单 / 执行删除 ✓
        if (!this.drawingTool.drawings.includes(target)) return;

        for (const item of this.items) {
            this.div.removeChild(item);
        }
        this.items = [];

        for (const optionName of Object.keys(target._options)) {
            let subMenu;
            if (optionName.toLowerCase().includes('color')) {
                subMenu = new ColorPicker(this.saveDrawings, optionName as keyof DrawingOptions);
            } else if (optionName === 'lineStyle') {
                subMenu = new StylePicker(this.saveDrawings)
            } else continue;

            let onClick = (rect: DOMRect) => subMenu.openMenu(rect)
            this.menuItem(
                drawingMenuText(optionName, camelToTitle(optionName)),
                onClick, () => {
                    document.removeEventListener('click', subMenu.closeMenu)
                    subMenu._div.style.display = 'none'
                })
        }

        this.separator()
        const isSynced = (target as any)._sync === 'layout';
        this.menuItem(
            drawingMenuText(isSynced ? 'StopSyncDrawing' : 'SyncDrawing',
                isSynced ? 'Stop Syncing Drawing' : 'Sync Drawing in Layout'),
            () => {
                if (isSynced) delete (target as any)._sync;
                else (target as any)._sync = 'layout';
                this.saveDrawings();
            });
        const isLocked = (target as unknown as { locked?: boolean }).locked === true;
        this.menuItem(
            drawingMenuText(isLocked ? 'UnlockDrawing' : 'LockDrawing',
                isLocked ? 'Unlock Drawing' : 'Lock Drawing'),
            () => {
                (target as unknown as { setLocked?: (v: boolean) => void })
                    .setLocked?.(!isLocked);
                this.saveDrawings();
            });
        this.menuItem(drawingMenuText('LockAllDrawings', 'Lock All Drawings'),
            () => {
                this.drawingTool.setAllLocked?.(true);
                this.saveDrawings();
            });
        if (isLocked) {
            this.menuItem(drawingMenuText('UnlockAllDrawings', 'Unlock All Drawings'),
                () => {
                    this.drawingTool.setAllLocked?.(false);
                    this.saveDrawings();
                });
        }
        this.menuItem(drawingMenuText('FrontDrawing', 'Bring to Front'),
            () => {
                this.drawingTool.bringToFront?.(target);
                this.saveDrawings();
            });
        this.menuItem(drawingMenuText('BackDrawing', 'Send to Back'),
            () => {
                this.drawingTool.bringToBack?.(target);
                this.saveDrawings();
            });
        this.separator()
        if (this.handlers.onEditPoint) {
            this.menuItem(drawingMenuText('EditPoint',
                'Edit Anchor Coordinates…'), () => {
                this.handlers.onEditPoint?.(target);
            });
        }
        if (this.handlers.onOpenSettings) {
            this.menuItem(drawingMenuText('DrawingSettings',
                'Drawing Settings…'), () => {
                this.handlers.onOpenSettings?.(target);
            });
        }
        if (this.handlers.onCopyStyle) {
            this.menuItem(drawingMenuText('CopyDrawingStyle',
                'Copy Style'), () => {
                this.handlers.onCopyStyle?.(target);
            });
        }
        if (this.handlers.onPasteStyle) {
            this.menuItem(drawingMenuText('PasteDrawingStyle',
                'Paste Style'), () => {
                this.handlers.onPasteStyle?.(target);
            });
        }
        if (this.handlers.onTransform) {
            for (const [action, key, fallback] of [
                ['rotateLeft', 'RotateLeft', 'Rotate -15°'],
                ['rotateRight', 'RotateRight', 'Rotate +15°'],
                ['scaleUp', 'ScaleUp', 'Scale 110%'],
                ['scaleDown', 'ScaleDown', 'Scale 90%'],
                ['gridCopy', 'GridCopy', 'Grid Copy 2×2'],
            ] as Array<[string, string, string]>) {
                this.menuItem(drawingMenuText(key, fallback), () => {
                    this.handlers.onTransform?.(action, target);
                });
            }
        }
        this.separator()
        let onClickDelete = () => this.drawingTool.delete(target);
        this.menuItem(drawingMenuText('DeleteDrawing', 'Delete Drawing'),
                      onClickDelete)
        this.menuItem(drawingMenuText('DeleteAllDrawings', 'Delete All Drawings'),
            () => {
                if (typeof window.confirm === 'function'
                        && !window.confirm(ct('删除本格全部画线？'))) return;
                this.drawingTool.deleteAll?.();
                this.saveDrawings();
            })

        // const colorPicker = new ColorPicker(this.saveDrawings)
        // const stylePicker = new StylePicker(this.saveDrawings)

        // let onClickDelete = () => this._drawingTool.delete(Drawing.lastHoveredObject);
        // let onClickColor = (rect: DOMRect) => colorPicker.openMenu(rect)
        // let onClickStyle = (rect: DOMRect) => stylePicker.openMenu(rect)

        // contextMenu.menuItem('Color Picker', onClickColor, () => {
        //     document.removeEventListener('click', colorPicker.closeMenu)
        //     colorPicker._div.style.display = 'none'
        // })
        // contextMenu.menuItem('Style', onClickStyle, () => {
        //     document.removeEventListener('click', stylePicker.closeMenu)
        //     stylePicker._div.style.display = 'none'
        // })
        // contextMenu.separator()
        // contextMenu.menuItem('Delete Drawing', onClickDelete)


        ev.preventDefault();
        this.div.style.left = ev.clientX + 'px';
        this.div.style.top = ev.clientY + 'px';
        this.div.style.display = 'block';
        document.body.addEventListener('click', this._handleClick);
    }

    public menuItem(text: string, action: Function, hover: Function | null = null) {
        const item = document.createElement('span');
        item.classList.add('context-menu-item');
        this.div.appendChild(item);

        const elem = document.createElement('span');
        elem.innerText = text;
        elem.style.pointerEvents = 'none';
        item.appendChild(elem);

        if (hover) {
            let arrow = document.createElement('span')
            arrow.innerText = `►`
            arrow.style.fontSize = '8px'
            arrow.style.pointerEvents = 'none'
            item.appendChild(arrow)
        }

        item.addEventListener('mouseover', () => {
            if (this.hoverItem && this.hoverItem.closeAction) this.hoverItem.closeAction()
            this.hoverItem = {elem: elem, action: action, closeAction: hover}
        })
        if (!hover) item.addEventListener('click', (event) => {action(event); this.div.style.display = 'none'})
        else {
            let timeout: number;
            item.addEventListener('mouseover', () => timeout = setTimeout(() => action(item.getBoundingClientRect()), 100))
            item.addEventListener('mouseout', () => clearTimeout(timeout))
        }

        this.items.push(item);

    }
    public separator() {
        const separator = document.createElement('div')
        separator.style.width = '90%'
        separator.style.height = '1px'
        separator.style.margin = '3px 0px'
        separator.style.backgroundColor = window.pane.borderColor
        this.div.appendChild(separator)

        this.items.push(separator);
    }

}
