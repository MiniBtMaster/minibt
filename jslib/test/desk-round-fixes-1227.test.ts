import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const root = resolve(__dirname, '../src/desk');
const read = (name: string): string => readFileSync(resolve(root, name), 'utf8');

describe('2026-12-27 小项修复护栏 ✓', () => {
    it('顶栏不再挂行情提醒 status 文本', () => {
        const app = read('app.ts');
        expect(app).not.toContain('topbar.append(this.logo, this.tabStrip, add, this.status,');
        expect(app).toContain('topbar.append(this.logo, homeStrip, add, this.tabStrip, topSpacer,\n');
        expect(app).toContain("topSpacer.className = 'desk-topbar-spacer';");
    });

    it('5 个登录接口固定在右侧行情源状态：未登录点重连打开登录框', () => {
        const rail = read('chart-side-rail.ts');
        expect(rail).toContain('onOpenLogin?: (kind: string) => void;');
        expect(rail).toContain('row.login_entry && this.options.onOpenLogin');
        expect(rail).toContain('this.options.onOpenLogin(kind);');
        expect(read('chart-page-shared.ts')).toContain(
            'onOpenLogin: (kind: string) => this.options.onOpenLogin?.(kind),');
        expect(read('chart-page.ts')).toContain('onOpenLogin?: (kind: string) => void;');
        expect(read('local-chart-page.ts')).toContain(
            'onOpenLogin?: (kind: string) => void;');
        const app = read('app.ts');
        expect(app.match(/onOpenLogin: \(kind\) => this\.openLogin\(kind as LoginKind\),/g)?.length)
            .toBeGreaterThanOrEqual(3);
    });

    it('画线工具栏嵌入式控件描边宽度为 0', () => {
        const css = read('desk.css');
        const box = css.split('.desk-draw-rail-box {')[1].split('}')[0];
        expect(box).toContain('border: 0 !important;');
        expect(box).not.toContain('border: 1px solid var(--desk-border) !important;');
    });

    it('最大化底部面板时工具栏 / 图表 / 底栏一起隐藏，恢复时一起显示', () => {
        for (const name of ['chart-page.ts', 'local-chart-page.ts']) {
            const src = read(name);
            const block = src.split('toggleDockMaximize(force?: boolean): boolean {')[1]
                .split('setMaximized')[0];
            expect(block, name).toContain('.desk-chart-toolbar');
            expect(block, name).toContain('setChromeVisible(false);');
            expect(block, name).toContain('setChromeVisible(true);');
            expect(block, name).toContain(
                'bottomBar = (this.bottomBar?.element');
        }
    });

    it('图表类型默认收藏为美国线 / K线图 / 面积图', () => {
        expect(read('chart-favorites.ts')).toContain(
            "DEFAULT_FAVORITE_CHART_TYPES: string[] = ['bar', 'candle', 'area'];");
    });

    it('行情报价空白处右键只弹刷新菜单；行右键保持不变', () => {
        const src = read('quote-page.ts');
        expect(src).toContain('private _refreshContracts(): void {');
        expect(src).toContain('this._refreshContracts();');
        expect(src).toContain('showMenu(event.clientX, event.clientY, [{\n                label: \'刷新\',');
        expect(src).toContain('event.stopPropagation();\n            const row = this.rowsByKey.get(key)');
    });

    it('筛选器页面切回不空白；筛选结果回填热力图保留 screener 范围', () => {
        const screener = read('screener-page.ts');
        expect(screener).toContain('show(): void {');
        expect(screener).toContain('hide(): void {');
        const app = read('app.ts');
        expect(app).toContain("page.element.style.display = key === id ? '' : 'none';");
        expect(read('quote-page.ts')).toContain(
            "const scopes = ['all', 'favorites', 'positions', 'table', 'screener'];");
    });

    it('行情断开时左上角指标标签插入断开行 + 重连按钮，并暂停加载提示', () => {
        const shared = read('chart-page-shared.ts');
        expect(shared).toContain("_syncMarketDisconnectRow(this: any, host: HTMLElement");
        expect(shared).toContain("button.textContent = ct('重连');");
        expect(shared).toContain("button.title = ct('重新连接行情源（点击后才尝试连接）');");
        expect(shared).toContain("payload.disconnected === true || status === 'disconnected'");
        expect(shared).toContain('this._clearChartStatus();');
        expect(shared).toContain("this.options?.onCommand?.('reconnect_source',");
        expect(read('chart-page.ts')).toContain('this._syncMarketDisconnectRow?.(host, cell);');
        expect(read('local-chart-page.ts')).toContain('this._syncMarketDisconnectRow?.(host, cell);');
        const css = read('desk.css');
        expect(css).toContain('.desk-market-disconnected-row {');
        expect(css).toContain('.desk-market-disconnected-btn {');
    });

    it('顶部全局搜索按钮及其后按钮右对齐', () => {
        const app = read('app.ts');
        expect(app).toContain("topSpacer.className = 'desk-topbar-spacer';");
        expect(app).toContain('topbar.append(this.logo, homeStrip, add, this.tabStrip, topSpacer,');
        expect(read('desk.css')).toContain('.desk-topbar-spacer { flex: 1 1 auto;');
    });

    it('图表设置弹窗在商品代码页提供时区选择，并接入全局默认 / 单图设置', () => {
        const dialog = read('chart-settings-dialog.ts');
        expect(dialog).toContain('CHART_TIMEZONE_OPTIONS');
        expect(dialog).toContain("pane.appendChild(row('时区', tzSelect));");
        expect(dialog).toContain("ctx.onSetting('timezone', v.timezone);");
        const panel = read('settings-chart-panel.ts');
        expect(panel).toContain("pg._row('default_timezone', '默认时区',");
        expect(read('chart-page.ts')).toContain("} else if (key === 'timezone') {");
        expect(read('local-chart-page.ts')).toContain("} else if (key === 'timezone') {");
        expect(read('chart-page-shared.ts')).toContain('tickMarkFormatter:');
        expect(read('chart-page-shared.ts')).toContain('timeFormatter:');
    });

    it('图表右上角信息提醒有关闭按钮；默认 10s 倒计时可在设置 10-60s 调整', () => {
        const shared = read('chart-page-shared.ts');
        expect(shared).toContain("statusClose.className = 'desk-chart-status-close';");
        expect(shared).toContain('this._clearChartStatus();');
        expect(shared).toContain('return [10, 20, 30, 40, 50, 60].includes(raw) ? raw : 10;');
        expect(shared).toContain('autoHideSeconds: this._chartStatusAutoHideSeconds(),');
        expect(read('desk.css')).toContain('.desk-chart-status-close {');
        const panel = read('settings-chart-panel.ts');
        expect(panel).toContain("pg._row('chart_status_auto_hide_seconds', '信息提醒自动关闭',");
        expect(panel).toContain('[10, 20, 30, 40, 50, 60]');
        const app = read('app.ts');
        expect(app).toContain("'chart_status_auto_hide_seconds'");
    });

    it('图表设置页面「每工具」改为「画线工具」', () => {
        const panel = read('settings-chart-panel.ts');
        expect(panel).toContain("'画线工具默认样式 / 参数'");
        expect(panel).toContain("'清除画线工具默认'");
        expect(panel).toContain("'画线工具默认值管理'");
        expect(panel).toContain("'添加 / 管理画线工具默认值'");
        expect(panel).not.toContain('每工具');
    });

    it('编辑器帮助英文版 + 帮助遮罩去掉 backdrop-filter 防拖动预览闪屏', () => {
        const app = read('app.ts');
        expect(app).toContain("const bodyText = getAppLanguage() === 'en'");
        expect(app).toContain("String(patch.text_en || '')");
        expect(read('login-dialog.ts')).not.toContain('backdrop-filter: blur(1.5px)');
    });

    it('设置页空白区域禁用原生右键菜单', () => {
        expect(read('app.ts')).toContain("'.desk-settings',");
    });

    it('顶栏：首页在 logo 与 ＋ 之间；可关闭页面全部在 ＋ 右边', () => {
        const app = read('app.ts');
        expect(app).toContain("homeStrip.className = 'desk-home-tabstrip';");
        expect(app).toContain('topbar.append(this.logo, homeStrip, add, this.tabStrip, topSpacer,');
        expect(app).toContain("if (tab.kind === 'home') this.homeStrip.appendChild(button);");
        expect(app).toContain('else this.tabStrip.appendChild(button);');
        expect(app).toContain('if (button) this.homeStrip.prepend(button);');
        expect(read('desk.css')).toContain('.desk-home-tabstrip {');
    });
});
