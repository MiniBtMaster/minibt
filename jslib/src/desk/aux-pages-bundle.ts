/** 辅助页面（首页 / 日志 / 工作台 / 命令面板）：按需懒加载 ✓
 * 标的资讯页（SymbolInfoPage）已拆到 desk-aux-symbol.js（低频且依赖面板多）✓ */
export { HomePage } from './home-page';
export { LogPage } from './log-page';
export { AlertCenterPage, ReplayLabPage, WorkspacePage } from './workspace-pages';
export { CommandPalette } from './command-palette';
