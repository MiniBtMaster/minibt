// Copies build artifacts into the python package.
// Layout produced in pylightcharts/js/:
//   bundle.js               - our bridge + drawing plugins (IIFE, global `Lib`)
//   lightweight-charts.js   - upstream standalone build (global `LightweightCharts`)
//   styles.css              - chart UI styles
//   index.html              - the webview host page
import { createHash } from 'node:crypto';
import { copyFile, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url)); // jslib/scripts
const jslib = resolve(here, '..');
const target = resolve(jslib, '..', 'pylightcharts', 'js');

const LWC_STANDALONE = resolve(
  jslib,
  'node_modules', 'lightweight-charts', 'dist',
  'lightweight-charts.standalone.production.js',
);

const INDEX_HTML = `<!DOCTYPE html>
<html lang="">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>pylightcharts</title>
    <link rel="stylesheet" href="./styles.css">
    <script src="./lightweight-charts.js"></script>
    <style>
    body { margin: 0; padding: 0; overflow: hidden; background: #000; }
    </style>
</head>
<body>
    <div id="container"></div>
    <script src="./bundle.js"></script>
</body>
</html>
`;

const steps = [
  ['bundle.js', resolve(jslib, 'dist', 'bundle.js')],
  ['styles.css', resolve(jslib, 'src', 'general', 'styles.css')],
  ['lightweight-charts.js', LWC_STANDALONE],
  // minibt desk（报价 + 看盘）：脚本 + 样式 + 宿主页
  ['desk.js', resolve(jslib, 'dist', 'desk.js')],
  // 编辑器（CodeMirror）：懒加载，点「代码」页签才下载 ✓
  ['desk-editor.js', resolve(jslib, 'dist', 'desk-editor.js')],
  // 编辑器语言包（Markdown / JSON）：打开 md / json 才下载 ✓
  ['desk-editor-langs.js', resolve(jslib, 'dist', 'desk-editor-langs.js')],
  // 编辑器语言服务（LSP）：编辑器挂载后再按需加载 ✓
  ['desk-editor-lsp.js', resolve(jslib, 'dist', 'desk-editor-lsp.js')],
  // 编辑器 diff 合并视图：只 showDiff 时加载 ✓
  ['desk-editor-merge.js', resolve(jslib, 'dist', 'desk-editor-merge.js')],
  // 编辑器 Vim 模式（可选懒加载；默认关闭）✓
  ['desk-editor-vim.js', resolve(jslib, 'dist', 'desk-editor-vim.js')],
  // 真终端（xterm.js）：懒加载，第一次点「终端」页签才下载 ✓
  ['desk-xterm.js', resolve(jslib, 'dist', 'desk-xterm.js')],
  ['desk-xterm.css', resolve(
    jslib, 'node_modules', '@xterm', 'xterm', 'css', 'xterm.css')],
  // 策略实验室（懒加载：点「策略实验室」才下载 ✓）
  ['desk-lab.js', resolve(jslib, 'dist', 'desk-lab.js')],
  // 策略回测 / 参数优化页（懒加载 ✓）
  ['desk-strategy.js', resolve(jslib, 'dist', 'desk-strategy.js')],
  // 扩展功能页（工作台 / 研究 / 数据 / 运维 / 定时 / 告警，懒加载 ✓）
  ['desk-suite.js', resolve(jslib, 'dist', 'desk-suite.js')],
  // 资讯中心（懒加载 ✓）
  ['desk-info.js', resolve(jslib, 'dist', 'desk-info.js')],
  // 筛选器（报价字段条件筛选，懒加载 ✓）
  ['desk-screener.js', resolve(jslib, 'dist', 'desk-screener.js')],
  // 设置页 / 指标和策略列表（懒加载 ✓）
  ['desk-settings.js', resolve(jslib, 'dist', 'desk-settings.js')],
  // 设置页「图表配置 / 图表颜色」子页（首次打开子页时加载 ✓）
  ['desk-settings-panels.js', resolve(jslib, 'dist', 'desk-settings-panels.js')],
  // 设置页中低频子页（模拟账户 / 资讯数据源 / 告警通道）按需加载 ✓
  ['desk-settings-pages.js', resolve(jslib, 'dist', 'desk-settings-pages.js')],
  // 设置页「模拟账户」子页按需加载 ✓
  ['desk-settings-sim.js', resolve(jslib, 'dist', 'desk-settings-sim.js')],
  ['desk-tv.js', resolve(jslib, 'dist', 'desk-tv.js')],
  // 模块 SDK 声明式面板：首次打开模块面板时加载 ✓
  ['desk-module-panel.js', resolve(jslib, 'dist', 'desk-module-panel.js')],
  // 低频辅助（指标菜单 / 策略管理 / AI 提示词 / PI 提醒）：按需加载 ✓
  ['desk-extras.js', resolve(jslib, 'dist', 'desk-extras.js')],
  // 首次进入 3 步任务卡：按需加载 ✓
  ['desk-onboarding.js', resolve(jslib, 'dist', 'desk-onboarding.js')],
  // 合约概览气泡：按需加载 ✓
  ['desk-symbol-preview.js', resolve(jslib, 'dist', 'desk-symbol-preview.js')],
  // 行情报价页：首次打开报价页时加载 ✓
  ['desk-quote.js', resolve(jslib, 'dist', 'desk-quote.js')],
  // 行情报价页热力图（切换到热力图视图时才加载 ✓）
  ['desk-quote-heatmap.js', resolve(jslib, 'dist', 'desk-quote-heatmap.js')],
  // 行情报价英文词典（仅英文界面才加载 ✓）
  ['desk-quote-en.js', resolve(jslib, 'dist', 'desk-quote-en.js')],
  // 实验室 / 回测优化 / 扩展页英文词典（仅英文界面才加载 ✓）
  ['desk-phase7-en.js', resolve(jslib, 'dist', 'desk-phase7-en.js')],
  // 资讯中心 / 标的资讯 / 日志 / 工作台 / PI 助手 UI 英文词典（仅英文界面才加载 ✓）
  ['desk-phase8-en.js', resolve(jslib, 'dist', 'desk-phase8-en.js')],
  // 后端界面消息英文词典（仅英文界面才加载 ✓）
  ['desk-phase9-en.js', resolve(jslib, 'dist', 'desk-phase9-en.js')],
  // 图表共用层英文词典（仅英文界面才加载 ✓）
  ['desk-chart-en.js', resolve(jslib, 'dist', 'desk-chart-en.js')],
  // 设置页英文词典（仅英文界面才加载 ✓）
  ['desk-settings-en.js', resolve(jslib, 'dist', 'desk-settings-en.js')],
  // 应用外壳英文词典（仅英文界面启动时预拉 ✓）
  ['desk-app-en.js', resolve(jslib, 'dist', 'desk-app-en.js')],
  // 首页 / 工作区英文词典（仅英文界面打开 aux 页时加载 ✓）
  ['desk-aux-en.js', resolve(jslib, 'dist', 'desk-aux-en.js')],
  // PI 对话（PiChat）：懒加载 ✓
  ['desk-pi.js', resolve(jslib, 'dist', 'desk-pi.js')],
  // 辅助页面（首页 / 标的资讯 / 日志 / 工作台 / 命令面板）：懒加载 ✓
  ['desk-aux.js', resolve(jslib, 'dist', 'desk-aux.js')],
  // 标的资讯页（SymbolInfoPage）：低频页面独立懒加载 ✓
  ['desk-aux-symbol.js', resolve(jslib, 'dist', 'desk-aux-symbol.js')],
  // 低频浮层（登录框 / AI 悬浮窗）：懒加载 ✓
  ['desk-overlays.js', resolve(jslib, 'dist', 'desk-overlays.js')],
  // 编辑器面板 / 本地图表页 / 实时图表页（P1-4）：懒加载 ✓
  ['desk-editor-panel.js', resolve(jslib, 'dist', 'desk-editor-panel.js')],
  // 公共图表引擎（ChartPage / LocalChartPage 共享底层）✓
  ['desk-chart-core.js', resolve(jslib, 'dist', 'desk-chart-core.js')],
  // 图表页低频公共模块（画线同步 / 回放交易控件）✓
  ['desk-chart-common-extra.js',
    resolve(jslib, 'dist', 'desk-chart-common-extra.js')],
  // 图表右侧栏（自选 / 预警 / 审计导出）：打开图表后按需加载 ✓
  ['desk-chart-rail.js', resolve(jslib, 'dist', 'desk-chart-rail.js')],
  // 全局画线浏览器 UI（首次打开浏览器时按需加载 ✓）
  ['desk-chart-global-browser.js', resolve(jslib, 'dist', 'desk-chart-global-browser.js')],
  // 图表导出 / 分享报告（首次导出 / 分享时加载 ✓）
  ['desk-chart-report.js', resolve(jslib, 'dist', 'desk-chart-report.js')],
  // 图表低频对话框（预警 / 指标选择器 / 模板 / 商品搜索；首次交互按需）✓
  ['desk-chart-dialogs.js', resolve(jslib, 'dist', 'desk-chart-dialogs.js')],
  // 画线工具箱（首次画线 / 打开工具箱时按需加载 ✓）
  ['desk-chart-toolbox.js', resolve(jslib, 'dist', 'desk-chart-toolbox.js')],
  // 图表大控件：账户面板 / 二级报价 / 比较商品各自按需加载 ✓
  ['desk-chart-dock.js', resolve(jslib, 'dist', 'desk-chart-dock.js')],
  ['desk-chart-book.js', resolve(jslib, 'dist', 'desk-chart-book.js')],
  ['desk-chart-compare.js', resolve(jslib, 'dist', 'desk-chart-compare.js')],
  // 成交量分布（VP）自绘层（首次出现 VP 指标按需加载 ✓）
  ['desk-chart-vp.js', resolve(jslib, 'dist', 'desk-chart-vp.js')],
  // 图表设置 / 布局 / 其余扩展弹窗（首次交互按需加载 ✓）
  ['desk-chart-settings.js', resolve(jslib, 'dist', 'desk-chart-settings.js')],
  ['desk-chart-layout.js', resolve(jslib, 'dist', 'desk-chart-layout.js')],
  ['desk-chart-extras.js', resolve(jslib, 'dist', 'desk-chart-extras.js')],
  ['desk-local-chart.js', resolve(jslib, 'dist', 'desk-local-chart.js')],
  ['desk-chart.js', resolve(jslib, 'dist', 'desk-chart.js')],
  ['desk.css', resolve(jslib, 'src', 'desk', 'desk.css')],
  // 懒加载页面样式（PI / 策略实验室 / 扩展功能 / 参数优化等）按需加载 ✓
  ['desk-pages.css', resolve(jslib, 'src', 'desk', 'desk-pages.css')],
  ['desk.html', resolve(jslib, 'src', 'desk', 'desk.html')],
];

await rm(target, { recursive: true, force: true });
await mkdir(target, { recursive: true });

// ★ 行尾统一成 LF：`.gitattributes` 里源码是 `eol=lf`，但 `pylightcharts/js/*`
//   是 `-text`（字节级比对）。Windows 工作区里源码是 CRLF → 直接拷过去产物
//   也是 CRLF，而 Linux（CI）拷出来是 LF → `git diff --exit-code --
//   pylightcharts/js` 永远红。这里对**文本**产物强制 LF，两边构建字节一致 ✓
const TEXT_ASSETS = new Set(['styles.css', 'desk.css', 'desk-pages.css',
  'desk.html', 'desk-xterm.css']);

// 轻量 CSS 压缩：去注释 + 折叠空白（保留字符串 / 空格语义；
// `.foo {` 这类测试断言仍保持可读空格 ✓）
function minifyCss(css) {
  let out = '';
  let i = 0;
  let quote = '';
  while (i < css.length) {
    const ch = css[i];
    const next = css[i + 1];
    if (quote) {
      out += ch;
      if (ch === '\\') {
        out += css[i + 1] || '';
        i += 2;
        continue;
      }
      if (ch === quote) quote = '';
      i += 1;
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
      out += ch;
      i += 1;
      continue;
    }
    if (ch === '/' && next === '*') {
      const end = css.indexOf('*/', i + 2);
      i = end < 0 ? css.length : end + 2;
      continue;
    }
    if (/\s/.test(ch)) {
      while (i < css.length && /\s/.test(css[i])) i += 1;
      out += ' ';
      continue;
    }
    out += ch;
    i += 1;
  }
  return out.replace(/\s+}/g, '}').replace(/{\s+/g, '{').trim() + '\n';
}

const MINIFY_CSS = new Set(['desk.css', 'desk-pages.css', 'desk-xterm.css']);

for (const [name, from] of steps) {
  const to = resolve(target, name);
  await copyFile(from, to);
  if (MINIFY_CSS.has(name)) {
    const text = await readFile(to, 'utf8');
    await writeFile(to, minifyCss(text), 'utf8');
  }
  if (TEXT_ASSETS.has(name)) {
    const text = await readFile(to, 'utf8');
    const normalised = text.replace(/\r\n/g, '\n');
    if (normalised !== text) await writeFile(to, normalised, 'utf8');
  }
  console.log(`[pylightcharts] copied ${name}`);
}

// ★ 缓存击穿：desk.html 里的 desk.js / desk.css 带上构建版本号 ——
//   QtWebEngine 会把 file:// 的 JS/CSS 缓存住，改了 bundle 还跑老代码（✗），
//   加 `?v=<时间戳>` 每次构建都强制重新加载 ✓
// ★ 以前是 `Date.now().toString(36)`：每次构建 desk.html 都变 →
//   CI 的「产物是否最新」检查（`git diff -- pylightcharts/js`）**永远不可能通过** ✗
//   改成 **desk.js + desk.css 内容哈希**：内容不变 → 字节不变（可复现构建），
//   内容一变 → 版本号自动变，缓存击穿照样有效 ✓
const digest = createHash('sha256');
// ★ 把所有 desk 资源纳入内容哈希：任一懒加载 chunk 变化 → token 变 →
//   版本化 URL 自动换新，长期缓存也不会命中旧文件 ✓
const hashAssets = new Set(steps.map(([name]) => name).filter(
    (name) => name.startsWith('desk') && (name.endsWith('.js') || name.endsWith('.css'))));
for (const name of hashAssets) {
  digest.update(await readFile(resolve(target, name)));
}
// LWC 也带 ?v= 懒加载 → 内容变化时同步更新 token
try {
  digest.update(await readFile(resolve(target, 'lightweight-charts.js')));
} catch { /* ignore */ }
const stamp = digest.digest('hex').slice(0, 8);
const deskHtmlPath = resolve(target, 'desk.html');
let deskHtml = await readFile(deskHtmlPath, 'utf8');
// ⚠ 以前只在**没有** `?v=` 时才替换 → 第一次之后就把 token 冻住了，
//   之后每次构建 desk.html 的版本号都不变 → QtWebEngine 继续用**缓存里的旧
//   desk.js**，改了前端"永远不生效"（用户实测 ✗）。这里连旧 token 一起换 ✓
deskHtml = deskHtml
  .replace(/\.\/desk\.css(\?v=[^"]*)?/, `./desk.css?v=${stamp}`)
  .replace(/\.\/desk-xterm\.css(\?v=[^"]*)?/, `./desk-xterm.css?v=${stamp}`)
  .replace(/\.\/desk\.js(\?v=[^"]*)?/, `./desk.js?v=${stamp}`);
await writeFile(deskHtmlPath, deskHtml, 'utf8');
console.log(`[pylightcharts] desk.html cache-bust v=${stamp}`);

await writeFile(resolve(target, 'index.html'), INDEX_HTML, 'utf8');
console.log('[pylightcharts] wrote index.html');

// 资源体积预算（KB）：超过只警告，方便一眼看出回归
const BUDGET_KB = {
  'desk.js': 600,
  'desk.css': 320,
  'desk-pages.css': 260,
  'desk-chart-core.js': 680,
  'desk-chart-common-extra.js': 80,
  'desk-chart-rail.js': 180,
  'desk-chart-global-browser.js': 260,
  'desk-chart-report.js': 80,
  'desk-chart-dialogs.js': 160,
  'desk-chart-toolbox.js': 560,
  'desk-chart-dock.js': 160,
  'desk-chart-book.js': 120,
  'desk-chart-compare.js': 120,
  'desk-chart-vp.js': 120,
  'desk-chart-settings.js': 180,
  'desk-chart-layout.js': 180,
  'desk-chart-extras.js': 260,
  'desk-chart.js': 360,
  'desk-local-chart.js': 360,
  'desk-editor.js': 1000,
  'desk-editor-langs.js': 400,
  'desk-editor-lsp.js': 400,
  'desk-editor-merge.js': 200,
  'desk-aux.js': 400,
  'desk-aux-symbol.js': 120,
  'desk-overlays.js': 300,
  'desk-module-panel.js': 40,
  'desk-extras.js': 60,
  'desk-onboarding.js': 20,
  'desk-symbol-preview.js': 20,
  'desk-quote.js': 320,
  'desk-quote-heatmap.js': 80,
  // ★ 2026-12-26：报价页英文词典涨到 47.1KB（i18n 逐轮补词）→ 预算 40 → 56。
  //   再涨就该**拆词典**了（按页分块懒加载），别一路提预算 ✗
  'desk-quote-en.js': 56,
  'desk-phase7-en.js': 160,
  'desk-phase8-en.js': 100,
  'desk-phase9-en.js': 100,
  'desk-chart-en.js': 200,
  'desk-settings-en.js': 80,
  'desk-app-en.js': 60,
  'desk-aux-en.js': 40,
  'desk-settings.js': 320,
  'desk-settings-panels.js': 180,
  'desk-settings-pages.js': 130,
  'desk-settings-sim.js': 80,
};
const overBudget = [];
for (const [name, limit] of Object.entries(BUDGET_KB)) {
  try {
    const bytes = (await readFile(resolve(target, name))).length;
    const kb = bytes / 1024;
    const over = kb > limit;
    const near = !over && kb >= limit * 0.95;
    console.log(`[budget] ${name}: ${kb.toFixed(1)}KB / ${limit}KB`
      + (over ? ' OVER' : (near ? ' NEAR' : ' ok')));
    if (over) {
      overBudget.push(`${name} ${kb.toFixed(1)}KB > ${limit}KB`);
      console.warn(`[budget] ⚠ ${name} 超过预算 ${limit}KB（当前 ${kb.toFixed(1)}KB）`);
    } else if (near) {
      console.warn(`[budget] ⚠ ${name} 已接近预算（${kb.toFixed(1)}KB / ${limit}KB，达 95%）`);
    }
  } catch {
    // 可选 chunk 不存在时跳过
  }
}
if (overBudget.length && process.env.CI) {
  throw new Error(`资源预算超限：${overBudget.join('; ')}`);
}
console.log(`[pylightcharts] build complete -> ${target}`);
