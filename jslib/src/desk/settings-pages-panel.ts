/** 设置页中低频子页（模拟账户 / 资讯数据源 / 告警通道）：懒加载 chunk ✓ */
import { getAppLanguage } from './app-language';
import { settingsT } from './i18n/settings-dict';
import { formatDateTime } from './desk-format';
import { ICONS } from './settings-shared';

export function renderInfoSources(pg: any): void {
        const data = pg.infoStatus;
        const values = pg.options.values || {};
        const installed = data.installed !== false;
        const cache = (data.cache || {}) as Record<string, unknown>;
        const last = Number(cache.last_fetch || 0);
        const en = getAppLanguage() === 'en';
        const sep = en ? ' · ' : '　·　';
        const lastText = last
            ? (en ? formatDateTime(new Date(last * 1000))
                : new Date(last * 1000).toLocaleString('zh-CN', {
                    hour12: false }))
            : '';
        pg._title('资讯数据源');
        if (!pg.quiet) {
            pg.options.onCommand('info_status', {});
            pg.options.onCommand('info_sources', {});
        }
        pg._section('AkShare（免费、无需 token）');
        pg._row('info', 'AkShare',
            installed
                ? `${settingsT('已安装')} ${String(data.version || '')}`
                + sep + settingsT('快讯 / 要闻 / 财经日历 / 个股新闻都从这里取')
                : '未安装 —— 在终端执行：pip install "minibt[news]"',
            pg._button('重新检测', () => {
                pg.options.onCommand('info_status', {});
                pg.options.onCommand('info_sources', {});
            }));
        pg._row('folder', '本地缓存',
            settingsT('资讯 {news} 条 · 日历 {calendar} 条', {
                news: String(cache.news || 0),
                calendar: String(cache.calendar || 0),
            })
            + (last ? `${sep}${settingsT('上次抓取')} ${lastText}` : ''),
            pg._button('清空缓存', () => {
                pg.options.onCommand('info_clear', {});
            }));
        const sources = pg.infoSources.length ? pg.infoSources
            : ((data.sources || []) as Array<Record<string, unknown>>);
        if (sources.length) {
            pg._section('独立来源（可单独启停）');
            for (const item of sources) {
                const name = String(item.name || '');
                const label = String(item.label || name);
                if (!name) continue;
                const enabled = item.enabled !== false;
                const healthy = item.healthy !== false
                    && !String(item.last_error || '');
                const kinds = Array.isArray(item.kinds)
                    ? (item.kinds as unknown[]).map(String).join(' / ')
                    : '';
                const lastOk = Number(item.last_ok || 0);
                const lastError = String(item.last_error || '');
                const detail = [
                    kinds ? settingsT('类型：{value}', { value: kinds }) : '',
                    settingsT('计费：{value}', {
                        value: String(item.billing || 'free'),
                    }),
                    lastError
                        ? settingsT('最近失败：{value}', { value: lastError })
                        : (lastOk
                            ? settingsT('上次成功：{value}', {
                                value: new Date(lastOk * 1000)
                                    .toLocaleTimeString('zh-CN', {
                                        hour12: false }),
                            })
                            : settingsT('尚未抓取')),
                    Number(item.latency_ms || 0)
                        ? `${Number(item.latency_ms).toFixed(0)}ms` : '',
                    item.api_key_set
                        ? settingsT('API Key：已设置（{hint}）', {
                            hint: String(item.api_key_hint || '••••'),
                        }) : '',
                ].filter(Boolean).join(sep);
                const shownLabel = healthy
                    ? settingsT(label)
                    : settingsT('{label}（异常）', { label: settingsT(label) });
                pg._row(`source_${name}`,
                    shownLabel, detail,
                    pg._switch(enabled, (checked: any) => {
                        pg.options.onCommand('source_config', {
                            action: 'set', name, enabled: checked,
                        });
                    }));
            }
        }
        const choices = sources.map((item: any) => ({
            value: String(item.name || ''),
            label: String(item.label || item.name || ''),
        })).filter((item: any) => item.value);
        if (choices.length) {
            pg._section('数据源 API Key（可选）');
            let selectedName = choices[0].value;
            const keyHint = (): string => {
                const item = sources.find((row: any) =>
                    String(row.name || '') === selectedName);
                if (!item) return settingsT('未设置');
                if (item.api_key_set) {
                    return settingsT('已保存（{hint}）', {
                        hint: String(item.api_key_hint || '••••'),
                    });
                }
                if (item.requires_key) {
                    return settingsT('未设置（该来源需要 API Key，保存后自动启用）');
                }
                return settingsT('未设置（内置 AkShare 来源无需 key）');
            };
            const keyInput = document.createElement('input');
            keyInput.type = 'password';
            keyInput.className = 'desk-settings-input';
            keyInput.autocomplete = 'off';
            keyInput.placeholder = keyHint();
            const keySelect = pg._select(choices, selectedName,
                (value: any) => {
                    selectedName = value;
                    keyInput.placeholder = keyHint();
                    keyInput.value = '';
                });
            const saveKey = pg._button('保存 Key', () => {
                const apiKey = keyInput.value.trim();
                if (!apiKey) {
                    pg.options.onToast?.('warning', settingsT('请先填写 API Key'));
                    return;
                }
                pg.options.onCommand('source_config', {
                    action: 'set', name: selectedName, api_key: apiKey,
                });
                keyInput.value = '';
                pg.options.onToast?.('success', settingsT('API Key 已保存（脱敏显示）'));
            }, true);
            const clearKey = pg._button('清除 Key', () => {
                pg.options.onCommand('source_config', {
                    action: 'clear_key', name: selectedName,
                });
            });
            const keyBox = document.createElement('div');
            keyBox.className = 'desk-settings-inline';
            keyBox.append(keyInput, saveKey, clearKey);
            pg._row('key', '来源',
                '选择要配置 key 的来源（内置 AkShare 来源无需 key）',
                keySelect);
            pg._row('key', 'API Key',
                '只保存在本机偏好；日志 / 补丁只返回脱敏提示，不回传明文',
                keyBox);
        }
        pg._section('本地历史');
        const retention = Number(cache.retention_days
            || values.info_history_days || 60);
        pg._row('folder', '历史保留天数',
            settingsT('缓存保留最近 {days} 天的讯息 / 日历（30~90 天；重启后仍可回看）', {
                days: retention,
            }),
            pg._select([
                { value: '30', label: settingsT('30 天') },
                { value: '60', label: settingsT('60 天（默认）') },
                { value: '90', label: settingsT('90 天') },
            ], String(values.info_history_days ?? retention),
            (value: any) => pg.options.onSetting(
                'info_history_days', Number(value) || 60)));
        if (String(data.last_error || '')) {
            pg._section('上次抓取错误');
            const box = document.createElement('pre');
            box.className = 'desk-settings-audit';
            box.textContent = String(data.last_error);
            pg.body.appendChild(box);
        }
        pg._section('说明');
        const note = document.createElement('div');
        note.className = 'desk-settings-note';
        note.textContent = settingsT('资讯数据全部来自 AkShare 封装的数据源'
            + '（新浪 / 东方财富 / 财新 / 百度股市通 / 上期能源）；'
            + '本机只缓存「标题 + 时间 + 来源 + 链接 + 短摘要」，不存正文。');
        pg.body.appendChild(note);
    }

export function renderAlerts(pg: any): void {
        const data = pg.notify || {};
        const config = (data.config || {}) as Record<string, any>;
        const wecom = config.wecom || {};
        const xtuis = config.xtuis || {};
        const email = config.email || {};
        const hook = config.webhook || {};
        // 打开这一页时向后端要一次（后端刚推回来的那次不要再要 ✗）
        if (!pg.quiet) {
            pg.options.onCommand('ops', {});
            pg.options.onCommand('ops_equity', {});
        }
        pg._title('告警通道');
        pg._section('微信公众号（推荐：关注公众号就能收到）');
        let xtuisEnabled = !!xtuis.enabled;
        const xtuisOn = pg._switch(xtuisEnabled, (checked: any) => {
            xtuisEnabled = checked;
            pg.options.onCommand('ops_notify_config', {
                kind: 'xtuis', values: { enabled: checked } });
        });
        const token = pg._input(String(xtuis.token || ''),
            '关注公众号 xtuis → 回复 token 获取');
        const custom = pg._input(String(xtuis.url || ''),
            '留空 = https://wx.xtuis.cn/{token}.send');
        const saveX = pg._button('保存', () => {
            pg.options.onCommand('ops_notify_config', {
                kind: 'xtuis',
                // 填了 token 就顺手启用（少一步 ✓）
                values: { enabled: xtuisEnabled || !!token.value.trim(),
                          token: token.value.trim(),
                          url: custom.value.trim() },
            });
            pg.options.onToast?.('success', settingsT('公众号推送已保存'));
        }, true);
        const wrap = (items: HTMLElement[]) => {
            const box = document.createElement('div');
            box.className = 'desk-settings-inline';
            for (const item of items) box.appendChild(item);
            return box;
        };
        pg._row('bell', '启用公众号推送', '定时任务 / 预警 / 交易通知都会发到这里',
            xtuisOn);
        pg._row('info', 'Token', '关注公众号后按提示回复 token', token);
        pg._row('info', '推送地址', '换同类服务时改这里（{token} 是占位符）',
            wrap([custom, saveX]));

        pg._section('企业微信 / 邮件 / 自定义 Webhook');
        const wecomInput = pg._input(String(wecom.webhook || ''),
            'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=');
        pg._row('bell', '企业微信群机器人', '填 Webhook 地址即可',
            wrap([wecomInput, pg._button('保存', () => {
                pg.options.onCommand('ops_notify_config', {
                    kind: 'wecom',
                    values: { enabled: true,
                              webhook: wecomInput.value.trim() },
                });
                pg.options.onToast?.('success', settingsT('企业微信已保存'));
            })]));
        const host = pg._input(String(email.host || ''), 'smtp.qq.com');
        const port = pg._input(String(email.port || 465), '465');
        const user = pg._input(String(email.user || ''), '账号');
        const pass = pg._input(String(email.password || ''), '授权码',
                                 'password');
        const to = pg._input(String(email.to || ''), '收件人');
        pg._row('info', 'SMTP 服务器', '发信服务器 + 端口',
            wrap([host, port]));
        pg._row('info', '账号 / 授权码', '邮箱账号与 SMTP 授权码',
            wrap([user, pass]));
        pg._row('info', '收件人', '测试与告警都发到这里',
            wrap([to, pg._button('保存邮件', () => {
                pg.options.onCommand('ops_notify_config', {
                    kind: 'email',
                    values: { enabled: true, host: host.value.trim(),
                              port: Number(port.value || 465),
                              user: user.value.trim(),
                              password: pass.value,
                              to: to.value.trim(),
                              from: user.value.trim() },
                });
                pg.options.onToast?.('success', settingsT('邮件通道已保存'));
            })]));
        const hookUrl = pg._input(String(hook.url || ''),
            'https://…（Server酱 / PushPlus / 钉钉 / 自建）');
        const hookBody = pg._input(String(hook.template || ''),
            '{"title":"{title}","text":"{text}"}');
        pg._row('info', '自定义 Webhook', 'POST JSON；模板支持 {title}{text}{level}',
            wrap([hookUrl, hookBody, pg._button('保存', () => {
                pg.options.onCommand('ops_notify_config', {
                    kind: 'webhook',
                    values: { enabled: true, url: hookUrl.value.trim(),
                              method: String(hook.method || 'POST'),
                              template: hookBody.value.trim() },
                });
                pg.options.onToast?.('success', settingsT('Webhook 已保存'));
            })]));

        pg._section('测试与记录');
        pg._row('bell', '发送测试',
            '每个通道各发一条，下面能看到每个通道的返回',
            pg._button('发送测试', () => {
                pg.options.onCommand('ops_notify_test', {});
            }, true));
        if (String(data.last_error || '')) {
            const box = document.createElement('pre');
            box.className = 'desk-settings-audit';
            box.textContent = String(data.last_error);
            pg.body.appendChild(box);
        }
        const history = (data.history || []) as Array<Record<string, any>>;
        if (history.length) {
            const box = document.createElement('pre');
            box.className = 'desk-settings-audit';
            box.textContent = history.slice(0, 8).map((row: any) => {
                const at = new Date(Number(row.at || 0) * 1000)
                    .toLocaleString('zh-CN', { hour12: false });
                const parts = ((row.results || []) as Array<Record<string, any>>)
                    .map((item: any) => `${item.channel}:${
                        item.ok ? 'ok' : 'fail'}`);
                return `${at}  ${String(row.title || '')}  ${parts.join(' ')}`;
            }).join('\n');
            pg.body.appendChild(box);
        }
        renderAlertRules(pg);
    }

    /** 告警规则：哪些事件推手机 / 等级 / 去重窗口（v1.3.7-92 ✓） */
    function renderAlertRules(pg: any): void {
        const rules = (pg.notify.alert_rules || []) as Array<Record<string, any>>;
        const sep = getAppLanguage() === 'en' ? ' · ' : '　·　';
        pg._section('告警规则（哪些事要推手机）');
        if (!rules.length) {
            const hint = document.createElement('div');
            hint.className = 'desk-settings-note';
            hint.textContent = '正在读取规则…（保存一次通道或点「发送测试」也会刷新）';
            pg.body.appendChild(hint);
            return;
        }
        const draft = new Map<string, Record<string, any>>();
        // ★ v1.3.7-96：按来源分组（交易 / 预警 / 持仓 / 行情 / 定时任务 /
        //   策略 / 资讯 / 系统），顺序跟目录一致，不另造分组名 ✓
        const order: string[] = [];
        for (const row of rules) {
            const group = String(row.source || '其它');
            if (!order.includes(group)) order.push(group);
        }
        for (const group of order) {
            const items = rules.filter((row: any) =>
                String(row.source || '其它') === group);
            const head = document.createElement('div');
            head.className = 'desk-settings-section';
            const groupName = settingsT(group);
            head.textContent = getAppLanguage() === 'en'
                ? `${groupName} (${items.length})`
                : `${group}（${items.length}）`;
            pg.body.appendChild(head);
        for (const row of items) {
            const id = String(row.id || '');
            draft.set(id, { id, enabled: !!row.enabled,
                            level: String(row.level || 'info'),
                            min_interval: Number(row.min_interval || 0),
                            threshold: Number(row.threshold || 0) });
            const box = document.createElement('div');
            box.className = 'desk-settings-row';
            const icon = document.createElement('span');
            icon.className = 'desk-settings-icon';
            icon.innerHTML = ICONS.bell;
            const text = document.createElement('div');
            text.className = 'desk-settings-text';
            const nameEl = document.createElement('div');
            nameEl.className = 'desk-settings-name';
            nameEl.textContent = settingsT(String(row.label || id));
            const descEl = document.createElement('div');
            descEl.className = 'desk-settings-desc';
            descEl.textContent = settingsT(String(row.desc || ''))
                + sep + settingsT(String(row.source || ''));
            text.append(nameEl, descEl);
            const control = document.createElement('div');
            control.className = 'desk-settings-inline';
            const level = pg._select(
                [{ value: 'info', label: '一般' },
                 { value: 'warning', label: '重要' },
                 { value: 'error', label: '严重' }],
                String(row.level || 'info'),
                (value: any) => {
                    const item = draft.get(id);
                    if (item) item.level = String(value);
                });
            const wait = pg._input(String(row.min_interval || 0),
                                     '去重（秒）');
            wait.style.width = '86px';
            wait.addEventListener('input', () => {
                const item = draft.get(id);
                if (item) item.min_interval = Number(wait.value || 0);
            });
            const toggle = pg._switch(!!row.enabled, (checked: any) => {
                const item = draft.get(id);
                if (item) item.enabled = checked;
            });
            control.append(toggle, level);
            // ★ v1.3.7-93：有阈值的规则（浮亏 % / 分钟）多一个输入框 ✓
            if (row.threshold_label) {
                const limitLabel = settingsT(String(row.threshold_label || '阈值'));
                const limitUnit = settingsT(String(row.threshold_unit || ''));
                const limit = pg._input(String(row.threshold ?? ''),
                                          limitLabel);
                limit.style.width = '110px';
                limit.title = getAppLanguage() === 'en'
                    ? `${limitLabel} (${limitUnit})`
                    : `${limitLabel}（${limitUnit}）`;
                limit.addEventListener('input', () => {
                    const item = draft.get(id);
                    if (item) item.threshold = Number(limit.value || 0);
                });
                control.appendChild(limit);
            } else {
                control.appendChild(wait);
            }
            box.append(icon, text, control);
            pg.body.appendChild(box);
        }
        }
        const bar = document.createElement('div');
        bar.className = 'desk-settings-buttons';
        bar.appendChild(pg._button('保存规则', () => {
            pg.options.onCommand('ops_alert_rules', {
                action: 'save', rules: [...draft.values()],
            });
            pg.options.onToast?.('success', settingsT('告警规则已保存'));
        }, true));
        bar.appendChild(pg._button('恢复默认', () => {
            pg.options.onCommand('ops_alert_rules', { action: 'reset' });
        }));
        pg.body.appendChild(bar);

        // ★ v1.3.7-94：静默时段 / 每日汇总（默认都关 ✓）
        const settings = (pg.notify.alert_settings || {}) as Record<string, any>;
        const quiet = settings.quiet || {};
        const digest = settings.digest || {};
        const quietState: Record<string, any> = {
            enabled: !!quiet.enabled,
            allow: String(quiet.allow_level || 'error') };
        const digestState = { enabled: !!digest.enabled };
        pg._section('静默时段 / 每日汇总');
        const qStart = pg._input(String(quiet.start || '23:00'), '23:00');
        const qEnd = pg._input(String(quiet.end || '08:00'), '08:00');
        qStart.style.width = '90px';
        qEnd.style.width = '90px';
        const allow = pg._select(
            [{ value: 'error', label: '只推「严重」' },
             { value: 'warning', label: '推「重要」以上' },
             { value: 'info', label: '全都推' }],
            String(quiet.allow_level || 'error'),
            (value: any) => { quietState.allow = value; });
        pg._row('bell', '静默时段',
            '这段时间里只推送选中的级别（比如半夜只推严重）',
            pg._switch(!!quiet.enabled, (checked: any) => {
                quietState.enabled = checked;
            }));
        pg._row('info', '静默起止', '支持跨零点（23:00 → 08:00）',
            (() => {
                const box = document.createElement('div');
                box.className = 'desk-settings-inline';
                box.append(qStart, document.createTextNode('→'), qEnd, allow);
                return box;
            })());
        const digestAt = pg._input(String(digest.at || '16:00'), '16:00');
        digestAt.style.width = '90px';
        pg._row('bell', '每日汇总', '每天到点发一条，把当天命中 / 被压制的告警汇总',
            pg._switch(!!digest.enabled, (checked: any) => {
                digestState.enabled = checked;
            }));
        pg._row('info', '汇总时间', '默认 16:00（收盘后）',
            digestAt);
        // ★ v1.3.7-95：自定义资讯关键词
        const keywordRow = document.createElement('div');
        keywordRow.className = 'desk-settings-row';
        const kIcon = document.createElement('span');
        kIcon.className = 'desk-settings-icon';
        kIcon.innerHTML = ICONS.bell;
        const kText = document.createElement('div');
        kText.className = 'desk-settings-text';
        const kWords = ((settings.keywords || []) as string[]).join(',');
        const kName = document.createElement('div');
        kName.className = 'desk-settings-name';
        kName.textContent = '资讯关键词';
        const kDesc = document.createElement('div');
        kDesc.className = 'desk-settings-desc';
        kDesc.textContent = '标题或摘要命中就推；'
            + '多个用逗号分隔（如「降息,抛储,碳酸锂」）';
        kText.append(kName, kDesc);
        const kInput = pg._input(kWords, '降息, 抛储, 碳酸锂');
        kInput.style.width = '260px';
        const kControl = document.createElement('div');
        kControl.className = 'desk-settings-inline';
        kControl.append(kInput, pg._button('保存关键词', () => {
            pg.options.onCommand('ops_alert_rules', {
                action: 'settings',
                keywords: kInput.value.trim(),
            });
            pg.options.onToast?.('success', settingsT('资讯关键词已保存'));
        }));
        keywordRow.append(kIcon, kText, kControl);
        pg.body.appendChild(keywordRow);

        // ★ v1.3.7-95：账户净值曲线（回撤告警的依据）
        renderEquityCurve(pg);

        const bar2 = document.createElement('div');
        bar2.className = 'desk-settings-buttons';
        bar2.appendChild(pg._button('保存静默 / 汇总', () => {
            pg.options.onCommand('ops_alert_rules', {
                action: 'settings',
                quiet: { enabled: quietState.enabled,
                         start: qStart.value.trim() || '23:00',
                         end: qEnd.value.trim() || '08:00',
                         allow_level: quietState.allow
                             || String(quiet.allow_level || 'error') },
                digest: { enabled: digestState.enabled,
                          at: digestAt.value.trim() || '16:00' },
            });
            pg.options.onToast?.('success', settingsT('静默 / 汇总设置已保存'));
        }, true));
        pg.body.appendChild(bar2);
    }

    /** 账户净值曲线（近 30 天；没有数据就提示"还没有采样" ✓） */
    function renderEquityCurve(pg: any): void {
        const stats = (pg.equity.stats || {}) as Record<string, any>;
        pg._section(settingsT('账户净值曲线（近 30 天）'));
        const note = document.createElement('div');
        note.className = 'desk-settings-note';
        const points = (stats.points_list || []) as Array<[number, number]>;
        if (!points.length) {
            note.textContent = settingsT(
                '还没有采样（要连上交易账户、跑一会儿才有点）；每 60 秒记一条。');
            pg.body.appendChild(note);
            return;
        }
        const today = Number(stats.today_pnl || 0);
        note.textContent = settingsT(
            '当前 {current} · 峰值 {peak} · 回撤 {dd}% · 近 30 天最大回撤 {mdd}% · 今日 {today}', {
                current: Number(stats.current || 0).toFixed(0),
                peak: Number(stats.peak || 0).toFixed(0),
                dd: Number(stats.drawdown || 0).toFixed(1),
                mdd: Number(stats.max_drawdown || 0).toFixed(1),
                today: `${today >= 0 ? '+' : ''}${today.toFixed(0)}`,
            });
        pg.body.appendChild(note);
        const canvas = document.createElement('canvas');
        canvas.className = 'desk-settings-equity';
        canvas.width = 640;
        canvas.height = 140;
        pg.body.appendChild(canvas);
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        const values = points.map((row: any) => Number(row[1]) || 0);
        const min = Math.min(...values);
        const max = Math.max(...values);
        const span = max - min || 1;
        const style = getComputedStyle(pg.element);
        const line = style.getPropertyValue('--desk-accent') || '#4c8dff';
        const grid = style.getPropertyValue('--desk-border') || '#333';
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.strokeStyle = grid;
        ctx.lineWidth = 1;
        for (let i = 0; i <= 4; i += 1) {
            const y = 8 + (canvas.height - 16) * i / 4;
            ctx.beginPath();
            ctx.moveTo(4, y);
            ctx.lineTo(canvas.width - 4, y);
            ctx.stroke();
        }
        ctx.strokeStyle = line;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        points.forEach((row, index) => {
            const x = 4 + (canvas.width - 8) * (index / Math.max(1, points.length - 1));
            const y = 8 + (canvas.height - 16)
                * (1 - ((Number(row[1]) || 0) - min) / span);
            if (index === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
        });
        ctx.stroke();
    }

    // ------------------------------------------------------------ 模拟账户
