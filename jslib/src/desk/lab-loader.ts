/**
 * 策略实验室懒加载器（与 `code-editor.ts` 同一套做法 ✓）
 *
 * 1. 第一次打开「策略实验室」时插 `<script src="./desk-lab.js">`；
 * 2. 加载器缓存 Promise，重复点击不会重复下载；
 * 3. 失败只弹 toast，不影响其它页面。
 */
import type { LabPage } from './lab-page';
import { assetVersion } from './lazy-page';
import { ensurePhase7EnDict } from './phase7-en-loader';

export interface LabBundle {
    create(options: Record<string, unknown>): LabPage;
}

declare global {
    interface Window {
        DeskLabBundle?: LabBundle;
        __deskLabLoading?: Promise<LabBundle>;
    }
}

export function loadLabBundle(): Promise<LabBundle> {
    // English mode: wait for the Phase 7 dictionary chunk before instantiating the page.
    return ensurePhase7EnDict().catch(() => null).then(() => loadLabBundleCore());
}

function loadLabBundleCore(): Promise<LabBundle> {
    if (window.DeskLabBundle?.create) {
        return Promise.resolve(window.DeskLabBundle);
    }
    if (window.__deskLabLoading) return window.__deskLabLoading;
    const promise = new Promise<LabBundle>((resolve, reject) => {
        const script = document.createElement('script');
        script.src = `./desk-lab.js?v=${assetVersion()}`;
        script.async = true;
        script.onload = () => {
            const bundle = window.DeskLabBundle;
            if (bundle?.create) resolve(bundle);
            else reject(new Error('desk-lab.js 加载了但没有挂上全局对象'));
        };
        script.onerror = () => reject(new Error('desk-lab.js 加载失败'));
        document.head.appendChild(script);
    });
    window.__deskLabLoading = promise;
    return promise;
}
