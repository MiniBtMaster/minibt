/** SSE 补丁源时间戳 → client_perf transport / paint ✓ */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

describe('SseTransport source-to-screen', () => {
    it('parses __desk_src marker and reports transport / paint', async () => {
        installDom();
        const { SseTransport } = await import('../src/desk/transport');
        const { clientPerfSnapshot } = await import('../src/desk/client-perf');
        clientPerfSnapshot(true);
        const applied: any[] = [];
        (window as any).__desk = {
            applyPatch: (patch: any) => applied.push(patch),
        };
        const transport = new SseTransport();
        const sourceMs = Date.now() - 25;
        const script = 'window.__desk.applyPatch({"type":"toast","text":"hi"});'
            + `/*__desk_src=${JSON.stringify({
                t: sourceMs, kinds: 'toast',
            })}*/`;
        (transport as any)._apply(script);
        await new Promise((resolve) => setTimeout(resolve, 30));
        expect(applied).toHaveLength(1);
        expect(applied[0]).toEqual({ type: 'toast', text: 'hi' });
        const snap = clientPerfSnapshot(false) as any;
        expect(snap.patch.transport.count).toBeGreaterThan(0);
        expect(snap.patch.transport.p99_ms).toBeGreaterThanOrEqual(0);
        expect(snap.patch.paint.count).toBeGreaterThan(0);
        expect(snap.patch.paint.p99_ms).toBeGreaterThan(0);
        transport.close();
    });
});
