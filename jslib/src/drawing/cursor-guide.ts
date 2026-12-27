/** 光标辅助线（水平 / 垂直）——不保存、不生成 Drawing ✓ */
export type CursorMode = 'default' | 'crosshair' | 'horizontal' | 'vertical';

export class CursorGuide {
    private h: HTMLDivElement;
    private v: HTMLDivElement;
    private mode: CursorMode = 'default';
    private readonly wrapper: HTMLElement | null;

    constructor(wrapper?: HTMLElement) {
        this.wrapper = wrapper || null;
        this.h = document.createElement('div');
        this.v = document.createElement('div');
        this.h.className = 'desk-cursor-guide h';
        this.v.className = 'desk-cursor-guide v';
        for (const line of [this.h, this.v]) {
            line.style.display = 'none';
            document.body.appendChild(line);
        }
        if (this.wrapper) {
            this.wrapper.addEventListener('pointermove', this._move);
            this.wrapper.addEventListener('pointerleave', this._hide);
        }
    }

    setMode(mode: CursorMode): void {
        this.mode = mode;
        if (mode !== 'horizontal' && mode !== 'vertical') this._hide();
        else this._show();
    }

    private _show = (): void => {
        if (this.mode === 'horizontal') this.h.style.display = '';
        if (this.mode === 'vertical') this.v.style.display = '';
    };

    private _hide = (): void => {
        this.h.style.display = 'none';
        this.v.style.display = 'none';
    };

    private _move = (event: PointerEvent): void => {
        if (this.mode === 'horizontal') {
            this.h.style.top = `${event.clientY}px`;
        } else if (this.mode === 'vertical') {
            this.v.style.left = `${event.clientX}px`;
        }
    };

    destroy(): void {
        if (this.wrapper) {
            this.wrapper.removeEventListener('pointermove', this._move);
            this.wrapper.removeEventListener('pointerleave', this._hide);
        }
        this.h.remove();
        this.v.remove();
    }
}
