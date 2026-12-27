/** Item 8：SMC / 供需区工具（Order Block / FVG / 供需区 / 流动性扫单）✓ */
import { Point } from '../drawing/data-source';
import { Box } from '../box/box';
import { type BoxOptions } from '../box/box';

function smcDefaults(options: Partial<BoxOptions>, text: string,
                       color: string, fill: string): Partial<BoxOptions> {
    return {
        fillEnabled: true,
        fillColor: fill,
        lineColor: color,
        width: 2,
        text,
        textColor: '#f0f2f5',
        backgroundColor: 'rgba(20,24,31,.78)',
        fontSize: 11,
        textPosition: 'left',
        textVerticalAlignment: 'top',
        ...options,
    };
}

export class OrderBlock extends Box {
    _type = 'OrderBlock';
    constructor(p1: Point, p2: Point, options?: Partial<BoxOptions>) {
        super(p1, p2, smcDefaults(options || {}, 'Order Block',
            '#26a69a', 'rgba(38,166,154,.16)'));
    }
}

export class FairValueGap extends Box {
    _type = 'FairValueGap';
    constructor(p1: Point, p2: Point, options?: Partial<BoxOptions>) {
        super(p1, p2, smcDefaults(options || {}, 'Fair Value Gap',
            '#7fb0ff', 'rgba(127,176,255,.14)'));
    }
}

export class SupplyDemandZone extends Box {
    _type = 'SupplyDemandZone';
    constructor(p1: Point, p2: Point, options?: Partial<BoxOptions>) {
        super(p1, p2, smcDefaults(options || {}, 'Supply / Demand',
            '#f5a623', 'rgba(245,166,35,.14)'));
    }
}

export class LiquiditySweep extends Box {
    _type = 'LiquiditySweep';
    constructor(p1: Point, p2: Point, options?: Partial<BoxOptions>) {
        super(p1, p2, smcDefaults({
            fillEnabled: false, ...(options || {}),
        }, 'Liquidity Sweep', '#f5a623', 'rgba(245,166,35,.10)'));
    }
}
