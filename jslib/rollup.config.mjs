import path from 'node:path';
import { fileURLToPath } from 'node:url';
import typescript from '@rollup/plugin-typescript';
import { nodeResolve } from '@rollup/plugin-node-resolve';
import terser from '@rollup/plugin-terser';
import commonjs from '@rollup/plugin-commonjs';

/** 编辑器语言包复用的 CodeMirror 运行时 → 全局名（和 editor-bundle.ts 导出对应）✓ */
const EDITOR_SHARED_GLOBALS = {
  '@codemirror/state': '__DeskEdState',
  '@codemirror/view': '__DeskEdView',
  '@codemirror/language': '__DeskEdLanguage',
  '@codemirror/autocomplete': '__DeskEdAutocomplete',
  '@codemirror/lint': '__DeskEdLint',
  '@codemirror/commands': '__DeskEdCommands',
  '@codemirror/search': '__DeskEdSearch',
  '@lezer/common': '__DeskEdLezerCommon',
  '@lezer/highlight': '__DeskEdLezerHighlight',
  '@lezer/lr': '__DeskEdLezerLr',
};

function externalEditorShared() {
  return {
    name: 'external-editor-shared',
    resolveId(source) {
      if (Object.prototype.hasOwnProperty.call(EDITOR_SHARED_GLOBALS, source)) {
        return { id: source, external: true };
      }
      return null;
    },
  };
}

const LAZY_TOOLBOX_HOST = fileURLToPath(
  new URL('./src/desk/chart-toolbox-lazy.ts', import.meta.url));

/** desk core 构建：Handler 的 ToolBox 工厂改为懒加载代理（库构建不变）✓ */
function lazyToolboxHost() {
  return {
    name: 'lazy-toolbox-host',
    resolveId(source) {
      const name = String(source || '').replace(/\.ts$/, '');
      if (name === './toolbox-host' || name === 'toolbox-host'
          || name.endsWith('/toolbox-host')) {
        return LAZY_TOOLBOX_HOST;
      }
      return null;
    },
  };
}

const JSLIB_ROOT = fileURLToPath(new URL('.', import.meta.url));

/** 画线工具箱 chunk 里与 core 重叠的基础模块 → 复用 DeskChartCommon ✓ */
const TOOLBOX_SHARED = new Set([
  'src/drawing/drawing.ts',
  'src/drawing/options.ts',
  'src/drawing/pane-renderer.ts',
  'src/drawing/pane-view.ts',
  'src/drawing/document.ts',
  'src/drawing/cross-symbol.ts',
  'src/drawing/magnet.ts',
  'src/drawing/sync-scope.ts',
  'src/plugin-base.ts',
  'src/helpers/canvas-rendering.ts',
  'src/helpers/assertions.ts',
  'src/horizontal-line/horizontal-line.ts',
  'src/horizontal-line/pane-renderer.ts',
  'src/horizontal-line/pane-view.ts',
  'src/horizontal-line/axis-view.ts',
  'src/shapes/pattern-metrics.ts',
  'src/desk/menu.ts',
].map((file) => path.resolve(JSLIB_ROOT, file).replace(/\\/g, '/').toLowerCase()));

function externalToolboxShared() {
  return {
    name: 'external-toolbox-shared',
    resolveId(source, importer) {
      if (!importer || !source.startsWith('.')) return null;
      const base = path.resolve(
        path.dirname(importer), source.replace(/\.ts$/, ''));
      const withExt = `${base}.ts`.replace(/\\/g, '/').toLowerCase();
      if (TOOLBOX_SHARED.has(withExt)) {
        return { id: 'desk-chart-common', external: true };
      }
      return null;
    },
  };
}

function externalRailShared() {
  const shared = new Set([
    'src/desk/watch-store.ts', 'src/desk/menu.ts',
  ].map((file) => path.resolve(JSLIB_ROOT, file).replace(/\\/g, '/').toLowerCase()));
  return {
    name: 'external-rail-shared',
    resolveId(source, importer) {
      if (!importer || !source.startsWith('.')) return null;
      const base = path.resolve(
        path.dirname(importer), source.replace(/\.ts$/, ''));
      const withExt = `${base}.ts`.replace(/\\/g, '/').toLowerCase();
      if (shared.has(withExt)) {
        return { id: 'desk-chart-common', external: true };
      }
      return null;
    },
  };
}

/** ChartPage / LocalChartPage 共享底层 → 外部引用全局 DeskChartCommon ✓ */
function externalChartCommon() {
  return {
    name: 'external-chart-common',
    resolveId(source) {
      if (source === './chart-common' || source === './chart-common.ts') {
        return { id: 'desk-chart-common', external: true };
      }
      return null;
    },
  };
}

/**
 * 图表页（ChartPage / LocalChartPage）内部对共享模块的直接引用：
 * `chart-page-shared` / `drawing/options` 已在 desk-chart-core.js 打包并挂到
 * `DeskChartCommon`，页面包直接 external 引用它，不再各自重复携带整条依赖链
 * （theme / chart-icon-catalog / chart-dialogs-lazy / lazy-page …）✓
 */
function externalChartPageShared() {
  const shared = new Set(['./chart-page-shared', '../drawing/options']);
  return {
    name: 'external-chart-page-shared',
    resolveId(source) {
      const name = String(source || '').replace(/\.ts$/, '');
      if (shared.has(name)) return { id: 'desk-chart-common', external: true };
      return null;
    },
  };
}

/** 页面里的画线同步 / 回放交易控件 → 外部引用 DeskChartCommonExtra ✓ */
function externalChartCommonExtra() {
  return {
    name: 'external-chart-common-extra',
    resolveId(source) {
      const name = String(source || '').replace(/\.ts$/, '');
      if (name === './drawings-sync' || name === './replay-ticket') {
        return { id: 'desk-chart-common-extra', external: true };
      }
      return null;
    },
  };
}

/** 扩展弹窗共享模块（theme / emit / menu / chart-view / chart-settings /
 *  compare / icon-catalog）复用 chart-core 的 DeskChartCommon，避免三个
 *  按需 chunk 各自重复打包同一份共享代码 ✓ */
function externalChartShared() {
  const shared = new Set([
    './theme', './menu', './compare', './compare-core', './chart-view',
    './chart-settings', './chart-icon-catalog', '../panels/emit',
    '../general/legend',
  ]);
  return {
    name: 'external-chart-shared',
    resolveId(source) {
      const name = String(source || '').replace(/\.ts$/, '');
      if (shared.has(name)) return { id: 'desk-chart-common', external: true };
      return null;
    },
  };
}

export default [
  {
    // minibt desk app（报价 + 看盘）：IIFE，全局 `Desk`
    //
    // ⚠ 编辑器（CodeMirror 6）用**动态 import** → 单独成块 `desk-editor.js`，
    //   只有点开「代码」页签才下载，首屏 `desk.js` 体积不变 ✓
    input: 'src/desk/index.ts',
    output: {
      file: 'dist/desk.js',
      format: 'iife',
      name: 'Desk',
      globals: {
        'lightweight-charts': 'LightweightCharts',
      },
    },
    external: ['lightweight-charts'],
    plugins: [
      typescript({ tsconfig: './tsconfig.json' }),
      terser({ compress: { passes: 2 } }),
    ],
  },
  {
    // 策略实验室（lab-page）：首屏最大的一块，**懒加载** ✓
    input: 'src/desk/lab-bundle.ts',
    output: {
      file: 'dist/desk-lab.js',
      format: 'iife',
      name: 'DeskLabBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 策略回测 / 参数优化页：按需打开，懒加载 ✓
    input: 'src/desk/strategy-bundle.ts',
    output: {
      file: 'dist/desk-strategy.js',
      format: 'iife',
      name: 'DeskStrategyBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 扩展功能页（工作台 / 研究 / 数据 / 运维 / 定时 / 告警）：懒加载 ✓
    input: 'src/desk/suite-bundle.ts',
    output: {
      file: 'dist/desk-suite.js',
      format: 'iife',
      name: 'DeskSuiteBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 资讯中心（快讯 / 要闻 / 日历）：懒加载 ✓
    input: 'src/desk/info-bundle.ts',
    output: {
      file: 'dist/desk-info.js',
      format: 'iife',
      name: 'DeskInfoBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 筛选器（报价字段条件筛选）：懒加载 ✓
    input: 'src/desk/screener-bundle.ts',
    output: {
      file: 'dist/desk-screener.js',
      format: 'iife',
      name: 'DeskScreenerBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 设置页：懒加载 ✓
    input: 'src/desk/settings-bundle.ts',
    output: {
      file: 'dist/desk-settings.js',
      format: 'iife',
      name: 'DeskSettingsBundle',
      // 设置页内的工具参数弹窗用 `await import('../drawing/tool-settings')`；
      // IIFE 不支持 code splitting → 内联进设置页 chunk ✓
      inlineDynamicImports: true,
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 设置页「图表配置 / 图表颜色」子页：首次打开该子页时才加载 ✓
    input: 'src/desk/settings-panels-bundle.ts',
    output: {
      file: 'dist/desk-settings-panels.js',
      format: 'iife',
      name: 'DeskSettingsPanelsBundle',
      // 工具参数弹窗用 `await import('../drawing/tool-settings')`；
      // IIFE 不支持 code splitting → 内联进该子页 chunk ✓
      inlineDynamicImports: true,
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 设置页中低频子页（模拟账户 / 资讯数据源 / 告警通道）：按需加载 ✓
    input: 'src/desk/settings-pages-bundle.ts',
    output: {
      file: 'dist/desk-settings-pages.js',
      format: 'iife',
      name: 'DeskSettingsPagesBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 设置页「模拟账户」子页（含 mini-chart）：按需加载 ✓
    input: 'src/desk/settings-sim-bundle.ts',
    output: {
      file: 'dist/desk-settings-sim.js',
      format: 'iife',
      name: 'DeskSettingsSimBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 指标和策略列表页：懒加载 ✓
    input: 'src/desk/tv-bundle.ts',
    output: {
      file: 'dist/desk-tv.js',
      format: 'iife',
      name: 'DeskTvBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 低频浮层（登录框 / AI 悬浮窗）：懒加载 ✓
    input: 'src/desk/overlays-bundle.ts',
    output: {
      file: 'dist/desk-overlays.js',
      format: 'iife',
      name: 'DeskOverlaysBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 辅助页面（首页 / 日志 / 工作台 / 命令面板）：懒加载 ✓
    input: 'src/desk/aux-pages-bundle.ts',
    output: {
      file: 'dist/desk-aux.js',
      format: 'iife',
      name: 'DeskAuxBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 标的资讯页（SymbolInfoPage）：低频页面独立懒加载 ✓
    input: 'src/desk/aux-symbol-bundle.ts',
    output: {
      file: 'dist/desk-aux-symbol.js',
      format: 'iife',
      name: 'DeskAuxSymbolBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 模块 SDK 声明式面板（ModulePanelPage / buildModulePanelBody）：懒加载 ✓
    input: 'src/desk/module-panel-bundle.ts',
    output: {
      file: 'dist/desk-module-panel.js',
      format: 'iife',
      name: 'DeskModulePanelBundle',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 低频辅助（指标菜单 / 策略管理 / AI 提示词 / PI 提醒）：懒加载 ✓
    input: 'src/desk/desk-extras-bundle.ts',
    output: {
      file: 'dist/desk-extras.js',
      format: 'iife',
      name: 'DeskExtrasBundle',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 首次进入 3 步任务卡（OnboardingCard）：懒加载 ✓
    input: 'src/desk/onboarding-bundle.ts',
    output: {
      file: 'dist/desk-onboarding.js',
      format: 'iife',
      name: 'DeskOnboardingBundle',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 合约概览气泡（SymbolPreview + Sparkline）：懒加载 ✓
    input: 'src/desk/symbol-preview-bundle.ts',
    output: {
      file: 'dist/desk-symbol-preview.js',
      format: 'iife',
      name: 'DeskSymbolPreviewBundle',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 行情报价页（QuotePage + 热力图 / 表格 / 底部滚动条）：懒加载 ✓
    input: 'src/desk/quote-page-bundle.ts',
    output: {
      file: 'dist/desk-quote.js',
      format: 'iife',
      name: 'DeskQuoteBundle',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 行情报价页热力图（Heatmap）：切换到热力图视图时按需加载 ✓
    input: 'src/desk/quote-heatmap-bundle.ts',
    output: {
      file: 'dist/desk-quote-heatmap.js',
      format: 'iife',
      name: 'DeskQuoteHeatmapBundle',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 行情报价英文词典（QUOTE_PAGE_EN）：仅英文界面才加载 ✓
    input: 'src/desk/quote-page-en-bundle.ts',
    output: {
      file: 'dist/desk-quote-en.js',
      format: 'iife',
      name: 'DeskQuotePageEn',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 实验室 / 回测优化 / 扩展页英文词典（PHASE7_EN）：仅英文界面打开这些页时加载 ✓
    input: 'src/desk/phase7-en-bundle.ts',
    output: {
      file: 'dist/desk-phase7-en.js',
      format: 'iife',
      name: 'DeskPhase7En',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 资讯中心 / 标的资讯 / 日志 / 工作台 / PI 助手 UI 英文词典（PHASE8_EN）✓
    input: 'src/desk/phase8-en-bundle.ts',
    output: {
      file: 'dist/desk-phase8-en.js',
      format: 'iife',
      name: 'DeskPhase8En',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 后端界面消息英文词典（PHASE9_EN：toast/status/alert/login/菜单）✓
    input: 'src/desk/phase9-en-bundle.ts',
    output: {
      file: 'dist/desk-phase9-en.js',
      format: 'iife',
      name: 'DeskPhase9En',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 图表共用层英文词典（CHART_EN）：仅英文界面才加载 ✓
    input: 'src/desk/chart-en-bundle.ts',
    output: {
      file: 'dist/desk-chart-en.js',
      format: 'iife',
      name: 'DeskChartEn',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 设置页英文词典（SETTINGS_EN）：仅英文界面才加载 ✓
    input: 'src/desk/settings-en-bundle.ts',
    output: {
      file: 'dist/desk-settings-en.js',
      format: 'iife',
      name: 'DeskSettingsEn',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 应用外壳英文词典（APP_EN）：仅英文界面启动时预拉 ✓
    input: 'src/desk/app-en-bundle.ts',
    output: {
      file: 'dist/desk-app-en.js',
      format: 'iife',
      name: 'DeskAppEn',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 首页 / 工作区英文词典（HOME_EN + WORKSPACE_EN）：仅英文界面加载 ✓
    input: 'src/desk/aux-en-bundle.ts',
    output: {
      file: 'dist/desk-aux-en.js',
      format: 'iife',
      name: 'DeskAuxEn',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // PI 对话窗口（PiChat）：懒加载 ✓
    input: 'src/desk/pi-chat-bundle.ts',
    output: {
      file: 'dist/desk-pi.js',
      format: 'iife',
      name: 'DeskPiBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 编辑器面板（EditorPanel）：懒加载 ✓
    input: 'src/desk/editor-panel-bundle.ts',
    output: {
      file: 'dist/desk-editor-panel.js',
      format: 'iife',
      name: 'DeskEditorPanelBundle',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 公共图表引擎（ChartPage / LocalChartPage 共享底层）：懒加载 ✓
    input: 'src/desk/chart-common-bundle.ts',
    output: {
      file: 'dist/desk-chart-core.js',
      format: 'iife',
      name: 'DeskChartCommon',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [lazyToolboxHost(), typescript({ tsconfig: './tsconfig.json' }),
      terser()],
  },
  {
    // 图表页低频公共模块（画线同步 / 回放交易控件）：全局 DeskChartCommonExtra ✓
    input: 'src/desk/chart-common-extra-bundle.ts',
    output: {
      file: 'dist/desk-chart-common-extra.js',
      format: 'iife',
      name: 'DeskChartCommonExtra',
      globals: { 'desk-chart-common': 'DeskChartCommon' },
    },
    plugins: [externalToolboxShared(),
      typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 图表右侧栏（ChartRightRail）：打开图表后按需加载 ✓
    input: 'src/desk/chart-rail-bundle.ts',
    output: {
      file: 'dist/desk-chart-rail.js',
      format: 'iife',
      name: 'DeskChartRailBundle',
      globals: { 'desk-chart-common': 'DeskChartCommon' },
    },
    plugins: [externalRailShared(),
      typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 图表导出 / 分享报告（低频）：首次导出或分享时加载 ✓
    input: 'src/desk/chart-report-bundle.ts',
    output: {
      file: 'dist/desk-chart-report.js',
      format: 'iife',
      name: 'DeskChartReport',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 全局画线浏览器 UI（含 tool-registry / extra-tools）：首次打开浏览器时加载 ✓
    input: 'src/desk/chart-global-browser-bundle.ts',
    output: {
      file: 'dist/desk-chart-global-browser.js',
      format: 'iife',
      name: 'DeskChartGlobalBrowser',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 图表低频对话框（预警 / 指标选择器 / 模板 / 商品搜索）：首次交互按需加载 ✓
    input: 'src/desk/chart-dialogs-bundle.ts',
    output: {
      file: 'dist/desk-chart-dialogs.js',
      format: 'iife',
      name: 'DeskChartDialogs',
      globals: {
        'desk-chart-common': 'DeskChartCommon',
      },
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 画线工具箱（ToolBox + 画线工具链）：首次画线时按需加载 ✓
    input: 'src/desk/chart-toolbox-bundle.ts',
    output: {
      file: 'dist/desk-chart-toolbox.js',
      format: 'iife',
      name: 'DeskChartToolbox',
      globals: {
        'lightweight-charts': 'LightweightCharts',
        'desk-chart-common': 'DeskChartCommon',
      },
    },
    external: ['lightweight-charts'],
    plugins: [externalToolboxShared(), externalChartCommon(),
      typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 图表大控件：底部账户面板 / 二级报价 / 比较商品各自按需加载 ✓
    input: 'src/desk/chart-dock-bundle.ts',
    output: {
      file: 'dist/desk-chart-dock.js',
      format: 'iife',
      name: 'DeskChartDock',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    input: 'src/desk/chart-book-bundle.ts',
    output: {
      file: 'dist/desk-chart-book.js',
      format: 'iife',
      name: 'DeskChartBook',
    },
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    input: 'src/desk/chart-compare-bundle.ts',
    output: {
      file: 'dist/desk-chart-compare.js',
      format: 'iife',
      name: 'DeskChartCompare',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 成交量分布（VP）自绘层：首次出现 VP 指标时才加载 ✓
    input: 'src/desk/chart-vp-bundle.ts',
    output: {
      file: 'dist/desk-chart-vp.js',
      format: 'iife',
      name: 'DeskChartVp',
      globals: { 'lightweight-charts': 'LightweightCharts' },
    },
    external: ['lightweight-charts'],
    plugins: [typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 图表设置 / 标记 / 背景弹窗：首次打开时按需加载 ✓
    input: 'src/desk/chart-settings-bundle.ts',
    output: {
      file: 'dist/desk-chart-settings.js',
      format: 'iife',
      name: 'DeskChartSettings',
      globals: {
        'lightweight-charts': 'LightweightCharts',
        'desk-chart-common': 'DeskChartCommon',
      },
    },
    external: ['lightweight-charts'],
    plugins: [externalChartShared(), externalChartCommon(),
      typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 布局管理 / 保存 / 参数弹窗：首次使用时按需加载 ✓
    input: 'src/desk/chart-layout-bundle.ts',
    output: {
      file: 'dist/desk-chart-layout.js',
      format: 'iife',
      name: 'DeskChartLayout',
      globals: {
        'lightweight-charts': 'LightweightCharts',
        'desk-chart-common': 'DeskChartCommon',
      },
    },
    external: ['lightweight-charts'],
    plugins: [externalChartShared(), externalChartCommon(),
      typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 图表二级扩展（指标 / 参数 / 交易相关弹窗）：第一次交互才加载 ✓
    input: 'src/desk/chart-extras-bundle.ts',
    output: {
      file: 'dist/desk-chart-extras.js',
      format: 'iife',
      name: 'DeskChartExtras',
      globals: {
        'lightweight-charts': 'LightweightCharts',
        'desk-chart-common': 'DeskChartCommon',
      },
    },
    external: ['lightweight-charts'],
    plugins: [externalChartShared(), externalChartCommon(),
      typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 实时图表页（ChartPage）：懒加载 ✓（共享底层走 DeskChartCommon）
    input: 'src/desk/chart-bundle.ts',
    output: {
      file: 'dist/desk-chart.js',
      format: 'iife',
      name: 'DeskChartBundle',
      globals: {
        'lightweight-charts': 'LightweightCharts',
        'desk-chart-common': 'DeskChartCommon',
        'desk-chart-common-extra': 'DeskChartCommonExtra',
      },
    },
    external: ['lightweight-charts'],
    plugins: [externalChartPageShared(), externalChartCommon(),
      externalChartCommonExtra(),
      typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 本地图表页（LocalChartPage）：懒加载 ✓（共享底层走 DeskChartCommon）
    input: 'src/desk/local-chart-bundle.ts',
    output: {
      file: 'dist/desk-local-chart.js',
      format: 'iife',
      name: 'DeskLocalChartBundle',
      globals: {
        'lightweight-charts': 'LightweightCharts',
        'desk-chart-common': 'DeskChartCommon',
        'desk-chart-common-extra': 'DeskChartCommonExtra',
      },
    },
    external: ['lightweight-charts'],
    plugins: [externalChartPageShared(), externalChartCommon(),
      externalChartCommonExtra(),
      typescript({ tsconfig: './tsconfig.json' }), terser()],
  },
  {
    // 真终端（xterm.js）：**单独一个 IIFE**，全局 `DeskXterm`，
    // 第一次点开「终端」页签才插 <script> 懒加载 ✓（首屏 desk.js 体积不变）
    input: 'src/desk/xterm-bundle.ts',
    output: {
      file: 'dist/desk-xterm.js',
      format: 'iife',
      name: 'DeskXtermBundle',
    },
    plugins: [
      nodeResolve({ browser: true, preferBuiltins: false }),
      commonjs({ include: /node_modules/, transformMixedEsModules: true }),
      typescript({ tsconfig: './tsconfig.json' }),
      terser(),
    ],
  },
  {
    // 编辑器（CodeMirror 6）：**单独一个 IIFE**，全局 `DeskCodeEditor`，
    // 由 `code-editor.ts` 在第一次打开「代码」页签时 `<script>` 懒加载 ✓
    input: 'src/desk/editor-bundle.ts',
    output: {
      file: 'dist/desk-editor.js',
      format: 'iife',
      name: 'DeskCodeEditorBundle',
    },
    plugins: [
      // CodeMirror 是 ESM 包 → 必须 node-resolve 才能真正打进来 ✓
      nodeResolve({ browser: true, preferBuiltins: false }),
      // ★ `codemirror-languageserver` 依赖 CJS 的
      //   `vscode-languageserver-protocol`（具名导出 ESM 看不到）→ 必须转换 ✓
      commonjs({ include: /node_modules/, transformMixedEsModules: true }),
      typescript({ tsconfig: './tsconfig.json' }),
      terser(),
    ],
  },
  {
    // 编辑器语言包（Markdown / JSON）：按需懒加载 ✓
    input: 'src/desk/editor-langs-bundle.ts',
    output: {
      file: 'dist/desk-editor-langs.js',
      format: 'iife',
      name: 'DeskEditorLangsBundle',
      globals: EDITOR_SHARED_GLOBALS,
    },
    external: Object.keys(EDITOR_SHARED_GLOBALS),
    plugins: [
      externalEditorShared(),
      nodeResolve({ browser: true, preferBuiltins: false }),
      commonjs({ include: /node_modules/, transformMixedEsModules: true }),
      typescript({ tsconfig: './tsconfig.json' }),
      terser(),
    ],
  },
  {
    // 编辑器语言服务（jedi / WebSocket LSP）：编辑器挂载后再按需加载 ✓
    input: 'src/desk/editor-lsp-bundle.ts',
    output: {
      file: 'dist/desk-editor-lsp.js',
      format: 'iife',
      name: 'DeskEditorLspBundle',
      globals: EDITOR_SHARED_GLOBALS,
    },
    external: Object.keys(EDITOR_SHARED_GLOBALS),
    plugins: [
      externalEditorShared(),
      nodeResolve({ browser: true, preferBuiltins: false }),
      commonjs({ include: /node_modules/, transformMixedEsModules: true }),
      typescript({ tsconfig: './tsconfig.json' }),
      terser(),
    ],
  },
  {
    // 编辑器 diff 合并视图（@codemirror/merge）：只 showDiff 时加载 ✓
    input: 'src/desk/editor-merge-bundle.ts',
    output: {
      file: 'dist/desk-editor-merge.js',
      format: 'iife',
      name: 'DeskEditorMergeBundle',
      globals: EDITOR_SHARED_GLOBALS,
    },
    external: Object.keys(EDITOR_SHARED_GLOBALS),
    plugins: [
      externalEditorShared(),
      nodeResolve({ browser: true, preferBuiltins: false }),
      commonjs({ include: /node_modules/, transformMixedEsModules: true }),
      typescript({ tsconfig: './tsconfig.json' }),
      terser(),
    ],
  },
  {
    // 编辑器 Vim 模式（可选）：只在设置里切到 Vim 时懒加载 ✓
    input: 'src/desk/editor-vim-bundle.ts',
    output: {
      file: 'dist/desk-editor-vim.js',
      format: 'iife',
      name: 'DeskEditorVimBundle',
      globals: EDITOR_SHARED_GLOBALS,
    },
    external: Object.keys(EDITOR_SHARED_GLOBALS),
    plugins: [
      externalEditorShared(),
      nodeResolve({ browser: true, preferBuiltins: false }),
      commonjs({ include: /node_modules/, transformMixedEsModules: true }),
      typescript({ tsconfig: './tsconfig.json' }),
      terser(),
    ],
  },
  {
    input: 'src/index.ts',
    output: {
      file: 'dist/bundle.js',
      format: 'iife',
      name: 'Lib',
      globals: {
        'lightweight-charts': 'LightweightCharts',
      },
    },
    external: ['lightweight-charts'],
    plugins: [
      typescript(),
      terser(),
    ],
  },
];
