import { ParallelChannel } from './channel';
import { ChannelPaneRenderer } from './pane-renderer';
import { ThreePointDrawingPaneView } from '../drawing/three-point-drawing';

export class ChannelPaneView extends ThreePointDrawingPaneView {
    declare _source: ParallelChannel;

    constructor(source: ParallelChannel) {
        super(source);
    }

    renderer() {
        return new ChannelPaneRenderer(
            this._p1,
            this._p2,
            this._p3,
            this._source._options,
            this._source.hovered,
        );
    }
}
