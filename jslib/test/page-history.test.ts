import { describe, expect, it } from 'vitest';

import { PageHistory } from '../src/desk/page-history';

interface State {
    indicators: string[];
    markers: string[];
}

function setup(initial: State) {
    let state: State = JSON.parse(JSON.stringify(initial));
    const changes: number[] = [];
    const history = new PageHistory<State>({
        snapshot: () => state,
        restore: (snap) => { state = JSON.parse(JSON.stringify(snap)); },
        onChange: () => changes.push(history.undoCount),
        debounceMs: 0,
    });
    return {
        history,
        changes,
        get state() { return state; },
        set state(value: State) { state = value; },
    };
}

describe('PageHistory', () => {
    it('records a change and supports undo / redo', () => {
        const ctx = setup({ indicators: [], markers: [] });
        expect(ctx.history.canUndo).toBe(false);
        ctx.history.touch();
        ctx.state = { indicators: ['MACD'], markers: [] };
        ctx.history.commit();
        expect(ctx.history.canUndo).toBe(true);
        expect(ctx.history.canRedo).toBe(false);

        expect(ctx.history.undo()).toBe(true);
        expect(ctx.state.indicators).toEqual([]);
        expect(ctx.history.canUndo).toBe(false);
        expect(ctx.history.canRedo).toBe(true);

        expect(ctx.history.redo()).toBe(true);
        expect(ctx.state.indicators).toEqual(['MACD']);
        expect(ctx.history.canUndo).toBe(true);
        expect(ctx.history.canRedo).toBe(false);
    });

    it('does not record when the action did not change state', () => {
        const ctx = setup({ indicators: ['MA'], markers: [] });
        ctx.history.touch();
        ctx.history.commit();
        expect(ctx.history.canUndo).toBe(false);
        expect(ctx.history.undo()).toBe(false);
    });

    it('debounces consecutive changes in one action into one step', async () => {
        const ctx = setup({ indicators: [], markers: [] });
        ctx.history.touch();
        ctx.state = { indicators: ['MA'], markers: [] };
        ctx.history.commitSoon();
        ctx.state = { indicators: ['MA', 'MACD'], markers: [] };
        ctx.history.commitSoon();
        await new Promise((resolve) => setTimeout(resolve, 10));
        expect(ctx.history.undoCount).toBe(1);
        ctx.history.undo();
        expect(ctx.state.indicators).toEqual([]);
        ctx.history.redo();
        expect(ctx.state.indicators).toEqual(['MA', 'MACD']);
    });

    it('clears redo stack after a new action and keeps max steps', () => {
        const ctx = setup({ indicators: [], markers: [] });
        ctx.history.touch();
        ctx.state = { indicators: ['A'], markers: [] };
        ctx.history.commit();
        ctx.history.undo();
        expect(ctx.history.canRedo).toBe(true);
        ctx.history.touch();
        ctx.state = { indicators: ['B'], markers: [] };
        ctx.history.commit();
        expect(ctx.history.canRedo).toBe(false);
        expect(ctx.state.indicators).toEqual(['B']);

        const small = new PageHistory<State>({
            snapshot: () => ctx.state,
            restore: (snap) => { ctx.state = snap; },
            maxSteps: 2,
        });
        for (const key of ['1', '2', '3']) {
            small.touch();
            ctx.state = { indicators: [key], markers: [] };
            small.commit();
        }
        expect(small.undoCount).toBe(2);
    });

    it('does not record actions triggered while restoring', () => {
        let state = { indicators: ['A'], markers: [] };
        const history = new PageHistory<State>({
            snapshot: () => state,
            restore: (snap) => {
                state = snap;
                history.touch();
                state = { indicators: ['temp'], markers: [] };
                history.commitSoon();
            },
        });
        history.touch();
        state = { indicators: ['B'], markers: [] };
        history.commit();
        expect(history.undoCount).toBe(1);
        history.undo();
        expect(history.undoCount).toBe(0);
        expect(history.canRedo).toBe(true);
    });
});
