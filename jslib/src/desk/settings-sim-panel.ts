/** 设置页「模拟账户」子页（含 mini-chart）：懒加载 chunk ✓ */
import { renderMiniChart } from './mini-chart';
import { CASH_PRESETS, FEE_MODES } from './settings-shared';

export function renderSim(pg: any): void {
        const settings = pg.sim.settings || {};
        // 打开这一页时向后端要一次（后端刚推回来的那次不要 ✗）
        if (!pg.quiet) pg.options.onCommand('sim_analysis', {});
        pg._title('模拟账户');
        pg._section('账户设置');
        // ★ 回放带策略时以 minibt 的 config / 合约为准（用户要求 ✓）
        const note = document.createElement('div');
        note.className = 'desk-muted';
        note.style.margin = '0 0 8px';
        note.textContent = '回放带策略时：初始资金 / 保证金率 / 手续费 / 合约乘数'
            + ' 跟随策略的 minibt 配置；这里用于手动交易 / 无策略回放。';
        pg.body.appendChild(note);
        // 初始现金：下拉预设（10 万 ~ 100 万）+ 手动填任意值 ✓
        const cashBox = document.createElement('div');
        cashBox.className = 'desk-settings-inline';
        const current = Math.round(Number(settings.initial_cash) || 100000);
        const cash = document.createElement('input');
        cash.type = 'number';
        cash.className = 'desk-settings-input';
        cash.min = '1';
        cash.step = '1000';
        cash.style.width = '130px';
        cash.value = String(current);
        cash.title = '本地模拟账户的初始现金（可以直接填任意金额 ✓）';
        const preset = pg._select(
            CASH_PRESETS.map((item: any) => ({ value: String(item.value),
                                          label: item.label })),
            CASH_PRESETS.some((item: any) => item.value === current)
                ? String(current) : '',
            (value: any) => {
                const picked = Number(value);
                if (!Number.isFinite(picked) || picked <= 0) return;
                cash.value = String(picked);      // 选了下拉 → 填进输入框 ✓
                applyCash(pg, picked);
            });
        // 下拉里加一条「自定义」（当前值不在预设里时选中它 ✓）
        const custom = document.createElement('option');
        custom.value = '';
        custom.textContent = '自定义';
        preset.insertBefore(custom, preset.firstChild);
        const apply = pg._button('应用', () => {
            const value = Number(cash.value);
            if (!Number.isFinite(value) || value <= 0) {
                cash.focus();
                return;
            }
            applyCash(pg, value);
        });
        cash.addEventListener('keydown', (event: any) => {
            if (event.key === 'Enter') applyCash(pg, Number(cash.value));
        });
        cash.addEventListener('change', () => {
            const value = Number(cash.value);
            if (Number.isFinite(value) && value > 0) applyCash(pg, value);
        });
        cashBox.append(preset, cash, apply);
        pg._row('money', '账户初始现金',
                  '选 10 万 ~ 100 万，或直接在框里填任意金额（应用后按新金额重置账户 ✓）',
                  cashBox);

        const mode = pg._select(FEE_MODES,
                                  String(settings.fee_mode || 'fixed'),
                                  (value: any) => pg.options.onSetting(
                                      'sim_fee_mode', value));
        pg._row('chart', '交易手续费用', '只能设置其中之一：固定每手 / 成交额百分比',
                  mode);

        const fee = document.createElement('input');
        fee.type = 'number';
        fee.className = 'desk-settings-input';
        fee.min = '0';
        fee.step = '0.01';
        fee.style.width = '110px';
        fee.value = String(Number(settings.fee_value) || 0);
        const isPercent = String(settings.fee_mode || 'fixed') === 'percent';
        fee.title = isPercent ? '成交额的百分之几（0.5 = 0.5%）'
            : '每手固定多少钱';
        fee.addEventListener('change', () => {
            const value = Number(fee.value);
            if (Number.isFinite(value) && value >= 0) {
                pg.options.onSetting('sim_fee_value', value);
            }
        });
        pg._row('money', isPercent ? '百分比手续费（%）' : '固定手续费（元 / 手）',
                  isPercent ? '例：0.5 表示成交额的 0.5%'
                      : '例：5 表示每手 5 元', fee);

        const actions = document.createElement('div');
        actions.className = 'desk-settings-actions';
        actions.append(
            pg._button('刷新分析', () => pg.options.onCommand(
                'sim_analysis', {})),
            pg._button('重置模拟账户', () => pg.options.onCommand(
                'sim_reset', {}), true));
        pg.body.appendChild(actions);

        const summary = pg.sim.summary || {};
        pg._section('账户概况');
        const cards = document.createElement('div');
        cards.className = 'desk-settings-cards';
        const initial = Number(summary.initial_cash
            || settings.initial_cash || 0);
        for (const [name, value, tone] of [
                ['账户权益', summary.balance, 'vs-initial'],
                ['平仓盈亏', summary.realized, 'sign'],
                ['手续费', summary.commission, 'none'],
                ['成交次数', summary.trades, 'count'],
                ['平仓次数', summary.closes, 'count'],
                ['盈利次数', summary.wins, 'count']] as const) {
            const card = document.createElement('div');
            card.className = 'desk-settings-card';
            const title = document.createElement('div');
            title.className = 'desk-settings-card-title';
            title.textContent = name;
            const number = document.createElement('div');
            number.className = 'desk-settings-card-value';
            if (tone === 'vs-initial') {
                const amount = Number(value) || 0;
                number.textContent = amount.toLocaleString(undefined, {
                    minimumFractionDigits: 2, maximumFractionDigits: 2,
                });
                // 和初始现金比：多 → 红（盈利），少 → 绿（亏损）✓
                number.classList.toggle('up', amount > initial);
                number.classList.toggle('down', amount < initial);
            } else if (tone === 'sign') {
                const amount = Number(value) || 0;
                number.textContent = amount.toLocaleString(undefined, {
                    minimumFractionDigits: 2, maximumFractionDigits: 2,
                });
                number.classList.toggle('up', amount > 0);
                number.classList.toggle('down', amount < 0);
            } else if (tone === 'none') {
                number.textContent = (Number(value) || 0).toLocaleString(
                    undefined, { minimumFractionDigits: 2,
                                 maximumFractionDigits: 2 });
            } else {
                number.textContent = value === undefined || value === null
                    ? '--' : String(value);
            }
            card.append(title, number);
            cards.appendChild(card);
        }
        pg.body.appendChild(cards);

        pg._section('账户权益曲线');
        const equityHost = document.createElement('div');
        equityHost.className = 'desk-settings-chart';
        pg.body.appendChild(equityHost);
        renderMiniChart(equityHost, [{
            name: '账户权益',
            color: 'var(--desk-accent, #2962ff)',
            points: pg.sim.equity || [],
        }], {
            height: 180,
            area: true,
            format: (value: any) => value.toFixed(0),
            empty: '还没有成交，权益曲线为空',
        });

        pg._section('各品种累计盈亏');
        const profitHost = document.createElement('div');
        profitHost.className = 'desk-settings-chart';
        pg.body.appendChild(profitHost);
        renderMiniChart(profitHost, (pg.sim.series || []).map((item: any) => ({
            name: item.name,
            color: item.color,
            points: item.points || [],
        })), {
            height: 180,
            zeroLine: true,
            format: (value: any) => value.toFixed(0),
            empty: '还没有平仓记录（平仓后这里会出现累计盈亏曲线）',
        });

        pg._section('各品种统计');
        const table = pg.sim.table || {};
        const columns = table.columns || [];
        const rows = table.rows || [];
        if (!columns.length || !rows.length) {
            const empty = document.createElement('div');
            empty.className = 'desk-settings-desc';
            empty.textContent = '暂无成交记录';
            pg.body.appendChild(empty);
            return;
        }
        const grid = document.createElement('div');
        grid.className = 'desk-settings-table';
        const head = document.createElement('div');
        head.className = 'desk-settings-table-row head';
        for (const name of columns) {
            const cell = document.createElement('span');
            cell.textContent = name;
            head.appendChild(cell);
        }
        grid.appendChild(head);
        for (const row of rows) {
            const line = document.createElement('div');
            line.className = 'desk-settings-table-row';
            (row as any[]).forEach((value: any, index: number) => {
                const cell = document.createElement('span');
                cell.textContent = String(value);
                const numeric = Number(String(value).replace(/[,\s]/g, ''));
                if (index >= 4 && Number.isFinite(numeric)) {
                    cell.classList.toggle('up', numeric > 0);
                    cell.classList.toggle('down', numeric < 0);
                }
                line.appendChild(cell);
            });
            grid.appendChild(line);
        }
        pg.body.appendChild(grid);
    }

    /** 应用初始现金（立刻落盘 + 重置账户 ✓） */
    function applyCash(pg: any, value: number): void {
        const amount = Math.round(Number(value) || 0);
        if (amount <= 0) return;
        pg.options.onSetting('sim_initial_cash', amount);
    }
