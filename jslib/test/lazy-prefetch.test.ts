import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { prefetchPageAssets } from '../src/desk/lazy-page';
import {
    prefetchChartExtras, prefetchChartLayout, prefetchChartSettings,
} from '../src/desk/chart-extras-api';
import {
    prefetchChartBook, prefetchChartCompare, prefetchChartDock,
} from '../src/desk/chart-widgets-api';
import { prefetchChartVp } from '../src/desk/chart-vp-api';

describe('lazy page prefetch', () => {
    const originalDocument = (globalThis as any).document;
    const originalWindow = (globalThis as any).window;
    let links: any[] = [];

    beforeEach(() => {
        links = [];
        (globalThis as any).window = {};
        (globalThis as any).document = {
            querySelectorAll: () => [],
            querySelector: () => null,
            createElement: (tag: string) => {
                const node: any = {
                    tag, rel: '', as: '', href: '', dataset: {},
                    className: '', style: { length: 0, setProperty() {} },
                    classList: { add() {} },
                    appendChild() {},
                };
                links.push(node);
                return node;
            },
            head: { appendChild: () => undefined },
        };
    });

    afterEach(() => {
        (globalThis as any).document = originalDocument;
        (globalThis as any).window = originalWindow;
    });

    it('prefetches script and page style once per route', () => {
        prefetchPageAssets('desk-tv.js');
        prefetchPageAssets('desk-tv.js');
        const prefetched = links.filter((node) => node.rel === 'prefetch');
        expect(prefetched.map((node) => node.as).sort()).toEqual(['script', 'style']);
        expect(prefetched.find((node) => node.as === 'script')!.href)
            .toContain('./desk-tv.js?v=');
        expect(prefetched.find((node) => node.as === 'style')!.href)
            .toContain('./desk-pages.css?v=');
    });

    it('does not prefetch page css for bundles that do not need it', () => {
        prefetchPageAssets('desk-aux.js');
        const prefetched = links.filter((node) => node.rel === 'prefetch');
        expect(prefetched.map((node) => node.as)).toEqual(['script']);
    });

    it('prefetches chart extras chunks once on hover prefetch', () => {
        prefetchChartExtras();
        prefetchChartExtras();
        prefetchChartLayout();
        prefetchChartSettings();
        const hrefs = links.filter((node) => node.rel === 'prefetch')
            .map((node) => node.href);
        for (const file of ['desk-chart-extras.js',
            'desk-chart-layout.js', 'desk-chart-settings.js']) {
            expect(hrefs.filter((href) =>
                String(href).includes(`./${file}?v=`))).toHaveLength(1);
        }
    });

    it('prefetches widget and vp chunks once on hover / idle prefetch', () => {
        prefetchChartDock();
        prefetchChartDock();
        prefetchChartBook();
        prefetchChartBook();
        prefetchChartCompare();
        prefetchChartVp();
        prefetchChartVp();
        const hrefs = links.filter((node) => node.rel === 'prefetch')
            .map((node) => node.href);
        for (const file of ['desk-chart-dock.js', 'desk-chart-book.js',
            'desk-chart-compare.js', 'desk-chart-vp.js']) {
            expect(hrefs.filter((href) =>
                String(href).includes(`./${file}?v=`))).toHaveLength(1);
        }
    });
});
