import { FibonacciExtension, defaultExtensionLevels } from './fibonacci-extension';
import { FibonacciExtensionPaneRenderer } from './pane-renderer';
import { ThreePointDrawingPaneView } from '../drawing/three-point-drawing';

export interface ExtensionLevel {
    ratio: number;
    price: number;
    y: number | null;
}

export class FibonacciExtensionPaneView extends ThreePointDrawingPaneView {
    declare _source: FibonacciExtension;
    _levels: ExtensionLevel[] = [];

    constructor(source: FibonacciExtension) {
        super(source);
    }

    update() {
        super.update();
        const series = this._source.series;
        const options = this._source._options;
        const reverse = options.reverse === true;
        const rawDelta = this._source.p2.price - this._source.p1.price;
        const delta = reverse ? -rawDelta : rawDelta;
        const base = this._source.p3.price;
        const levels = options.levels?.length ? options.levels : defaultExtensionLevels;
        this._levels = [...levels].sort((a, b) => a - b).map(ratio => {
            let price = base + delta * ratio;
            if (options.logLevels && base > 0 && delta !== 0) {
                const sign = base + delta > 0 && base > 0
                    && (base + delta * ratio) > 0 ? 1 : 0;
                if (sign) {
                    const end = Math.max(1e-9, base + delta);
                    price = Math.exp(Math.log(Math.max(1e-9, base)) * (1 - ratio)
                        + Math.log(end) * ratio);
                }
            }
            const coordinate = series.priceToCoordinate(price);
            return { ratio, price, y: coordinate === null ? null : (coordinate as number) };
        });
    }

    renderer() {
        return new FibonacciExtensionPaneRenderer(
            this._p1,
            this._p2,
            this._p3,
            this._source._options,
            this._source.hovered,
            this._levels,
        );
    }
}
