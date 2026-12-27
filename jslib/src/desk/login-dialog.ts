/**
 * 登录框（期货天勤 / 股票 FutuOpenD / 加密货币币安）——参考 miniqt ✓
 *
 * 用途：**离线启动**（天勤没账号 + FutuOpenD 没开）时也能接入服务：
 *   * `新建 ▾` → 「登录期货账户…」/「连接股票（富途 OpenD）…」
 *   * 首页左下角「数据源」两行一点就开（显示 已连接 / 未连接 ✓）
 *
 * 前端只管画 + 收值；真正连接由后端 `connect_futures` / `connect_stocks`
 * 在后台线程做，状态用 `login` 补丁回推（`pending` → `ok` / `error`）✓
 */
import type { DeskTheme } from './theme';
import { themeMode } from './theme';
import { uiConfirm } from './ui-dialogs';
import { registerUiEnBundle } from './ui-i18n-client';
import { LOGIN_EN, loginT } from './i18n/login-dict';

export type LoginKind = 'futures' | 'stocks' | 'crypto' | 'ctp' | 'xtp';

export interface LoginDialogOptions {
    theme: DeskTheme;
    /** 提交登录 / 连接（`kind` 决定连哪一个 ✓） */
    onSubmit: (kind: LoginKind, values: Record<string, unknown>) => void;
    /** 「测试连接」：股票=探网关端口；加密=拉一次合约清单 + 报价 ✓ */
    onTest: (values: Record<string, any>) => void;
    /** 「帮助」：打开下载 / 说明页 */
    onHelp: (which: 'futu' | 'real' | 'tqsdk') => void;
    /** 打开外链（股票登录「帮助」弹窗里的「打开下载页面」✓） */
    onOpenUrl?: (url: string) => void;
    /** 切到某个面板 → 让后端把记住的账号推过来（预填 ✓） */
    onCommand?: (kind: LoginKind) => void;
    /**
     * 表单内容变了 → **立即落盘**（用户 2026-11-05 要求 ✓）
     *
     * 以前只有点「登录」才保存；用户填完直接关窗 → 下次打开还是空的 ✗
     */
    onDirty?: (kind: LoginKind, values: Record<string, unknown>) => void;
}

/** 天勤可登录的期货公司（和 miniqt 的 `FUTURES_BROKERS` 一致 ✓） */
const BROKERS: Array<[string, string]> = [
    ['H宏源期货', '宏源期货'],
    ['H徽商期货', '徽商期货'],
    ['Y银河期货', '银河期货'],
];

//: FutuOpenD 连接教程地址（复刻 miniqt `FUTU_SETUP_URL` ✓）
const FUTU_SETUP_URL = 'https://openapi.futunn.com/futu-api-doc/quick/'
    + 'opend-base.html';

const FUTU_DEFAULT_HOST = '127.0.0.1';
const FUTU_DEFAULT_PORT = '11111';

const STYLE_ID = 'desk-login-style';

const CSS = `
.desk-login-mask {
    position: fixed; inset: 0; z-index: 9000;
    display: flex; align-items: center; justify-content: center;
    background: rgba(0, 0, 0, .62);
}
.desk-login {
    width: 380px; border-radius: 10px; overflow: hidden;
    border: 1px solid var(--desk-border); background: var(--desk-panel);
    box-shadow: 0 24px 60px rgba(0, 0, 0, .55); color: var(--desk-text);
    font-size: 12px;
}
.desk-login-head {
    display: flex; align-items: center; justify-content: space-between;
    padding: 12px 14px 6px;
}
.desk-login-logo { font-size: 14px; font-weight: 600; letter-spacing: .2px; }
.desk-login-close {
    border: 0; background: transparent; color: var(--desk-muted);
    font-size: 14px; cursor: pointer; padding: 2px 4px; border-radius: 4px;
}
.desk-login-close:hover { background: var(--desk-hover); color: var(--desk-text); }
.desk-login-tabs {
    display: flex; gap: 6px; padding: 0 14px 10px;
    border-bottom: 1px solid var(--desk-border);
}
.desk-login-tab {
    flex: 1 1 0; height: 26px; border-radius: 6px; cursor: pointer;
    border: 1px solid var(--desk-border); background: var(--desk-bg);
    color: var(--desk-muted); font-size: 12px; padding: 0 4px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.desk-login-tab.on {
    background: var(--desk-accent); border-color: var(--desk-accent);
    color: #fff;
}
.desk-login-body { padding: 12px 14px 4px; }
.desk-login-sub { text-align: center; color: var(--desk-muted); margin-bottom: 10px; }
.desk-login-pane[hidden] { display: none; }
.desk-login-tip {
    color: var(--desk-muted); line-height: 1.6; margin-bottom: 10px;
    padding: 6px 8px; border-radius: 6px; background: var(--desk-hover);
    font-size: 11px;
}
.desk-login-row {
    display: flex; align-items: center; gap: 8px; margin-bottom: 8px;
}
.desk-login-row > span { flex: 0 0 64px; color: var(--desk-muted); }
.desk-login-row input, .desk-login-row select {
    flex: 1 1 auto; height: 26px; min-width: 0; padding: 0 8px;
    border: 1px solid var(--desk-border); border-radius: 5px;
    background: var(--desk-bg); color: var(--desk-text); font-size: 12px;
}
.desk-login-row input:focus, .desk-login-row select:focus {
    outline: none; border-color: var(--desk-accent);
}
.desk-login-eye {
    flex: 0 0 auto; width: 26px; height: 26px; border-radius: 5px;
    border: 1px solid var(--desk-border); background: var(--desk-bg);
    color: var(--desk-muted); cursor: pointer;
}
.desk-login-flags {
    display: flex; align-items: center; gap: 14px; margin: 2px 0 10px;
    color: var(--desk-muted);
}
.desk-login-flags label { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; }
.desk-login-flags input { accent-color: var(--desk-accent); }
/* FutuOpenD 教程弹窗（复刻 miniqt 的 _FutuHelpDialog ✓） */
.desk-help-mask {
    position: fixed; inset: 0; z-index: 9500;
    display: flex; align-items: center; justify-content: center;
    /* 不使用 backdrop-filter：QtWebEngine 在拖动 / 预览时会出现帮助框闪屏 ✓ */
    background: rgba(0, 0, 0, .62);
}
.desk-help-box {
    width: 470px; max-width: 92vw; border-radius: 10px; overflow: hidden;
    border: 1px solid var(--desk-border); background: var(--desk-panel);
    box-shadow: 0 24px 60px rgba(0, 0, 0, .55); color: var(--desk-text);
    font-size: 12px;
}
.desk-help-head {
    display: flex; align-items: center; justify-content: space-between;
    padding: 13px 15px 8px; font-size: 13.5px; font-weight: 600;
}
.desk-help-close {
    border: 0; background: transparent; color: var(--desk-muted); font-size: 14px;
    cursor: pointer; padding: 2px 5px; border-radius: 4px;
}
.desk-help-close:hover { background: var(--desk-hover); color: var(--desk-text); }
.desk-help-body { padding: 0 15px 12px; line-height: 1.75; color: var(--desk-text); }
/* 「一个文件里有多个策略」→ 选一个加到图表（app.ts showStrategyChoice ✓） */
.desk-choice-box { width: 420px; }
.desk-choice-body { display: flex; flex-direction: column; gap: 6px; }
.desk-choice-tip { color: var(--desk-muted); font-size: 11.5px; margin-bottom: 2px; }
.desk-choice-item {
    display: flex; flex-direction: column; align-items: flex-start; gap: 2px;
    width: 100%; padding: 8px 10px; text-align: left; cursor: pointer;
    border: 1px solid var(--desk-border); border-radius: 7px;
    background: var(--desk-bg); color: var(--desk-text); font-size: 12px;
}
.desk-choice-item:hover { border-color: var(--desk-accent);
    background: var(--desk-hover); }
.desk-choice-item b { font-size: 12.5px; font-weight: 600; }
.desk-choice-item span { color: var(--desk-muted); font-size: 10.5px; }
/* 编辑器「帮助」（Pi Agent Web 环境配置指引）：宽一点 + 等宽 ✓ */
.desk-help-wide { width: 720px; max-width: 94vw; }
.desk-help-pre {
    margin: 0; max-height: 58vh; overflow: auto;
    font-family: Consolas, "Cascadia Mono", Menlo, monospace;
    font-size: 11.5px; line-height: 1.6; white-space: pre-wrap;
    background: var(--desk-bg); border: 1px solid var(--desk-border);
    border-radius: 6px; padding: 10px 12px;
}
.desk-help-body a { color: var(--desk-accent); text-decoration: none; word-break: break-all; }
.desk-help-body a:hover { text-decoration: underline; }
.desk-help-steps { margin: 0; padding-left: 4px; }
.desk-help-foot {
    display: flex; gap: 10px; padding: 11px 15px;
    border-top: 1px solid var(--desk-border);
}
.desk-help-btn {
    flex: 1; height: 30px; border-radius: 6px; cursor: pointer; font-size: 12.5px;
    border: 1px solid var(--desk-border); background: transparent;
    color: var(--desk-text);
}
.desk-help-btn:hover { background: var(--desk-hover); }
.desk-help-btn.primary {
    background: var(--desk-accent); border-color: var(--desk-accent); color: #fff;
    font-weight: 600;
}
.desk-help-btn.primary:hover { filter: brightness(1.06); }

.desk-login-link {
    margin-left: auto; border: 0; background: transparent; cursor: pointer;
    color: var(--desk-accent); font-size: 12px; padding: 0;
}
/* 校验失败：轻微抖动，提示"有字段没填" ✓ */
.desk-login.shake { animation: desk-login-shake .28s ease-in-out; }
@keyframes desk-login-shake {
    0%, 100% { transform: translateX(0); }
    25% { transform: translateX(-5px); }
    75% { transform: translateX(5px); }
}

.desk-login-real[hidden] { display: none; }
.desk-login-real {
    padding-top: 8px; border-top: 1px dashed var(--desk-border); margin-bottom: 4px;
}
.desk-login-actions { display: flex; gap: 8px; margin-bottom: 6px; }
.desk-login-actions button {
    height: 26px; padding: 0 12px; border-radius: 5px; cursor: pointer;
    border: 1px solid var(--desk-border); background: var(--desk-bg);
    color: var(--desk-text); font-size: 12px;
}
.desk-login-actions button:hover { background: var(--desk-hover); }
.desk-login-status {
    min-height: 18px; margin: 2px 0 8px; line-height: 1.5;
    white-space: pre-wrap; word-break: break-word;
}
.desk-login-status.ok { color: var(--desk-up); }
.desk-login-status.error { color: var(--desk-down); }
.desk-login-status.pending { color: var(--desk-accent); }
.desk-login-foot {
    display: flex; justify-content: flex-end; gap: 8px;
    padding: 10px 14px 14px; border-top: 1px solid var(--desk-border);
}
.desk-login-foot button {
    height: 28px; min-width: 76px; padding: 0 14px; border-radius: 6px;
    cursor: pointer; font-size: 12px; border: 1px solid var(--desk-border);
    background: var(--desk-bg); color: var(--desk-text);
}
.desk-login-foot button:hover { background: var(--desk-hover); }
.desk-login-foot button.primary {
    background: var(--desk-accent); border-color: var(--desk-accent);
    color: #fff; font-weight: 600;
}
.desk-login-foot button.primary[disabled] { opacity: .6; cursor: default; }
`;

/** 弹窗样式（帮助 / 提醒 / FutuOpenD 教程共用）—— 任何页面都能提前装上 ✓
 *
 * ⚠ 以前这套 CSS 只在 `LoginDialog` 打开时才注入 → 从没登录过的话，
 *   编辑器「帮助」按钮点了**什么都没出现**（元素有、样式没有）✗
 */
export function ensureDeskDialogStyle(): void {
    ensureStyle(STYLE_ID, CSS);
}

function ensureStyle(id: string, css: string): void {
    if (document.getElementById(id)) return;
    const node = document.createElement('style');
    node.id = id;
    node.textContent = css;
    document.head.appendChild(node);
}

/** 登录框词典延迟到浮层真正加载时注册（核心 desk.js 不携带该词典）✓ */
function registerLoginDict(): void {
    registerUiEnBundle(LOGIN_EN);
}

export class LoginDialog {
    public readonly element: HTMLDivElement;
    private readonly options: LoginDialogOptions;
    private theme: DeskTheme;
    private kind: LoginKind = 'futures';
    private busy = false;
    /** 行情源重连提示的倒计时定时器 ✓ */
    private sourceNoticeTimer = 0;
    /** 「填了就记住」的防抖定时器 / 是否已挂监听 ✓ */
    private dirtyTimer = 0;
    private dirtyWatched = false;

    private readonly tabs: Record<LoginKind, HTMLButtonElement>;
    private readonly panes: Record<LoginKind, HTMLDivElement>;
    private readonly status: HTMLDivElement;
    private readonly submitButton: HTMLButtonElement;
    private readonly realBlock: HTMLDivElement;

    constructor(options: LoginDialogOptions) {
        ensureStyle(STYLE_ID, CSS);
        registerLoginDict();
        this.options = options;
        this.theme = options.theme || 'dark';

        this.element = document.createElement('div');
        this.element.className = 'desk-login-mask';
        this.element.style.display = 'none';

        const box = document.createElement('div');
        box.className = 'desk-login';

        // ---- head -------------------------------------------------------
        const head = document.createElement('div');
        head.className = 'desk-login-head';
        head.innerHTML = '<span class="desk-login-logo">Mini Quant Trader</span>';
        const close = document.createElement('button');
        close.className = 'desk-login-close';
        close.textContent = '✕';
        close.title = '关闭（不登录也能继续用离线功能 ✓）';
        close.addEventListener('click', () => this.close());
        head.appendChild(close);

        // ---- tabs -------------------------------------------------------
        const tabBar = document.createElement('div');
        tabBar.className = 'desk-login-tabs';
        this.tabs = {
            futures: this._tab('期货登录', 'futures'),
            stocks: this._tab('股票登录', 'stocks'),
            crypto: this._tab('加密行情', 'crypto'),
            ctp: this._tab('期货柜台', 'ctp'),
            xtp: this._tab('股票柜台', 'xtp'),
        };
        tabBar.append(this.tabs.futures, this.tabs.stocks,
                      this.tabs.crypto, this.tabs.ctp, this.tabs.xtp);

        // ---- body -------------------------------------------------------
        const body = document.createElement('div');
        body.className = 'desk-login-body';
        this.panes = {
            futures: this._futuresPane(),
            stocks: this._stocksPane(),
            crypto: this._cryptoPane(),
            ctp: this._ctpPane(),
            xtp: this._xtpPane(),
        };
        this.realBlock = this.panes.futures.querySelector(
            '.desk-login-real') as HTMLDivElement;
        this._watchDirty();
        this.status = document.createElement('div');
        this.status.className = 'desk-login-status';
        body.append(this.panes.futures, this.panes.stocks,
                    this.panes.crypto, this.panes.ctp, this.panes.xtp,
                    this.status);

        // ---- foot -------------------------------------------------------
        const foot = document.createElement('div');
        foot.className = 'desk-login-foot';
        this.submitButton = document.createElement('button');
        this.submitButton.className = 'primary';
        this.submitButton.textContent = '登录';
        this.submitButton.title = '连接行情（后台连接，成功后会提示 ✓）';
        this.submitButton.addEventListener('click', () => this._submit());
        const cancel = document.createElement('button');
        cancel.textContent = '取消';
        cancel.addEventListener('click', () => this.close());
        foot.append(this.submitButton, cancel);

        box.append(head, tabBar, body, foot);
        this.element.appendChild(box);
        this.element.addEventListener('mousedown', (event) => {
            if (event.target === this.element) this.close();
        });
        // 回车 = 提交（密码框里也生效 ✓）
        this.element.addEventListener('keydown', (event) => {
            if ((event as KeyboardEvent).key === 'Enter') this._submit();
            if ((event as KeyboardEvent).key === 'Escape') this.close();
        });
        document.body.appendChild(this.element);
        this.setTheme(this.theme);
        this.setKind('futures');
    }

    // ------------------------------------------------------------- 内部
    private _tab(label: string, kind: LoginKind): HTMLButtonElement {
        const button = document.createElement('button');
        button.className = 'desk-login-tab';
        button.textContent = label;
        button.title = `${label}（离线也能打开本框 ✓）`;
        button.addEventListener('click', () => this.setKind(kind));
        return button;
    }

    private _row(label: string, input: HTMLElement): HTMLLabelElement {
        const row = document.createElement('label');
        row.className = 'desk-login-row';
        const name = document.createElement('span');
        name.textContent = label;
        row.append(name, input);
        return row;
    }

    private _input(field: string, placeholder = '', type = 'text'): HTMLInputElement {
        const input = document.createElement('input');
        input.type = type;
        input.dataset.f = field;
        input.placeholder = placeholder;
        return input;
    }

    private _futuresPane(): HTMLDivElement {
        const pane = document.createElement('div');
        pane.className = 'desk-login-pane';
        pane.dataset.pane = 'futures';
        const sub = document.createElement('div');
        sub.className = 'desk-login-sub';
        // ★ 已连接时再登录 = **切换账户**（会断开旧连接并重新订阅 ✓）
        sub.textContent = '请登录您的天勤期货账号'
            + '（已连接时再登录 = 切换账户，会重新订阅行情）';

        const password = this._input('password', '请输入密码', 'password');
        const passwordRow = this._row('密码', password);
        const eye = document.createElement('button');
        eye.className = 'desk-login-eye';
        eye.type = 'button';
        eye.textContent = '👁';
        eye.title = '显示 / 隐藏密码';
        eye.addEventListener('click', () => {
            password.type = password.type === 'password' ? 'text' : 'password';
        });
        passwordRow.appendChild(eye);

        const flags = document.createElement('div');
        flags.className = 'desk-login-flags';
        const username = this._input('username', '手机号 / 邮箱');
        flags.innerHTML = `
            <label title="勾选后记住用户名 / 密码 / 期货公司 / 资金账号（交易密码永不保存）"
                ><input type="checkbox" data-f="remember">记住密码</label>
            <label title="启动时自动登录天勤行情（快期模拟；需要先勾选「记住密码」并保存账号密码）；使用实盘账户每次重启会自动取消勾选，实盘账户仍需手动登录"
                ><input type="checkbox" data-f="auto_login" disabled>启动时自动登录</label>
            <label><input type="checkbox" data-f="real">使用实盘账户</label>
            <button class="desk-login-link" data-help="real"
                title="实盘账户说明 / 免责声明">帮助</button>`;
        const remember = flags.querySelector(
            'input[data-f="remember"]') as HTMLInputElement;
        const autoLogin = flags.querySelector(
            'input[data-f="auto_login"]') as HTMLInputElement;
        const real = flags.querySelector(
            'input[data-f="real"]') as HTMLInputElement;
        const syncAuto = () => {
            // ★ 自动登录只登录天勤行情（快期模拟）；勾实盘也可以勾选，
            //   重启时实盘勾选会被重置，自动登录不会登录实盘 ✓
            const can = remember.checked
                && !!username.value.trim() && !!password.value;
            autoLogin.disabled = !can;
            if (!can) autoLogin.checked = false;
        };
        username.addEventListener('input', syncAuto);
        password.addEventListener('input', syncAuto);
        remember.addEventListener('change', syncAuto);

        const realBlock = document.createElement('div');
        realBlock.className = 'desk-login-real';
        realBlock.hidden = true;
        // ★ 期货公司用**可输入 + 建议列表**（不是死下拉 ✓）
        //   用户 2026-11-05：上次选的期货公司没记住（因为下拉里没有那一项，
        //   `setSaved` 只认"列表里存在的值"→ 就被清成「请选择期货公司」✗）。
        //   换成 input + datalist 后：任何期货公司都能填，记住的值**一定回填** ✓
        const select = document.createElement('input');
        select.dataset.f = 'broker';
        select.type = 'text';
        select.autocomplete = 'off';
        select.placeholder = '例如 H宏源期货';
        select.title = '实盘必须填写期货公司（如 H宏源期货）';
        select.setAttribute('list', 'desk-login-brokers');
        const brokerList = document.createElement('datalist');
        brokerList.id = 'desk-login-brokers';
        for (const [value, label] of BROKERS) {
            const option = document.createElement('option');
            option.value = value;
            option.label = label;
            brokerList.appendChild(option);
        }
        select.value = '';
        const accountInput = this._input('account', '实盘资金账号');
        const tradeInput = this._input('trade_password', '交易密码', 'password');
        // ★ 交易密码**不保存**，每次都要重新输入（用户 2026-11-05 ✓）
        tradeInput.title = '交易密码不保存，每次登录都要重新输入';
        tradeInput.autocomplete = 'off';
        realBlock.append(
            brokerList,
            this._row('期货公司', select),
            this._row('资金账号', accountInput),
            this._row('交易密码', tradeInput),
        );
        real.addEventListener('change', () => {
            realBlock.hidden = !real.checked;
            this.submitButton.textContent = real.checked ? '实盘登录' : '登录';
            syncAuto();
        });
        void remember;

        flags.querySelector('[data-help="real"]')?.addEventListener(
            'click', () => this.options.onHelp('real'));

        pane.append(
            sub,
            this._row('用户名', username),
            passwordRow,
            flags,
            realBlock,
        );
        return pane;
    }

    /**
     * 加密行情面板（币安；**只读**、不需要 API Key ✓）
     *
     * 只让用户选「市场 / 代理」：合约清单、ticker、K 线全由后端
     * `CryptoFeed` 的后台线程负责，主线程只读缓存 ✓
     */
    private _cryptoPane(): HTMLDivElement {
        const pane = document.createElement('div');
        pane.className = 'desk-login-pane';
        pane.dataset.pane = 'crypto';
        const tip = document.createElement('div');
        tip.className = 'desk-login-tip';
        tip.innerHTML = '币安公开行情（<b>不需要账号 / API Key</b>，当前只读）。'
            + '<br>国内直连受限时请填代理（HTTP 代理），或设 '
            + '<code>MINIBT_DESK_CRYPTO_PROXY</code> ✓';

        const markets = document.createElement('div');
        markets.className = 'desk-login-flags';
        const savedMarkets = 'SPOT,UM';
        for (const [key, label] of [
            ['SPOT', '现货'],
            ['UM', 'U 本位永续'],
            ['CM', '币本位'],
        ] as const) {
            const row = document.createElement('label');
            row.title = `订阅${label}行情`;
            const box = document.createElement('input');
            box.type = 'checkbox';
            box.dataset.f = `market_${key}`;
            box.checked = savedMarkets.split(',').includes(key);
            row.append(box, document.createTextNode(label));
            markets.appendChild(row);
        }

        // 交易所（可多选）：默认只开币安（国内可直连的现货域名最稳 ✓）
        const venues = document.createElement('div');
        venues.className = 'desk-login-flags';
        const savedVenues = 'binance';
        for (const [key, label] of [
            ['binance', '币安'],
            ['okx', '欧易 OKX'],
            ['bybit', 'Bybit'],
        ] as const) {
            const row = document.createElement('label');
            row.title = `启用${label}行情（多选可同时连 ✓）`;
            const box = document.createElement('input');
            box.type = 'checkbox';
            box.dataset.f = `ex_${key}`;
            box.checked = savedVenues.split(',').includes(key);
            row.append(box, document.createTextNode(label));
            venues.appendChild(row);
        }

        const autoFlags = document.createElement('div');
        autoFlags.className = 'desk-login-flags';
        autoFlags.innerHTML = `
            <label title="勾选后 desk 启动时自动连接当前选择的加密行情
                （交易所 / 市场 / 代理按这里保存的值 ✓）"
                ><input type="checkbox" data-f="auto_login">启动时自动登录</label>`;

        const proxy = this._input('proxy', 'http://127.0.0.1:7890（可留空）');
        const ttl = this._input('ttl', '1.5');
        ttl.value = '1.5';

        const actions = document.createElement('div');
        actions.className = 'desk-login-actions';
        const test = document.createElement('button');
        test.textContent = '测试连接';
        test.title = '拉一次币安合约清单 + 一条报价（几秒）';
        test.addEventListener('click', () => {
            this.options.onTest({ ...this._cryptoValues(), kind: 'crypto' });
        });
        actions.append(test);

        pane.append(
            tip,
            this._row('交易所', venues),
            this._row('市场', markets),
            autoFlags,
            this._row('代理', proxy),
            this._row('刷新间隔（秒）', ttl),
            actions,
        );
        return pane;
    }

    /** 加密面板 → `{markets: 'SPOT,UM', proxy, ttl}`（后端直接认 ✓） */
    private _cryptoValues(): Record<string, unknown> {
        const values = this._values('crypto');
        const picked = (['SPOT', 'UM', 'CM'] as const)
            .filter((key) => !!values[`market_${key}`]);
        const venues = (['binance', 'okx', 'bybit'] as const)
            .filter((key) => !!values[`ex_${key}`]);
        return {
            exchanges: (venues.length ? venues : ['binance']).join(','),
            markets: (picked.length ? picked : ['SPOT']).join(','),
            proxy: String(values.proxy || ''),
            ttl: Number(values.ttl) || 0,
            auto_login: !!values.auto_login,
        };
    }

    /**
     * 国内期货柜台面板（CTP，**只读行情**）✓
     *
     * 行情优先级默认天勤：CTP 只作为第二路 / 没有天勤账号时的兜底；
     * 下单 / 持仓待实盘联调（后端会明确提示）。
     */
    private _ctpPane(): HTMLDivElement {
        const pane = document.createElement('div');
        pane.className = 'desk-login-pane';
        pane.dataset.pane = 'ctp';
        const tip = document.createElement('div');
        tip.className = 'desk-login-tip';
        tip.innerHTML = '国内期货柜台 <b>CTP</b>（SimNow / 期货公司仿真或实盘）'
            + '<br>本版<b>只接行情</b>；行情默认仍走<b>天勤</b>，CTP 作为第二路 ✓'
            + '<br>需要先装 <code>openctp-ctp</code>（或 <code>vnpy_ctp</code>)';
        const front = this._input('front', 'tcp://182.254.243.31:30011');
        front.value = 'tcp://182.254.243.31:30011';
        const broker = this._input('broker_id', '9999');
        broker.value = '9999';
        const user = this._input('user_id', '投资者账号');
        const password = this._input('password', '密码', 'password');
        const flow = this._input('flow_dir', '流文件目录（可留空）');
        const tradeFront = this._input(
            'trade_front', '交易前置（可留空 = 同行情前置）');
        tradeFront.value = 'tcp://182.254.243.31:30001';
        const appId = this._input('app_id', 'AppID（认证用，可留空）');
        const authCode = this._input('auth_code', '授权码（可留空）');
        const flags = document.createElement('div');
        flags.className = 'desk-login-flags';
        flags.innerHTML = `
            <label title="勾选后记住密码（和天勤一致；不勾则每次输入）"
                ><input type="checkbox" data-f="remember" checked>记住密码</label>
            <label title="交易通道是**骨架**：没有真实 SimNow / 期货公司账号联调前，
                请保持不勾（只接行情）"><input type="checkbox" data-f="trade">
                启用交易（未联调，谨慎）</label>`;

        const actions = document.createElement('div');
        actions.className = 'desk-login-actions';
        const test = document.createElement('button');
        test.textContent = '测试连接';
        test.title = '真连一次（登录 + 查合约数），几秒后自动断开';
        test.addEventListener('click', () => {
            this.options.onTest({ ...this._values('ctp'), kind: 'ctp' });
        });
        actions.append(test);

        pane.append(
            tip,
            this._row('行情前置', front),
            this._row('经纪商代码', broker),
            this._row('投资者账号', user),
            this._row('密码', password),
            this._row('流文件目录', flow),
            this._row('交易前置', tradeFront),
            this._row('AppID', appId),
            this._row('授权码', authCode),
            flags,
            actions,
        );
        return pane;
    }

    /**
     * 股票柜台（XTP，**只做交易**；行情仍用富途）✓
     *
     * XTP 通过 openctp 的 CTPAPI 兼容动态库接入：先
     * `python -m minibt.desk.ctp.xtp install --download 6.6.9`，
     * 再在这里填交易前置 / 账号（仿真账号到 xtp.zts.com.cn 注册）。
     */
    private _xtpPane(): HTMLDivElement {
        const pane = document.createElement('div');
        pane.className = 'desk-login-pane';
        pane.dataset.pane = 'xtp';
        const tip = document.createElement('div');
        tip.className = 'desk-login-tip';
        tip.innerHTML = '中泰 <b>XTP</b> 股票柜台（openctp CTPAPI 兼容）。'
            + '<br><b>只做交易</b>，行情仍走富途；仿真账号到 '
            + '<code>xtp.zts.com.cn</code> 注册 ✓'
            + '<br>首次使用：<code>python -m minibt.desk.ctp.xtp '
            + 'install --download 6.6.9</code>'
            + '（并把 dict.csv 放到运行目录）';
        const front = this._input('trade_front', 'tcp://122.112.139.0:6104');
        front.value = 'tcp://122.112.139.0:6104';
        const user = this._input('user_id', '投资者账号');
        const password = this._input('password', '密码', 'password');
        const appId = this._input('app_id', 'AppID（可留空）');
        const authCode = this._input('auth_code', '认证 Key（可留空）');
        const flow = this._input('flow_dir', '流文件目录（可留空）');
        const mapping = this._input('exchange_map', 'SSE:SH,SZSE:SZ（可留空）');
        const flags = document.createElement('div');
        flags.className = 'desk-login-flags';
        flags.innerHTML = `
            <label title="勾选后记住密码（和天勤一致）"
                ><input type="checkbox" data-f="remember" checked>记住密码</label>`;

        const actions = document.createElement('div');
        actions.className = 'desk-login-actions';
        const test = document.createElement('button');
        test.textContent = '测试交易登录';
        test.title = '只测 XTP 交易通道（几秒），不改任何状态';
        test.addEventListener('click', () => {
            this.options.onTest({ ...this._values('xtp'), kind: 'xtp' });
        });
        actions.append(test);

        pane.append(
            tip,
            this._row('交易前置', front),
            this._row('投资者账号', user),
            this._row('密码', password),
            this._row('AppID', appId),
            this._row('认证 Key', authCode),
            this._row('流文件目录', flow),
            this._row('交易所映射', mapping),
            flags,
            actions,
        );
        return pane;
    }

    private _stocksPane(): HTMLDivElement {
        const pane = document.createElement('div');
        pane.className = 'desk-login-pane';
        pane.dataset.pane = 'stocks';
        const tip = document.createElement('div');
        tip.className = 'desk-login-tip';
        tip.innerHTML = '请先启动并登录 <b>FutuOpenD</b>，再连接本机网关。'
            + '<br>A 股行情权限可在富途牛牛免费申请 ✓';
        const host = this._input('host', FUTU_DEFAULT_HOST);
        host.value = FUTU_DEFAULT_HOST;
        const port = this._input('port', FUTU_DEFAULT_PORT);
        port.value = FUTU_DEFAULT_PORT;

        // ★ 股票交易入口：默认只行情；勾选后连接 Futu 交易账户
        const flags = document.createElement('div');
        flags.className = 'desk-login-flags';
        // ★ 默认勾上：**模拟盘**用的是富途官方模拟账户（不是本地记账 ✓）
        //   用户 2026-11-06：minibt 的持仓和富途 App 不一样 —— 因为以前
        //   这里默认不勾，desk 走的是本地模拟账户 ✗
        flags.innerHTML = `
            <label title="勾选后使用**富途官方账户**（模拟 / 真实）；不勾则用本地记账账户"
                ><input type="checkbox" data-f="trade" checked>启用交易（富途账户）</label>`;
        const env = document.createElement('select');
        env.dataset.f = 'trd_env';
        for (const [value, label] of [['SIMULATE', '模拟交易'],
                                      ['REAL', '真实交易']] as const) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            env.appendChild(option);
        }
        const market = document.createElement('select');
        market.dataset.f = 'trd_market';
        market.value = 'CN';
        for (const [value, label] of [['CN', '沪深市场'],
                                      ['HK', '香港市场'],
                                      ['US', '美国市场'],
                                      ['JP', '日本市场']] as const) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            market.appendChild(option);
        }
        market.value = 'CN';

        const actions = document.createElement('div');
        actions.className = 'desk-login-actions';
        const test = document.createElement('button');
        test.textContent = '测试连接';
        test.title = '只探端口（几毫秒），确认 OpenD 是否在跑';
        test.addEventListener('click', () => {
            this.options.onTest({
                host: host.value.trim() || FUTU_DEFAULT_HOST,
                port: Number(port.value) || Number(FUTU_DEFAULT_PORT),
            });
        });
        const help = document.createElement('button');
        help.textContent = '帮助';
        help.title = 'FutuOpenD 连接教程（下载 / 安装 / 登录三步）';
        // ★ 复刻 miniqt：点「帮助」先弹**教程窗**，再让用户点「打开下载页面」✓
        help.addEventListener('click', () => this._showFutuHelp());
        actions.append(test, help);

        pane.append(
            tip,
            this._row('网关地址', host),
            this._row('网关端口', port),
            flags,
            this._row('交易环境', env),
            this._row('交易市场', market),
            actions,
        );
        return pane;
    }

    /**
     * FutuOpenD 连接教程（**复刻 miniqt `_FutuHelpDialog`** ✓）
     *
     * 以前点「帮助」直接跳浏览器，用户看不到步骤 → 现在弹窗讲三步，底部
     * 「打开下载页面」再开外链，「关闭」只关窗 ✓
     */
    private _showFutuHelp(): void {
        ensureStyle(STYLE_ID, CSS);
        const mask = document.createElement('div');
        mask.className = 'desk-help-mask';
        const box = document.createElement('div');
        box.className = 'desk-help-box';

        const head = document.createElement('div');
        head.className = 'desk-help-head';
        head.innerHTML = '<span>FutuOpenD 股票行情连接教程</span>';
        const close = document.createElement('button');
        close.className = 'desk-help-close';
        close.textContent = '✕';
        close.title = '关闭';
        head.appendChild(close);

        const body = document.createElement('div');
        body.className = 'desk-help-body';
        body.innerHTML = `<div class="desk-help-steps">
            <p>1. 打开富途官网，下载并安装 <b>FutuOpenD</b> 客户端：<br>
                <a href="#" data-open-url>${FUTU_SETUP_URL}</a></p>
            <p>2. 注册 / 登录 FutuOpenD，并保持客户端处于登录状态（不要关闭）。</p>
            <p>3. 回到 minibt desk 股票登录窗口，点「测试连接」通过后，再点「登录」。</p>
        </div>`;

        const foot = document.createElement('div');
        foot.className = 'desk-help-foot';
        const open = document.createElement('button');
        open.className = 'desk-help-btn primary';
        open.textContent = '打开下载页面';
        open.title = FUTU_SETUP_URL;
        const cancel = document.createElement('button');
        cancel.className = 'desk-help-btn';
        cancel.textContent = '关闭';
        cancel.title = '不打开网页，直接关窗';
        foot.append(open, cancel);

        box.append(head, body, foot);
        mask.appendChild(box);

        const openUrl = () => this.options.onOpenUrl?.(FUTU_SETUP_URL);
        const dismiss = () => mask.remove();
        open.addEventListener('click', () => {
            openUrl();
            dismiss();
        });
        (body.querySelector('[data-open-url]') as HTMLElement | null)
            ?.addEventListener('click', (event) => {
                event.preventDefault();
                openUrl();
            });
        cancel.addEventListener('click', dismiss);
        close.addEventListener('click', dismiss);
        mask.addEventListener('mousedown', (event) => {
            if (event.target === mask) dismiss();
        });
        document.body.appendChild(mask);
    }

    private _checked(name: string): boolean {
        const node = this.panes[this.kind].querySelector(
            `[data-f="${name}"]`) as HTMLInputElement | null;
        return !!node?.checked;
    }

    /** 当前面板的表单值（勾选框是 boolean，输入框去空格 ✓） */
    private _values(kind: LoginKind = this.kind): Record<string, unknown> {
        const values: Record<string, unknown> = {};
        for (const node of Array.from(
            this.panes[kind].querySelectorAll('[data-f]'))) {
            const input = node as HTMLInputElement | HTMLSelectElement;
            const name = input.dataset.f!;
            values[name] = input instanceof HTMLInputElement
                && input.type === 'checkbox'
                ? input.checked : input.value.trim();
        }
        return values;
    }

    /** 有任何改动 → 400ms 后落盘（正在输入时不会每键都发 ✓） */
    private _watchDirty(): void {
        if (this.dirtyWatched) return;
        this.dirtyWatched = true;
        for (const kind of ['futures', 'stocks', 'crypto',
                            'ctp', 'xtp'] as LoginKind[]) {
            const pane = this.panes[kind];
            const handler = () => this._flushDirty(kind);
            pane.addEventListener('input', handler);
            pane.addEventListener('change', handler);
        }
    }

    private _flushDirty(kind: LoginKind): void {
        if (this.dirtyTimer) window.clearTimeout(this.dirtyTimer);
        this.dirtyTimer = window.setTimeout(() => {
            this.dirtyTimer = 0;
            this.options.onDirty?.(kind, kind === 'crypto'
                ? this._cryptoValues() : this._values(kind));
        }, 400);
    }

    /** 立刻落盘（关闭登录框 / 提交前 ✓） */
    private _saveNow(kind: LoginKind = this.kind): void {
        if (this.dirtyTimer) {
            window.clearTimeout(this.dirtyTimer);
            this.dirtyTimer = 0;
        }
        this.options.onDirty?.(kind, kind === 'crypto'
            ? this._cryptoValues() : this._values(kind));
    }

    private _submit(): void {
        if (this.busy) return;
        const values = this._values();
        if (this.kind === 'futures') {
            const username = String(values.username || '');
            const password = String(values.password || '');
            const real = !!values.real;
            const missing: string[] = [];
            if (!username) missing.push('用户名');
            if (!password) missing.push('登录密码');
            if (real) {
                if (!String(values.broker || '')) missing.push('期货公司');
                if (!String(values.account || '')) missing.push('资金账号');
                if (!String(values.trade_password || '')) {
                    missing.push('交易密码（每次都要输入）');
                }
            }
            if (missing.length) {
                this._warn(`${loginT('还缺：')}${missing.map((item) => loginT(item)).join(' / ')}`);
                return;
            }
        }
        if (this.kind === 'crypto') {
            this.options.onSubmit('crypto', this._cryptoValues());
            return;
        }
        if (this.kind === 'xtp') {
            const missing: string[] = [];
            if (!String(values.trade_front || '').trim()) missing.push('交易前置');
            if (!String(values.user_id || '').trim()) missing.push('投资者账号');
            if (!String(values.password || '')) missing.push('密码');
            if (missing.length) {
                this._warn(`${loginT('还缺：')}${missing.map((item) => loginT(item)).join(' / ')}`);
                return;
            }
            this.options.onSubmit('xtp', values);
            return;
        }
        if (this.kind === 'ctp') {
            const missing: string[] = [];
            if (!String(values.front || '').trim()) missing.push('行情前置');
            if (!String(values.broker_id || '').trim()) missing.push('经纪商代码');
            if (!String(values.user_id || '').trim()) missing.push('投资者账号');
            if (!String(values.password || '')) missing.push('密码');
            if (missing.length) {
                this._warn(`${loginT('还缺：')}${missing.map((item) => loginT(item)).join(' / ')}`);
                return;
            }
        }
        if (this.kind === 'stocks') {
            values.port = Number(values.port) || Number(FUTU_DEFAULT_PORT);
            values.host = String(values.host || FUTU_DEFAULT_HOST);
            if (values.trade && String(values.trd_env) === 'REAL') {
                void uiConfirm('将连接富途真实交易账户，确认继续？', { danger: true })
                    .then((ok) => {
                        if (ok) this.options.onSubmit(this.kind, values);
                    });
                return;
            }
        }
        this.options.onSubmit(this.kind, values);
    }

    /** 表单校验失败：状态栏红字提示（不提交 ✓） */
    private _warn(text: string): void {
        this.status.textContent = text;
        this.status.className = 'desk-login-status error';
        const box = this.element.querySelector('.desk-login') as HTMLElement;
        if (box) {
            box.classList.remove('shake');
            void box.offsetWidth;      // 触发重排，动画能重放 ✓
            box.classList.add('shake');
        }
    }

    // ------------------------------------------------------------- 公开
    get visible(): boolean {
        return this.element.style.display !== 'none';
    }

    open(kind: LoginKind = 'futures',
         saved: Record<string, any> | null = null): void {
        this._stopSourceNotice();
        this.element.style.display = '';
        this.setKind(kind);
        this.setSaved(kind, saved || {});
        this.status.textContent = '';
        this.status.className = 'desk-login-status';
        this.busy = false;
        this.submitButton.disabled = false;
        this.submitButton.textContent = this._checked('real') ? '实盘登录' : '登录';
        const first = this.panes[this.kind].querySelector(
            '[data-f="username"], [data-f="host"], [data-f="proxy"], '
            + '[data-f="front"], [data-f="trade_front"]'
        ) as HTMLInputElement | null;
        window.setTimeout(() => first?.focus(), 30);
    }

    /** 后端记住的账号 → 预填（密码只在「记住密码」时才有 ✓） */
    setSaved(kind: LoginKind, saved: Record<string, any>): void {
        saved = saved || {};
        // ★ 没记住密码时清空上一次的密码，避免关闭"记住密码"后仍误提交旧密码
        if (!('password' in saved)) {
            const password = this.panes[kind].querySelector(
                '[data-f="password"]') as HTMLInputElement | null;
            if (password) password.value = '';
        }
        // ① 先把保存过的值逐个回填（勾选框 = boolean，输入框 = 字符串 ✓）
        for (const [name, value] of Object.entries(saved)) {
            const node = this.panes[kind].querySelector(
                `[data-f="${name}"]`) as HTMLInputElement | null;
            if (!node) continue;
            if (node.type === 'checkbox') node.checked = !!value;
            else if (value !== null && value !== undefined) node.value = String(value);
        }
        // ② 再按"用户预期"修正默认值（**必须在回填之后**，否则又被覆盖 ✗）
        const rememberNode = this.panes[kind].querySelector(
            '[data-f="remember"]') as HTMLInputElement | null;
        if (rememberNode && kind === 'futures') {
            // 没保存过密码 → 默认勾上（点一次「登录」就把密码记住 ✓）
            const hasPassword = typeof saved.password === 'string'
                && saved.password !== '';
            rememberNode.checked = saved.remember === undefined
                ? true
                : (!!saved.remember || !hasPassword);
        }
        const tradeNode = this.panes[kind].querySelector(
            '[data-f="trade"]') as HTMLInputElement | null;
        if (tradeNode && kind === 'stocks') {
            // 模拟盘后端**始终**连官方模拟账户 → 勾选框反映真实情况 ✓
            const env = String(saved.trd_env || 'SIMULATE').toUpperCase();
            if (env === 'SIMULATE') tradeNode.checked = true;
            else if (saved.trade !== undefined) tradeNode.checked = !!saved.trade;
        }
        // ③ 加密：`exchanges='binance,okx'` / `markets='SPOT,UM'` → 勾选框 ✓
        if (kind === 'crypto' && typeof saved.exchanges === 'string') {
            const pickedEx = String(saved.exchanges).split(',');
            for (const key of ['binance', 'okx', 'bybit']) {
                const box = this.panes.crypto.querySelector(
                    `[data-f="ex_${key}"]`) as HTMLInputElement | null;
                if (box) box.checked = pickedEx.includes(key);
            }
        }
        if (kind === 'crypto' && typeof saved.markets === 'string') {
            const picked = String(saved.markets).split(',');
            for (const key of ['SPOT', 'UM', 'CM']) {
                const box = this.panes.crypto.querySelector(
                    `[data-f="market_${key}"]`) as HTMLInputElement | null;
                if (box) box.checked = picked.includes(key);
            }
        }
        // ④ 期货：实盘区块显隐 + 按钮文案 + 期货公司回填 ✓
        if (kind === 'futures') {
            const real = this._checked('real');
            this.realBlock.hidden = !real;
            this.submitButton.textContent = real ? '实盘登录' : '登录';
            const brokerNode = this.panes.futures.querySelector(
                '[data-f="broker"]') as HTMLInputElement | null;
            if (brokerNode && saved.broker) {
                brokerNode.value = String(saved.broker);
            }
            const pane = this.panes.futures;
            const auto = pane.querySelector(
                '[data-f="auto_login"]') as HTMLInputElement | null;
            if (auto) {
                const user = pane.querySelector(
                    '[data-f="username"]') as HTMLInputElement | null;
                const pass = pane.querySelector(
                    '[data-f="password"]') as HTMLInputElement | null;
                const remember = pane.querySelector(
                    '[data-f="remember"]') as HTMLInputElement | null;
                const can = !!remember?.checked
                    && !!user?.value.trim() && !!pass?.value;
                auto.disabled = !can;
                if (!can) auto.checked = false;
            }
        }
    }

    private _stopSourceNotice(): void {
        if (this.sourceNoticeTimer) {
            window.clearInterval(this.sourceNoticeTimer);
            this.sourceNoticeTimer = 0;
        }
    }

    /** 行情源重连失败 / 缺凭据时：打开对应登录 tab 并显示错误 + 自动重试倒计时 ✓ */
    setSourceNotice(kind: LoginKind, error: string,
                    retryAt?: number | null): void {
        if (this.kind !== kind) this.setKind(kind);
        this._stopSourceNotice();
        const text = String(error || loginT('行情源连接异常'));
        const at = Number(retryAt || 0);
        const update = (): void => {
            let suffix = '';
            if (at > 0) {
                const left = Math.max(0, Math.ceil(at - Date.now() / 1000));
                suffix = left > 0
                    ? loginT('（{seconds}s 后自动重试）', { seconds: left })
                    : loginT('（正在重试…）');
            }
            this.status.textContent = `${text}${suffix}`;
            this.status.className = 'desk-login-status error';
        };
        update();
        if (at > 0) {
            this.sourceNoticeTimer = window.setInterval(update, 1000);
        }
    }

    setKind(kind: LoginKind): void {
        this._stopSourceNotice();
        this.kind = (kind === 'stocks' || kind === 'crypto'
            || kind === 'ctp' || kind === 'xtp')
            ? kind : 'futures';
        for (const name of ['futures', 'stocks', 'crypto',
                            'ctp', 'xtp'] as LoginKind[]) {
            const on = name === this.kind;
            this.tabs[name].classList.toggle('on', on);
            this.panes[name].hidden = !on;
        }
        this.submitButton.textContent = this.kind === 'futures'
            ? (this._checked('real') ? '实盘登录' : '登录') : '连接';
        this.submitButton.title = this.kind === 'futures'
            ? '登录天勤（快期模拟 / 实盘 ✓）'
            : (this.kind === 'stocks'
                ? '连接 FutuOpenD 网关（后台连接 ✓）'
                : (this.kind === 'ctp'
                    ? '连接 CTP 期货柜台行情（只读 ✓）'
                    : (this.kind === 'xtp'
                        ? '连接 XTP 股票柜台交易（行情仍用富途 ✓）'
                        : '连接加密公开行情（只读 ✓）')));
        this.status.textContent = '';
        this.status.className = 'desk-login-status';
        this.options.onCommand?.(this.kind);
    }

    /** 后端回推的登录状态（`pending` / `ok` / `error` / `test` ✓） */
    setState(patch: Record<string, any>): void {
        const kind = ((patch.kind === 'stocks' || patch.kind === 'crypto'
            || patch.kind === 'ctp' || patch.kind === 'xtp')
            ? patch.kind : 'futures') as LoginKind;
        if (kind !== this.kind) {
            // 另一个市场的结果：只在成功时提示（别抢当前面板 ✓）
            if (!patch.ok) return;
            this.setKind(kind);
        }
        const state = String(patch.state || '');
        const text = String(patch.text || '');
        this.status.textContent = text;
        this.status.className = 'desk-login-status';
        if (state === 'pending' || state === 'test') {
            this.status.classList.add('pending');
        } else if (patch.ok === true || state === 'ok') {
            this.status.classList.add('ok');
        } else if (patch.ok === false || state === 'error') {
            this.status.classList.add('error');
        }
        this.busy = state === 'pending';
        this.submitButton.disabled = this.busy;
        if (state === 'ok') {
            window.setTimeout(() => this.close(), 900);
        }
    }

    setTheme(theme: DeskTheme): void {
        this.theme = themeMode(theme);
        this.element.classList.toggle('theme-light', this.theme === 'light');
        this.element.classList.toggle('theme-dark', this.theme !== 'light');
    }

    close(): void {
        // ★ 关窗前把填的内容落盘（用户 2026-11-05：填完直接关就丢了 ✗）
        this._stopSourceNotice();
        this._saveNow();
        this.element.style.display = 'none';
        this.busy = false;
        this.submitButton.disabled = false;
    }
}
