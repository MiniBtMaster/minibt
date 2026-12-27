/** 合约概览气泡按需加载：desk-symbol-preview.js ✓ */
import { loadPageBundle } from './lazy-page';

export interface SymbolPreviewBundle {
    SymbolPreview: typeof import('./symbol-preview').SymbolPreview;
}

export function loadSymbolPreviewBundle(): Promise<SymbolPreviewBundle> {
    return loadPageBundle<SymbolPreviewBundle>(
        'symbol-preview', 'desk-symbol-preview.js',
        'DeskSymbolPreviewBundle');
}
