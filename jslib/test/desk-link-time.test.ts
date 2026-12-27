/**
 * 联动必须按**时间**对齐（不能按"第几根"）✓
 *
 * 用户 2026-11-26：desk 本地图表多周期（1 分钟 + 5 分钟）联动后，两格鼠标标签的
 * 时间指向不同时刻 —— 以前同步的是 `subscribeVisibleLogicalRangeChange`
 * （逻辑区间）和 `param.logical`（第几根），两格根数不同就完全错位 ✗。
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

function read(relative: string): string {
    return readFileSync(join(__dirname, '..', 'src', relative), 'utf8');
}

describe('desk 图表联动按时间对齐', () => {
    for (const page of ['desk/local-chart-page.ts', 'desk/chart-page.ts']) {
        it(`${page}: 可视区间按时间同步`, () => {
            const source = read(page);
            expect(source).toContain('subscribeVisibleTimeRangeChange');
            expect(source).toContain('setVisibleRange(');
            // 不能再按逻辑区间同步（根数不同就错位 ✗）
            expect(source).not.toContain('subscribeVisibleLogicalRangeChange(\n                (range');
            expect(source).not.toContain('setVisibleLogicalRange(\n                                    { from, to }');
        });
    }

    it('本地图表：十字线用 param.time + 最近一根', () => {
        const source = read('desk/local-chart-page.ts');
        expect(source).toContain('private static _barTime(');
        expect(source).toContain('private static _nearestBar(');
        expect(source).toContain('LocalChartPage._nearestBar(bars, time)');
        expect(source).toContain('const time = LocalChartPage._barTime(');
        // 以前按索引（param.logical）对齐 ✗
        expect(source).not.toContain('const logical = Number(param.logical)');
    });

    it('实时图表：十字线按时间取最近一根收盘价', () => {
        const source = read('desk/chart-page.ts');
        expect(source).toContain('private static _timeValue(');
        expect(source).toContain('const price = this._priceAt(otherIndex, time)');
    });
});

describe('回放视口：跟随最新一根，但用户拖走后不再抢', () => {
    for (const page of ['desk/local-chart-page.ts', 'desk/chart-page.ts']) {
        it(`${page}: 平移 + follow 标志`, () => {
            const source = read(page);
            const start = source.indexOf('private _syncReplayViewport(');
            const block = source.slice(start, start + 5000);
            // 每放一根都要跟（以前 |Δ|>1 才跟 → 视口定住 ✗）
            expect(block).toContain('const delta = current - prev;');
            // 平移保留跨度（不能每次 to-from 重算 → 越缩越小 ✗）
            expect(block).toContain('const shifted = { from: from + delta, to: to + delta };');
            // 用户动过（和我们上一拍设的不同）→ 重新判断是否跟随
            expect(block).toContain('const userMoved = !flushing && !!expected && Number.isFinite(to)');
            expect(block).toContain('this.replayFollow[index] = Math.abs((current - 1) - to) <= 3;');
            // 不跟随时**不干预**（否则拖开的空白会被重新拉回去 ✗）
            expect(block).toContain('if (delta <= 0');
            // 联动时只由主图那格推进
            expect(block).toContain('const linked = this.linked && this.cells.length > 1;');
        });
    }
});

describe('联动回声抑制（按格判，不用时间窗 ✗）', () => {
    it('时间窗只留给回放；联动只按 `_linkApplied[格]` 判回声', () => {
        const local = read('desk/local-chart-page.ts');
        const live = read('desk/chart-page.ts');
        // 回放还用它（拖开后"这一拍"不当作跟随判定）
        expect(local).toContain('private _linkEchoUntil = 0;');
        expect(local).toContain('const flushing = Date.now() < this._linkEchoUntil;');
        expect(local).toContain('const userMoved = !flushing && !!expected');
        // ⚠ 联动回调**不能**再用时间窗：拖动时驱动格每帧都发事件，
        //   320ms 的窗会把驱动格自己的后续事件挡掉 → 跟随格停在拖动中途
        //   （用户 2026-11-27："一松手就弹回右端" ✗）
        expect(local).not.toContain('if (Date.now() < this._linkEchoUntil) return;');
        expect(live).not.toContain('if (Date.now() < this.linkEchoUntil) return;');
    });

    it('驱动格区间用逻辑坐标换算（时间区间会被 LWC 裁剪 ✗）', () => {
        for (const page of ['desk/local-chart-page.ts', 'desk/chart-page.ts']) {
            const source = read(page);
            expect(source).toContain('getVisibleLogicalRange?.()');
            expect(source).toContain('_logicalToTime(');
            expect(source).toContain('const timesNow = this._timesOf(');
        }
    });
});

describe('联动回放：拖动哪格，哪格驱动视口', () => {
    for (const page of ['desk/local-chart-page.ts', 'desk/chart-page.ts']) {
        it(`${page}: replayDriver`, () => {
            const source = read(page);
            const start = source.indexOf('private _syncReplayViewport(');
            const block = source.slice(start, start + 5000);
            expect(block).toContain('index !== this.replayDriver');
            expect(block).toContain('if (linked) this.replayDriver = index;');
        });
    }
});

describe('desk 布局：>4 合约 + 策略自定义布局', () => {
    it('前端预设支持 5/6/9 格', () => {
        // ★ 布局规格单独放在 `layout-spec.ts`（纯数据，能直接单测 ✓）
        const source = read('desk/layout-spec.ts');
        for (const key of ["'h5'", "'h6'", "'grid6'", "'grid9'", "'v4'"]) {
            expect(source).toContain(key);
        }
    });
    it('applyLayout 接受自定义 cells', () => {
        const source = read('desk/chart-page.ts');
        expect(source).toContain('cells?: Array<[number, number, number, number]>');
        expect(source).toContain('const custom = Array.isArray(payload.cells)');
    });
});

describe('联动：只有"用户操作过的格"驱动，跟随格不回推', () => {
    for (const page of ['desk/local-chart-page.ts', 'desk/chart-page.ts']) {
        it(`${page}: linkDriver + 读回实际区间`, () => {
            const source = read(page);
            // 用户操作过的那一格才推送（否则被裁剪的跟随格会回推 → 互相夹 ✗）
            expect(source).toContain('index !== this._linkDriver');
            expect(source).toContain('_bindLinkDriver()');
            expect(source).toContain("['mouseover', 'wheel', 'pointerdown', 'touchstart']");
            // 推送后读回**实际生效**的区间（目标数据不够时被裁剪）→ 回声能对上 ✓
            expect(source).toContain('setVisibleLogicalRange(');
            // 用逻辑坐标推 → 留白与驱动格一致（不贴右端 ✗）
            expect(source).toContain('private static _timeToLogical(');
            expect(source).toContain('const lt = ');
            expect(source).toContain('this._linkApplied[otherIndex] = {');
        });
    }
});

describe('不同合约的多布局：不串图 / 不弹回右端', () => {
    it('只在这格第一次有数据时摆视口', () => {
        const source = read('desk/local-chart-page.ts');
        expect(source).toContain('private cellFitted: boolean[] = [];');
        expect(source).toContain('if (!this.cellFitted[cell] || bars.length === 0) {');
        // 布局重建 → 重新允许一次 ✓
        expect(source).toContain('this.cellFitted.length = 0;');
    });

    it('指标补丁来早了也要先补出格子（不能夹回第 1 格 ✗）', () => {
        const source = read('desk/local-chart-page.ts');
        // 和 K 线同款：`cell` 超出当前格数 → 先按格数切布局 ✓
        expect(source).toContain('const rawCell = Math.max(0, Number(index) || 0);');
        expect(source).toContain(
            'this.setLayoutSpec(layoutSpecForCount(rawCell + 1), false);');
    });

    it('指标补丁的合约和这一格不一致就丢弃', () => {
        const source = read('desk/local-chart-page.ts');
        expect(source).toContain('const wantSymbol = String(');
        expect(source).toContain('if (wantSymbol && haveSymbol && wantSymbol !== haveSymbol) {');
        expect(source).toContain('__pl_mixed_warned__');
    });
});


describe('联动用逻辑坐标推（不贴右端）', () => {
    for (const page of ['desk/local-chart-page.ts', 'desk/chart-page.ts']) {
        it(`${page}: _timeToLogical + setVisibleLogicalRange`, () => {
            const source = read(page);
            expect(source).toContain('private static _timeToLogical(');
            expect(source).toContain('scale.setVisibleLogicalRange(');
            // 回声判定放宽到"一格"容差（逻辑坐标推回去有半根偏差）
            expect(source).toContain('const tolerance = Math.max(');
        });
    }
    it('指标补丁 cell 越界先补格子（不夹回第 1 格）', () => {
        const source = read('desk/local-chart-page.ts');
        expect(source).toContain('const rawIndex = Math.max(0, Number(cell) || 0);');
        expect(source).toContain(
            'this.setLayoutSpec(layoutSpecForCount(rawIndex + 1), false);');
    });
});


describe('时间 ↔ 逻辑坐标：跳空（夜盘）时也要准', () => {
    for (const page of ['desk/local-chart-page.ts', 'desk/chart-page.ts']) {
        it(`${page}: 两端外推用最近一段步长（不是全局平均）`, () => {
            const source = read(page);
            // 夜盘跳空：全局平均步长 < 真实步长 → 用最近一段 ✓
            expect(source).toContain('const lastStep = ');
            expect(source).toContain('const firstStep = ');
            expect(source).toContain('return last + (logical - (count - 1)) * lastStep;');
            expect(source).toContain('return (times.length - 1) + (time - last) / (lastStep || 1);');
        });
    }
});

describe('界面缩放（transform: scale）不能影响图表尺寸 / toast 按钮可点', () => {
    for (const page of ['desk/chart-page.ts', 'desk/local-chart-page.ts']) {
        it(`${page}: 图表尺寸用布局尺寸（offsetWidth/Height）`, () => {
            const source = read(page);
            // ✗ getBoundingClientRect() 会把 transform 算进去 → 缩放后差 25%
            expect(source).not.toContain('const size = cell ? cell.getBoundingClientRect() : null;');
            expect(source).toContain('width: cell.offsetWidth, height: cell.offsetHeight }');
            expect(source).toContain('const box = { width: this.grid.offsetWidth,');
            // 鼠标位移换算（拖底部分隔条）
            expect(source).toContain('this.zoomFactor()');
            expect(source).toContain('private zoomFactor(): number {');
        });
    }

    it('切缩放后要重排所有页面（否则图表还是旧尺寸 ✗）', () => {
        const source = read('desk/app.ts');
        expect(source).toContain('private _resizeAllPages(): void {');
        expect(source).toContain('const apply = () => this._resizeAllPages();');
    });

    it('toast 上的按钮要能点（容器 pointer-events: none ✗）', () => {
        const css = read('desk/desk.css') + read('desk/desk-pages.css');
        expect(css).toContain('.desk-toast.actionable { pointer-events: auto; }');
        const block = css.slice(css.indexOf('.desk-toast-action {'));
        expect(block.slice(0, 200)).toContain('pointer-events: auto;');
        const source = read('desk/app.ts');
        expect(source).toContain("if (actions && actions.length) box.classList.add('actionable');");
    });

    it('设置页「应用主题」下拉就地同步（不再"选了没反应"✗）', () => {
        const page = read('desk/settings-page.ts');
        expect(page).toContain('syncTheme(theme: string): void {');
        expect(page).toContain('private themeSelect: HTMLSelectElement | null = null;');
        const app = read('desk/app.ts');
        expect(app).toContain('this.settingsPage?.syncTheme(setting);');
    });

    it('设置页「查看最近导出」要真的弹出列表（以前没人显示 ✗）', () => {
        const page = read('desk/settings-page.ts');
        expect(page).toContain('onExports?: (anchor: HTMLElement) => void;');
        expect(page).toContain('this.options.onExports(button);');
        const app = read('desk/app.ts');
        expect(app).toContain('openExportsMenu(anchor: HTMLElement): void {');
        expect(app).toContain('private _renderExportsMenu(anchor: HTMLElement): void {');
    });
});

describe('启动动画（静态 Logo + 跳动小点 + 圆形揭示）', () => {
    const html = readFileSync(join(__dirname, '..', 'src', 'desk', 'desk.html'),
        'utf8');

    it('Logo 静态显示（启动快，描边看不到了 → 不要动画） ✓', () => {
        expect(html).toContain('#desk-splash .splash-icon .draw { fill-opacity: 1; }');
        expect(html).not.toContain('stroke-dashoffset: 100');
        expect(html).not.toContain('drawLogo');
        expect(html).not.toContain('strokeDashoffset');
        expect(html).not.toContain('@keyframes splash-write');
        expect(html).not.toContain('@media (prefers-reduced-motion');
        expect(html).toContain('width: 52px; height: 46px');
    });

    it('只有省略号动：6 个点循环跳 ✓', () => {
        const dots = html.split('class="splash-dots"')[1].split('</span>')[0];
        expect((dots.match(/<i><\/i>/g) || []).length).toBe(6);
        expect(html).toContain('@keyframes splash-bounce');
        expect(html).toContain('1.05s ease-in-out infinite');
    });

    it('圆形扩散揭示（clip-path 0%→150%，1.2s，450ms 后就揭示） ✓', () => {
        expect(html).toContain("clipPath = 'circle(0% at 50% 50%)'");
        expect(html).toContain("clipPath = 'circle(150% at 50% 50%)'");
        expect(html).toContain('REVEAL_MS = 1200');
        expect(html).toContain('MIN_MS = 450');
        expect(html).toContain('void app.offsetWidth;');
        expect(html).toContain('background: #232b3b;');
        expect(html).toContain("app.style.clipPath = 'none';");
    });

    it('两套主题 + 遮罩在 desk.js 之前 ✓', () => {
        expect(html).toContain('body[data-splash-theme="light"] #desk-splash {');
        // ★ 2026-12-26：多带一个 `background`（闪屏底跟自定义底色走 ✓）
        expect(html).toContain(
            'window.__deskSplashTheme = function (theme, background)');
        expect(html).toContain("var bg = document.getElementById('desk-splash-bg');");
        expect(html.indexOf('id="desk-splash"'))
            .toBeLessThan(html.indexOf('src="./desk.js'));
    });
});

describe('启动动画主题 = 程序初始主题（关闭时保存的配置）', () => {
    it('前端优先用启动动画判定的主题，别用默认深色盖掉 ✓', () => {
        const source = read('desk/app.ts');
        expect(source).toContain('this.applyTheme(saved || splashTheme || this.theme);');
        expect(source).toContain("private _splashTheme(): 'light' | 'dark' | null {");
    });

    it('动画脚本从 `__deskConfig` 取主题（首帧就要对） ✓', () => {
        const html = readFileSync(join(__dirname, '..', 'src', 'desk', 'desk.html'),
            'utf8');
        expect(html).toContain('var config = window.__deskConfig || {};');
        expect(html).toContain("if (config.theme === 'light' || config.theme === 'dark')");
        expect(html).toContain('body[data-splash-theme="light"] #desk-splash {');
    });
});

describe('「指标」搜索菜单只在用户点击时打开', () => {
    it('后台刷新（open=false）只缓存数据，不弹菜单 ✓', () => {
        const source = read('desk/app.ts');
        const block = source.split("case 'indicator_menu':")[1]
            .split("case '")[0];
        expect(block).toContain('if (patch.open === false) {');
        expect(block).toContain('this.indicatorMenuItems = incoming as never;');
        // 先判 open=false 再走"打开菜单"那段 ✓
        expect(block.indexOf('patch.open === false'))
            .toBeLessThan(block.indexOf('openIndicatorMenu('));
    });

    it('工具栏「指标」按钮 / 搜索框仍然照旧 ✓', () => {
        const menu = read('desk/indicator-menu.ts');
        expect(menu).toContain('搜索指标（${items.length} 个）');
        for (const page of ['desk/chart-page.ts', 'desk/local-chart-page.ts']) {
            expect(read(page)).toContain('openIndicatorMenu(button);');
        }
    });
});

describe('「更多指标和策略」不叠两层浮层', () => {
    for (const page of ['desk/chart-page.ts', 'desk/local-chart-page.ts']) {
        it(`${page}: 打开选择器前先收起「指标」下拉 ✓`, () => {
            const source = read(page);
            const block = source.split('openIndicatorPicker(): void {')[1]
                .split('openIndicatorPicker')[0];
            expect(block).toContain('closeIndicatorMenu();');
            // 下拉里的同名入口也要收起
            expect(source).toContain("closeIndicatorMenu();          // 先收起下拉");
            expect(source).toContain('pickerVisible(): boolean {');
        });
    }

    it('选择器开着时后端菜单补丁不再弹下拉 ✓', () => {
        const source = read('desk/app.ts');
        const block = source.split("case 'indicator_menu':")[1].split("case '")[0];
        expect(block).toContain('local?.pickerVisible?.()');
        expect(block).toContain('page?.pickerVisible?.()');
    });
});

describe('右键菜单「搜索指标…」', () => {
    it('菜单里有这一项，点了走 `onSearchIndicators` ✓', () => {
        const menu = read('desk/chart-context-menu.ts');
        expect(menu).toContain('onSearchIndicators?: () => void;');
        expect(menu).toContain("label: '搜索指标…'");
        expect(menu).toContain('run: spec.onSearchIndicators');
    });

    it('两个图表页都接上（→ 工具栏那个带搜索框的面板） ✓', () => {
        for (const page of ['desk/chart-page.ts', 'desk/local-chart-page.ts']) {
            expect(read(page)).toContain(
                'onSearchIndicators: () => this.options.onIndicatorMenu?.(),');
        }
        // 后端补丁到达 → app.ts 用 `openIndicatorMenu()` 弹出搜索面板 ✓
        expect(read('desk/app.ts'))
            .toContain('openIndicatorMenu(anchor, items as never,');
    });
});

describe('启动动画的深浅配色', () => {
    const html = readFileSync(join(__dirname, '..', 'src', 'desk', 'desk.html'),
        'utf8');

    it('深色主题用鲜艳色 + 外发光（以前和石板灰背景太接近 ✗） ✓', () => {
        expect(html).toContain('--splash-accent: #22d3ee;');
        expect(html).toContain('--splash-candle: #34d399;');
        expect(html).toContain('--splash-candle2: #a78bfa;');
        expect(html).toContain('filter: drop-shadow(0 0 5px rgba(34, 211, 238, .45))');
        // 浅色主题不要发光（会糊）
        expect(html).toContain('body[data-splash-theme="light"] #desk-splash .splash-icon {');
    });
});
