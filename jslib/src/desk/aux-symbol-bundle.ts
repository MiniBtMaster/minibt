/** 标的资讯页（SymbolInfoPage）：低频页面，独立懒加载 chunk ✓
 *
 * 拆出原因：它会带入 panels/news、quote-header、technical、data-grid 等面板，
 * 让 `desk-aux.js` 长期卡在 90% 路由预算；只有点击「标的资讯」时才需要 ✓ */
export { SymbolInfoPage } from './symbol-info';
