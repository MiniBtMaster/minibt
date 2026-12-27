# 后端界面文案盘点清单（Phase 9）

> 由 `python scripts/i18n_backend_scan.py` 自动生成。扫描 `minibt/desk/**.py` 中
> `patch_toast / patch_status / patch_rows_loading / patch_login / patch_boot / `
> `_protocol_push_toast / _toast`、UI patch dict 字面量、toast 按钮 / 菜单数据等。
> 状态含义：**已覆盖**（前端词典有对应 key，含模板）、**需模板**（静态提示待补）、
> **需结构化**（含 `{vN}` 动态参数，需模板词典 + params）、**不译**（数据/标识符豁免）。

- 记录数：**530**；去重文案：**442**
- 按类型：`toast` 424 · `alert` 46 · `login` 29 · `status` 28 · `menu` 2 · `rows_loading` 1
- 按状态：**已覆盖** 442

| # | 场景 | 类型 | 次数 | 文案（中文源 / 模板） | 状态 | 来源文件 |
| --- | --- | --- | ---: | --- | --- | --- |
| 1 | 下单/撤单/交易、模拟盘/交易 | toast | 6 | `交易未启用` | 已覆盖 | commands_trade.py, trading.py |
| 2 | commands_view.py、commands_workbench.py、开发者工具、数据平台、文件导入导出、策略实验室任务 | toast | 6 | `打开文件夹` | 已覆盖 | commands_datahub.py, commands_dev.py, commands_export.py, commands_lab.py, commands_view.py, commands_workbench.py |
| 3 | PI 助手、commands_ai.py | toast | 5 | `会话不存在` | 已覆盖 | commands_ai.py, commands_pi.py |
| 4 | commands_view.py、commands_workbench.py、开发者工具、文件导入导出、策略实验室任务 | toast | 5 | `打开文件` | 已覆盖 | commands_dev.py, commands_export.py, commands_lab.py, commands_view.py, commands_workbench.py |
| 5 | commands_replay.py、其它命令 | toast | 4 | `{v1} 没有持仓` | 已覆盖 | commands_misc.py, commands_replay.py |
| 6 | PI 助手、告警/预警、文件浏览 | toast | 4 | `导入失败` | 已覆盖 | commands_alert.py, commands_explorer.py, commands_pi.py |
| 7 | 编辑器 | toast | 4 | `已加指标：{v1}` | 已覆盖 | commands_editor.py |
| 8 | 指标库、本地图表 | toast | 4 | `指标加不上图：{v1}` | 已覆盖 | commands_indicator.py, commands_local.py |
| 9 | TradingView 指标、本地图表 | toast | 3 | `{v1} 没有可用的 K 线` | 已覆盖 | commands_local.py, commands_tv.py |
| 10 | 登录/行情源切换 | alert/login/toast | 3 | `登录失败（原因未知）` | 已覆盖 | commands_login.py |
| 11 | 图表/指标 | toast | 3 | `研究图层加载失败：{v1}` | 已覆盖 | commands_chart.py |
| 12 | 登录/行情源切换 | login/status/toast | 3 | `股票行情连接已恢复（FutuOpenD 已重新连接）` | 已覆盖 | commands_login.py |
| 13 | 登录/行情源切换 | login/status/toast | 3 | `股票行情连接已断开（FutuOpenD {v1}:{v2} 已关闭或正在更新） → 股票报价 / K 线暂停更新；期货 / 本地图表不受影响。请重新打开并登录 FutuOpenD 后，在「登录 → 股票」重新点「连接」` | 已覆盖 | commands_login.py |
| 14 | 图表/指标、登录/行情源切换 | status | 3 | `请稍候` | 已覆盖 | commands_chart.py, commands_login.py |
| 15 | 告警/预警 | toast | 3 | `预警模板不存在：{v1}` | 已覆盖 | commands_alert.py |
| 16 | 其它命令 | toast | 2 | `{v1} 没有现价，稍后再试` | 已覆盖 | commands_misc.py |
| 17 | 编辑器 | alert/toast | 2 | `{v1} 里没有可用的指标（函数或 BtIndicator 类） —— 检查是否有语法错误（编辑器「语法检查」）；若指标是在 `__main__` 里现算的，请改用 `btplot(gui="desk")`，或直接在「指标」面板里选` | 已覆盖 | commands_editor.py |
| 18 | 编辑器 | alert/toast | 2 | `{v1} 里没有可用的指标：文件里既没有定义指标类 / 函数，也没有导入指标目录里的指标；如果指标是在 `__main__` 里现算的，请改用 `btplot(gui="desk")`，或直接在「指标」面板里选` | 已覆盖 | commands_editor.py |
| 19 | 编辑器 | alert/toast | 2 | `{v1} 预检未通过：{v2}{v3}` | 已覆盖 | commands_editor.py |
| 20 | 图表/指标 | alert/toast | 2 | `不支持的周期：{v1}（周期单位是秒，5 分钟 = 300）` | 已覆盖 | commands_chart.py |
| 21 | 图表/指标 | alert/toast | 2 | `不支持的周期：{v1}（天勤日线以内支持任意秒；日线以上需整天且不超过 28 天）` | 已覆盖 | commands_chart.py |
| 22 | 平台运维 | toast | 2 | `任务不存在` | 已覆盖 | commands_ops.py |
| 23 | PI 助手、commands_ai.py | toast | 2 | `会话不存在（可能已删除）` | 已覆盖 | commands_ai.py, commands_pi.py |
| 24 | PI 助手、commands_ai.py | toast | 2 | `分支失败：会话不存在` | 已覆盖 | commands_ai.py, commands_pi.py |
| 25 | 图表/指标 | alert/toast | 2 | `切换周期失败：天勤行情最大支持 28 天周期，{v1} 暂不支持 → 已保持原周期` | 已覆盖 | commands_chart.py |
| 26 | 图表/指标 | alert/toast | 2 | `切换周期失败：无法获取 {v1} 的 K 线{v2}（该周期可能不支持 / 行情源无数据）→ 已保持原周期` | 已覆盖 | commands_chart.py |
| 27 | TradingView 指标、本地图表 | toast | 2 | `在线取数失败：{v1}` | 已覆盖 | commands_local.py, commands_tv.py |
| 28 | commands_ai.py、布局/工作区 | toast | 2 | `导出失败：{v1}` | 已覆盖 | commands_ai.py, commands_layout.py |
| 29 | 文件导入导出 | toast | 2 | `导出失败：内容为空` | 已覆盖 | commands_export.py |
| 30 | 文件导入导出 | toast | 2 | `导出失败：写文件出错` | 已覆盖 | commands_export.py |
| 31 | 布局/工作区 | toast | 2 | `已保存布局：{v1}` | 已覆盖 | commands_layout.py |
| 32 | 模板 | toast | 2 | `已保存模板：{v1}` | 已覆盖 | commands_templates.py |
| 33 | 本地图表、策略保存/回测/优化 | toast | 2 | `已加策略：{v1}` | 已覆盖 | commands_local.py, commands_strategy.py |
| 34 | 图表/指标 | toast | 2 | `已叠加研究图层：{v1}` | 已覆盖 | commands_chart.py |
| 35 | 文件浏览 | toast | 2 | `已导入 {v1}（下次启动自动加载 ✓）` | 已覆盖 | commands_explorer.py |
| 36 | 模板 | toast | 2 | `已应用模板：{v1}` | 已覆盖 | commands_templates.py |
| 37 | 登录/行情源切换 | login/toast | 2 | `已恢复：{v1}` | 已覆盖 | commands_login.py |
| 38 | 图表/指标 | toast | 2 | `已移除研究图层` | 已覆盖 | commands_chart.py |
| 39 | commands_tick.py | toast | 2 | `已跳过 {v1} 个未登录行情源的图表` | 已覆盖 | commands_tick.py |
| 40 | 布局/工作区 | alert/toast | 2 | `布局里的本地数据找不到：{v1}` | 已覆盖 | commands_layout.py |
| 41 | 文件浏览 | toast | 2 | `操作失败` | 已覆盖 | commands_explorer.py |
| 42 | 本地图表、编辑器 | toast | 2 | `文件不存在` | 已覆盖 | commands_editor.py, commands_local.py |
| 43 | 编辑器 | alert/toast | 2 | `本地数据 {v1} 还没加载，先打开一次图表再试` | 已覆盖 | commands_editor.py |
| 44 | 图表/指标 | alert/toast | 2 | `正在取 {v1} 的 K 线（该周期首次切换要先下载历史，图稍后自动刷新）` | 已覆盖 | commands_chart.py |
| 45 | 图表/指标 | toast | 2 | `比较商品 {v1} 没有 K 线` | 已覆盖 | commands_chart.py |
| 46 | 布局/工作区 | toast | 2 | `没找到布局` | 已覆盖 | commands_layout.py |
| 47 | 模板 | toast | 2 | `没找到模板 {v1}` | 已覆盖 | commands_templates.py |
| 48 | 图表/指标 | toast | 2 | `没有可移除的研究图层` | 已覆盖 | commands_chart.py |
| 49 | 编辑器 | alert/toast | 2 | `策略 {v1} 加到图表失败：{v2}` | 已覆盖 | commands_editor.py |
| 50 | 编辑器 | alert/toast | 2 | `策略使用 klines1..klines{v1} 写法（没有 get_kline 合约名）→ 必须先选好布局并加载本地合约；当前本地图表只有 {v2} 个合约` | 已覆盖 | commands_editor.py |
| 51 | 本地图表、策略保存/回测/优化 | alert | 2 | `策略加到图表失败` | 已覆盖 | commands_local.py, commands_strategy.py |
| 52 | 策略保存/回测/优化、编辑器 | alert | 2 | `策略合约无法加载` | 已覆盖 | commands_editor.py, commands_strategy.py |
| 53 | 编辑器 | alert/toast | 2 | `策略里的本地合约找不到：{v1}` | 已覆盖 | commands_editor.py |
| 54 | 编辑器 | alert/toast | 2 | `策略需要 {v1} 个本地合约；自动布局目前最多支持 4 个` | 已覆盖 | commands_editor.py |
| 55 | 策略保存/回测/优化、编辑器 | alert | 2 | `策略需要的K线数量不够` | 已覆盖 | commands_editor.py, commands_strategy.py |
| 56 | 图表/指标 | alert/toast | 2 | `该图表已加载策略「{v1}」：策略里的合约是**固定周期**的，切换周期与策略冲突 → 请先删除策略，再切换周期（指标不受影响，有指标也能换周期 ✓）` | 已覆盖 | commands_chart.py |
| 57 | 布局/工作区 | alert/toast | 2 | `这个布局只有 {v1} 格，策略需要 {v2} 格 → 不能应用（会丢掉策略的合约）` | 已覆盖 | commands_layout.py |
| 58 | 文件导入导出 | toast | 2 | `重试` | 已覆盖 | commands_export.py |
| 59 | 数据平台 | toast | 2 | `需要选择数据集` | 已覆盖 | commands_datahub.py |
| 60 | 登录/行情源切换 | login | 1 | `CTP 行情已经连上了（无需重复连接）` | 已覆盖 | commands_login.py |
| 61 | 登录/行情源切换 | login | 1 | `CTP 连接失败：{v1}` | 已覆盖 | commands_login.py |
| 62 | 登录/行情源切换 | login | 1 | `CTP 连接成功：{v1} 个合约` | 已覆盖 | commands_login.py |
| 63 | 图表/指标 | toast | 1 | `Footprint 计算失败：{v1}` | 已覆盖 | commands_chart.py |
| 64 | 登录/行情源切换 | login | 1 | `FutuOpenD 连接已断开：请重新打开并登录 FutuOpenD，再在「登录 → 股票」点「连接」` | 已覆盖 | commands_login.py |
| 65 | 数据平台 | toast | 1 | `Parquet 已导出：{v1}` | 已覆盖 | commands_datahub.py |
| 66 | 平台运维 | toast | 1 | `Token 已撤销` | 已覆盖 | commands_ops.py |
| 67 | 平台运维 | toast | 1 | `Token 已生成（只显示一次，请立刻复制）` | 已覆盖 | commands_ops.py |
| 68 | 登录/行情源切换 | login | 1 | `XTP 交易已经连上了（无需重复连接）` | 已覆盖 | commands_login.py |
| 69 | 登录/行情源切换 | login | 1 | `XTP 交易登录成功（行情仍用富途）` | 已覆盖 | commands_login.py |
| 70 | 登录/行情源切换 | login | 1 | `XTP 交易连接失败：{v1}` | 已覆盖 | commands_login.py |
| 71 | 数据平台 | toast | 1 | `{v1} Tick → {v2}s：{v3} 根` | 已覆盖 | commands_datahub.py |
| 72 | 行情报价 | status | 1 | `{v1} · 0 行（{v2}）` | 已覆盖 | commands_quote.py |
| 73 | 行情报价 | status | 1 | `{v1} · 0 行（已跳过）` | 已覆盖 | commands_quote.py |
| 74 | 行情报价 | status | 1 | `{v1} · 0 行（点「刷新」加载合约）` | 已覆盖 | commands_quote.py |
| 75 | 行情报价 | status | 1 | `{v1} · 0 行（离线 · 无本地缓存）` | 已覆盖 | commands_quote.py |
| 76 | commands_tick.py | status | 1 | `{v1} · {v2} · 加载中…` | 已覆盖 | commands_tick.py |
| 77 | 行情报价 | status | 1 | `{v1} · {v2} 行` | 已覆盖 | commands_quote.py |
| 78 | 行情报价 | status | 1 | `{v1} · {v2} 行（本地缓存 · 更新中）` | 已覆盖 | commands_quote.py |
| 79 | 行情报价 | status | 1 | `{v1} · {v2} 行（本地缓存）` | 已覆盖 | commands_quote.py |
| 80 | 行情报价 | status | 1 | `{v1} · {v2} 行（离线 · 本地缓存）` | 已覆盖 | commands_quote.py |
| 81 | 行情报价 | status | 1 | `{v1} · 加载中…` | 已覆盖 | commands_quote.py |
| 82 | 行情报价 | status | 1 | `{v1} · 加载失败` | 已覆盖 | commands_quote.py |
| 83 | 行情报价 | status | 1 | `{v1} · 本地缓存 · 行情更新中…` | 已覆盖 | commands_quote.py |
| 84 | 图表/指标 | toast | 1 | `{v1} · 解析 {v2} 条` | 已覆盖 | commands_chart.py |
| 85 | 数据平台 | toast | 1 | `{v1} → {v2}：{v3} 根` | 已覆盖 | commands_datahub.py |
| 86 | 数据平台 | toast | 1 | `{v1} 为付费源：约 {v2} 行 / {v3} {v4}，需确认（confirm_paid=true）` | 已覆盖 | commands_datahub.py |
| 87 | 账户/切换 | toast | 1 | `{v1} 未登录，无法切换{v2}` | 已覆盖 | commands_account.py |
| 88 | 数据平台 | toast | 1 | `{v1} 来源需付费确认（confirm_paid=true）` | 已覆盖 | commands_datahub.py |
| 89 | 图表/指标 | toast | 1 | `{v1} 没有 K 线数据（检查行情权限）` | 已覆盖 | commands_chart.py |
| 90 | 告警/预警 | toast | 1 | `{v1} 的 K 线一直没取到（行情未就绪 / 该周期没有数据）→ 周期没有切换，工具栏已退回原周期` | 已覆盖 | commands_alert.py |
| 91 | 图表/指标 | toast | 1 | `{v1} 行情已恢复，正在补齐数据…` | 已覆盖 | commands_chart.py |
| 92 | 本地图表 | toast | 1 | `{v1} 还没加载，先打开一次图表` | 已覆盖 | commands_local.py |
| 93 | 本地图表 | toast | 1 | `{v1} 需付费确认：约 {v2} 行 / {v3} {v4}` | 已覆盖 | commands_local.py |
| 94 | 图表/指标 | toast | 1 | `{v1}（研究图层已隐藏）` | 已覆盖 | commands_chart.py |
| 95 | 数据平台 | toast | 1 | `{v1}：{v2} 行，缺口 {v3} 处（{v4} 段）` | 已覆盖 | commands_datahub.py |
| 96 | 数据平台 | toast | 1 | `{v1}：{v2}，约 {v3} 行` | 已覆盖 | commands_datahub.py |
| 97 | 数据平台 | toast | 1 | `{v1}：已补齐（{v2} 行，缺口 {v3}）` | 已覆盖 | commands_datahub.py |
| 98 | 数据平台 | toast | 1 | `{v1}：本地数据完整（{v2} 行）` | 已覆盖 | commands_datahub.py |
| 99 | 本地图表 | toast | 1 | `下单失败：{v1}` | 已覆盖 | commands_local.py |
| 100 | 文件浏览 | toast | 1 | `个人包 {v1}：{v2}` | 已覆盖 | commands_explorer.py |
| 101 | commands_workbench.py | toast | 1 | `交易工作台不可用` | 已覆盖 | commands_workbench.py |
| 102 | 下单/撤单/交易 | toast | 1 | `交易未启用（行情/交易接口没连上）` | 已覆盖 | commands_trade.py |
| 103 | commands_sim.py | toast | 1 | `交易风控已解除` | 已覆盖 | commands_sim.py |
| 104 | 平台运维 | toast | 1 | `任务「{v1}」已更新` | 已覆盖 | commands_ops.py |
| 105 | 指标库 | toast | 1 | `任务不存在或已结束：{v1}` | 已覆盖 | commands_indicator.py |
| 106 | 平台运维 | toast | 1 | `任务名不能为空` | 已覆盖 | commands_ops.py |
| 107 | 平台运维 | toast | 1 | `任务已删除` | 已覆盖 | commands_ops.py |
| 108 | 平台运维 | toast | 1 | `休市日设置失败：{v1}` | 已覆盖 | commands_ops.py |
| 109 | 平台运维 | toast | 1 | `保存告警规则失败：{v1}` | 已覆盖 | commands_ops.py |
| 110 | 平台运维 | toast | 1 | `保存告警设置失败：{v1}` | 已覆盖 | commands_ops.py |
| 111 | 数据平台 | toast | 1 | `保存品种失败：{v1}` | 已覆盖 | commands_datahub.py |
| 112 | 平台运维 | toast | 1 | `保存外部信号订阅失败：{v1}` | 已覆盖 | commands_ops.py |
| 113 | 平台运维 | toast | 1 | `保存外部信号配置失败：{v1}` | 已覆盖 | commands_ops.py |
| 114 | PI 助手 | toast | 1 | `保存失败（检查文件权限）` | 已覆盖 | commands_pi.py |
| 115 | 编辑器 | toast | 1 | `保存失败：{v1}` | 已覆盖 | commands_editor.py |
| 116 | commands_drawings.py | toast | 1 | `保存策略失败：{v1}` | 已覆盖 | commands_drawings.py |
| 117 | PI 助手 | toast | 1 | `保存预算失败` | 已覆盖 | commands_pi.py |
| 118 | 告警/预警 | toast | 1 | `保存预警模板需要 name 与 rule` | 已覆盖 | commands_alert.py |
| 119 | 平台运维 | toast | 1 | `修改任务失败：{v1}` | 已覆盖 | commands_ops.py |
| 120 | PI 助手 | toast | 1 | `修改预览已失效（已处理或会话已停止）` | 已覆盖 | commands_pi.py |
| 121 | 图表/指标 | alert | 1 | `先删除策略再切换周期` | 已覆盖 | commands_chart.py |
| 122 | 图表/指标 | toast | 1 | `先打开图表再加研究图层` | 已覆盖 | commands_chart.py |
| 123 | 本地图表 | toast | 1 | `先选择本地数据再加只读叠加` | 已覆盖 | commands_local.py |
| 124 | 开发者工具 | toast | 1 | `切换复权失败：{v1}` | 已覆盖 | commands_dev.py |
| 125 | 登录/行情源切换 | login | 1 | `初始化失败：{v1}` | 已覆盖 | commands_login.py |
| 126 | commands_sim.py | toast | 1 | `初始现金要大于 0` | 已覆盖 | commands_sim.py |
| 127 | 编辑器 | toast | 1 | `删除失败` | 已覆盖 | commands_editor.py |
| 128 | commands_tick.py | toast | 1 | `刷新失败（{v1}）: {v2}` | 已覆盖 | commands_tick.py |
| 129 | 登录/行情源切换 | login | 1 | `加密行情已经连上了（无需重复连接）` | 已覆盖 | commands_login.py |
| 130 | 指标库 | toast | 1 | `加指标失败：{v1} 不在「我的脚本」里（目录没收录 / 没有 BtIndicator 类或函数 / 语法错误）` | 已覆盖 | commands_indicator.py |
| 131 | 指标库 | toast | 1 | `加指标失败：{v1} 预检未通过：{v2}{v3}` | 已覆盖 | commands_indicator.py |
| 132 | 行情报价 | toast | 1 | `加载合约失败：{v1}` | 已覆盖 | commands_quote.py |
| 133 | 本地图表 | toast | 1 | `加载本地数据失败：{v1}` | 已覆盖 | commands_local.py |
| 134 | 文件浏览 | toast | 1 | `包不存在：{v1}` | 已覆盖 | commands_explorer.py |
| 135 | PI 助手 | toast | 1 | `压缩检查点不存在` | 已覆盖 | commands_pi.py |
| 136 | 策略保存/回测/优化 | alert | 1 | `参数优化前体检没通过` | 已覆盖 | commands_strategy.py |
| 137 | strategy_lab.py | toast | 1 | `参数优化时间较长` | 已覆盖 | strategy_lab.py |
| 138 | 平台运维 | toast | 1 | `发送失败` | 已覆盖 | commands_ops.py |
| 139 | 数据平台 | toast | 1 | `取数估算失败：{v1}` | 已覆盖 | commands_datahub.py |
| 140 | 本地图表 | toast | 1 | `只读叠加 {v1} 失败：{v2}` | 已覆盖 | commands_local.py |
| 141 | PI 助手 | toast | 1 | `合并失败：{v1}` | 已覆盖 | commands_pi.py |
| 142 | 图表/指标 | alert | 1 | `合约不存在 / 无法加载` | 已覆盖 | commands_chart.py |
| 143 | 编辑器 | alert | 1 | `合约数量太多` | 已覆盖 | commands_editor.py |
| 144 | 平台运维 | toast | 1 | `告警规则已保存` | 已覆盖 | commands_ops.py |
| 145 | 平台运维 | toast | 1 | `告警规则已恢复默认` | 已覆盖 | commands_ops.py |
| 146 | 平台运维 | toast | 1 | `告警设置已保存` | 已覆盖 | commands_ops.py |
| 147 | 平台运维 | toast | 1 | `告警通道已保存` | 已覆盖 | commands_ops.py |
| 148 | 协议基础 | menu | 1 | `周期` | 已覆盖 | protocol.py |
| 149 | 数据平台 | toast | 1 | `品种已保存：{v1}` | 已覆盖 | commands_datahub.py |
| 150 | commands_replay.py | toast | 1 | `回放下单失败：{v1}` | 已覆盖 | commands_replay.py |
| 151 | 账户/切换 | toast | 1 | `回放中已锁定「本地模拟」账户，退出回放后才能切换账户` | 已覆盖 | commands_account.py |
| 152 | commands_replay.py | toast | 1 | `回放指标计算失败：{v1}` | 已覆盖 | commands_replay.py |
| 153 | commands_replay.py | toast | 1 | `回放结束：已按当前价平仓 {v1}` | 已覆盖 | commands_replay.py |
| 154 | commands_replay.py | toast | 1 | `回放：正在加载历史 K 线…` | 已覆盖 | commands_replay.py |
| 155 | commands_replay.py | toast | 1 | `回放：没有可用的历史 K 线` | 已覆盖 | commands_replay.py |
| 156 | 策略保存/回测/优化 | alert | 1 | `回测前体检没通过` | 已覆盖 | commands_strategy.py |
| 157 | 平台运维 | toast | 1 | `回滚失败：{v1}` | 已覆盖 | commands_ops.py |
| 158 | 编辑器 | toast | 1 | `回退失败：检查点不存在或文件不可写` | 已覆盖 | commands_editor.py |
| 159 | 其它命令 | toast | 1 | `图上没有策略` | 已覆盖 | commands_misc.py |
| 160 | 文件导入导出 | toast | 1 | `复制路径` | 已覆盖 | commands_export.py |
| 161 | 开发者工具 | toast | 1 | `复权方式不合法` | 已覆盖 | commands_dev.py |
| 162 | 平台运维 | toast | 1 | `外部信号已去重` | 已覆盖 | commands_ops.py |
| 163 | 平台运维 | toast | 1 | `外部信号测试已发送` | 已覆盖 | commands_ops.py |
| 164 | 平台运维 | toast | 1 | `外部信号订阅已停止` | 已覆盖 | commands_ops.py |
| 165 | 平台运维 | toast | 1 | `外部信号订阅已启动` | 已覆盖 | commands_ops.py |
| 166 | 平台运维 | toast | 1 | `外部信号订阅配置已保存` | 已覆盖 | commands_ops.py |
| 167 | 平台运维 | toast | 1 | `外部信号配置已保存` | 已覆盖 | commands_ops.py |
| 168 | 登录/行情源切换 | status | 1 | `天勤登录失败：{v1}` | 已覆盖 | commands_login.py |
| 169 | 指标库 | toast | 1 | `失效指标实例需要 kind 或 symbol` | 已覆盖 | commands_indicator.py |
| 170 | 文件浏览 | toast | 1 | `安装包校验通过：{v1}` | 已覆盖 | commands_explorer.py |
| 171 | 文件浏览 | toast | 1 | `安装失败` | 已覆盖 | commands_explorer.py |
| 172 | PI 助手 | toast | 1 | `安装失败：{v1}` | 已覆盖 | commands_pi.py |
| 173 | 策略实验室任务 | toast | 1 | `实验不存在` | 已覆盖 | commands_lab.py |
| 174 | 策略实验室任务 | toast | 1 | `实验已删除` | 已覆盖 | commands_lab.py |
| 175 | 账户/切换 | toast | 1 | `富途模拟只能交易股票，期货请用 快期模拟 / TqAccount` | 已覆盖 | commands_account.py |
| 176 | commands_workbench.py | toast | 1 | `对账：本地 {v1} / 券商 {v2} / 差异 {v3}` | 已覆盖 | commands_workbench.py |
| 177 | 平台运维 | toast | 1 | `导入失败：{v1}` | 已覆盖 | commands_ops.py |
| 178 | 布局/工作区 | toast | 1 | `导入失败：不是合法 JSON` | 已覆盖 | commands_layout.py |
| 179 | 布局/工作区 | toast | 1 | `导入失败：缺少 layouts 数组` | 已覆盖 | commands_layout.py |
| 180 | 告警/预警 | toast | 1 | `导入预警模板需要 items 列表` | 已覆盖 | commands_alert.py |
| 181 | 平台运维 | toast | 1 | `导入：把导出的 JSON 粘进「导入任务」对话框（或改天做文件选择）` | 已覆盖 | commands_ops.py |
| 182 | 文件浏览 | toast | 1 | `导出失败` | 已覆盖 | commands_explorer.py |
| 183 | 文件导入导出 | toast | 1 | `导出失败：Parquet 需要安装 pyarrow` | 已覆盖 | commands_export.py |
| 184 | 文件导入导出 | toast | 1 | `导出失败：{v1}: {v2}` | 已覆盖 | commands_export.py |
| 185 | 策略实验室任务 | toast | 1 | `导出报告失败：{v1}` | 已覆盖 | commands_lab.py |
| 186 | 登录/行情源切换 | status | 1 | `将自动重试；也可在「登录 → 期货」手动重连` | 已覆盖 | commands_login.py |
| 187 | PI 助手 | toast | 1 | `已{v1}{v2} 个文件修改` | 已覆盖 | commands_pi.py |
| 188 | PI 助手 | toast | 1 | `已保存 PI 月度预算（费用上限 ${v1} / token {v2}）` | 已覆盖 | commands_pi.py |
| 189 | 编辑器 | toast | 1 | `已保存 {v1}` | 已覆盖 | commands_editor.py |
| 190 | commands_view.py | toast | 1 | `已保存截图：{v1}` | 已覆盖 | commands_view.py |
| 191 | 布局/工作区 | toast | 1 | `已保存指标参数` | 已覆盖 | commands_layout.py |
| 192 | 平台运维 | toast | 1 | `已保存版本 {v1}` | 已覆盖 | commands_ops.py |
| 193 | 告警/预警 | toast | 1 | `已保存预警模板：{v1}` | 已覆盖 | commands_alert.py |
| 194 | 文件浏览 | toast | 1 | `已切换到：{v1}` | 已覆盖 | commands_explorer.py |
| 195 | 编辑器 | toast | 1 | `已删除` | 已覆盖 | commands_editor.py |
| 196 | 布局/工作区 | toast | 1 | `已删除布局` | 已覆盖 | commands_layout.py |
| 197 | 模板 | toast | 1 | `已删除模板` | 已覆盖 | commands_templates.py |
| 198 | 其它命令 | toast | 1 | `已删除策略` | 已覆盖 | commands_misc.py |
| 199 | 文件导入导出 | toast | 1 | `已删除记录：{v1}` | 已覆盖 | commands_export.py |
| 200 | 本地图表 | toast | 1 | `已加载静态数据：{v1}（{v2}秒 × {v3} 根）` | 已覆盖 | commands_local.py |
| 201 | PI 助手 | toast | 1 | `已合并摘要（{v1} 字）` | 已覆盖 | commands_pi.py |
| 202 | 平台运维 | toast | 1 | `已回滚到 {v1}` | 已覆盖 | commands_ops.py |
| 203 | 编辑器 | toast | 1 | `已在 {v1} 中打开 {v2}（第 {v3} 行）` | 已覆盖 | commands_editor.py |
| 204 | 指标库 | toast | 1 | `已失效指标实例（{v1} 个）` | 已覆盖 | commands_indicator.py |
| 205 | PI 助手 | toast | 1 | `已安装 {v1} 个技能` | 已覆盖 | commands_pi.py |
| 206 | 文件浏览 | toast | 1 | `已安装个人包：{v1}` | 已覆盖 | commands_explorer.py |
| 207 | PI 助手 | toast | 1 | `已导入 {v1} 个 pi 会话` | 已覆盖 | commands_pi.py |
| 208 | 布局/工作区 | toast | 1 | `已导入 {v1} 个布局` | 已覆盖 | commands_layout.py |
| 209 | 告警/预警 | toast | 1 | `已导入 {v1} 个模板（共 {v2} 个）` | 已覆盖 | commands_alert.py |
| 210 | 图表/指标 | toast | 1 | `已导入逐笔 CSV：{v1} 条` | 已覆盖 | commands_chart.py |
| 211 | 文件导入导出 | toast | 1 | `已导出 {v1} 行：{v2}` | 已覆盖 | commands_export.py |
| 212 | commands_workbench.py | toast | 1 | `已导出 {v1}：{v2}` | 已覆盖 | commands_workbench.py |
| 213 | 文件浏览 | toast | 1 | `已导出安装包：{v1}` | 已覆盖 | commands_explorer.py |
| 214 | 布局/工作区 | toast | 1 | `已导出：{v1}` | 已覆盖 | commands_layout.py |
| 215 | 布局/工作区 | toast | 1 | `已应用布局：{v1}` | 已覆盖 | commands_layout.py |
| 216 | 平台运维 | toast | 1 | `已开始执行「{v1}」` | 已覆盖 | commands_ops.py |
| 217 | PI 助手 | toast | 1 | `已恢复到压缩前对话` | 已覆盖 | commands_pi.py |
| 218 | 文件浏览 | toast | 1 | `已打开数据目录：{v1}` | 已覆盖 | commands_explorer.py |
| 219 | PI 助手 | toast | 1 | `已打开独立浮窗（置顶）` | 已覆盖 | commands_pi.py |
| 220 | 告警/预警 | toast | 1 | `已挂 {v1} 预警` | 已覆盖 | commands_alert.py |
| 221 | 告警/预警 | toast | 1 | `已按模板 {v1} 创建 {v2} 条预警` | 已覆盖 | commands_alert.py |
| 222 | 平台运维 | toast | 1 | `已按模板新建「{v1}」（默认停用，确认后点启用）` | 已覆盖 | commands_ops.py |
| 223 | PI 助手 | toast | 1 | `已探测到 {v1} 个模型的上下文窗口` | 已覆盖 | commands_pi.py |
| 224 | 平台运维 | toast | 1 | `已提交 {v1} 个到期任务` | 已覆盖 | commands_ops.py |
| 225 | 图表/指标 | toast | 1 | `已提交全部异常行情源重连，稍后依次尝试` | 已覆盖 | commands_chart.py |
| 226 | 平台运维 | toast | 1 | `已撤销 {v1} 个 token` | 已覆盖 | commands_ops.py |
| 227 | commands_workbench.py | toast | 1 | `已撤销条件单` | 已覆盖 | commands_workbench.py |
| 228 | 数据平台 | toast | 1 | `已改名：{v1} → {v2}` | 已覆盖 | commands_datahub.py |
| 229 | 登录/行情源切换 | login | 1 | `已是当前账户：{v1}（无需重复登录）` | 已覆盖 | commands_login.py |
| 230 | 平台运维 | toast | 1 | `已更新` | 已覆盖 | commands_ops.py |
| 231 | TradingView 指标 | toast | 1 | `已添加分组：{v1}（{v2} 个指标 / 策略）` | 已覆盖 | commands_tv.py |
| 232 | 本地图表 | toast | 1 | `已添加数据文件夹：{v1}` | 已覆盖 | commands_local.py |
| 233 | 文件导入导出 | toast | 1 | `已清理 {v1} 条失效导出记录` | 已覆盖 | commands_export.py |
| 234 | 行情报价 | toast | 1 | `已清理 {v1} 条旧快照` | 已覆盖 | commands_quote.py |
| 235 | PI 助手 | toast | 1 | `已清空 PI 用量统计` | 已覆盖 | commands_pi.py |
| 236 | 平台运维 | toast | 1 | `已清空 {v1} 条告警记录` | 已覆盖 | commands_ops.py |
| 237 | 平台运维 | toast | 1 | `已清空 {v1} 条外部信号` | 已覆盖 | commands_ops.py |
| 238 | 文件导入导出 | toast | 1 | `已清空导出历史（文件还在）` | 已覆盖 | commands_export.py |
| 239 | 指标库 | toast | 1 | `已清空指标实例缓存（{v1} 个）` | 已覆盖 | commands_indicator.py |
| 240 | 行情报价 | toast | 1 | `已清空热力图快照` | 已覆盖 | commands_quote.py |
| 241 | 编辑器 | toast | 1 | `已生成 VS Code attach 配置` | 已覆盖 | commands_editor.py |
| 242 | 文件浏览 | toast | 1 | `已移除 {v1}` | 已覆盖 | commands_explorer.py |
| 243 | 告警/预警 | toast | 1 | `已设为默认模板：{v1}` | 已覆盖 | commands_alert.py |
| 244 | 策略实验室任务 | toast | 1 | `已请求取消（当前窗口结束后停止）` | 已覆盖 | commands_lab.py |
| 245 | 登录/行情源切换 | toast | 1 | `已连接，但刷新界面失败：{v1}` | 已覆盖 | commands_login.py |
| 246 | commands_ui.py | toast | 1 | `已重启指标进程：{v1}` | 已覆盖 | commands_ui.py |
| 247 | 文件浏览 | toast | 1 | `已重新加载：{v1}` | 已覆盖 | commands_explorer.py |
| 248 | 图表/指标 | toast | 1 | `已重置全部行情源退避计数` | 已覆盖 | commands_chart.py |
| 249 | TradingView 指标 | toast | 1 | `已重载 {v1} / {v2} 张卡片图表` | 已覆盖 | commands_tv.py |
| 250 | TradingView 指标 | toast | 1 | `已重载卡片图表：{v1}` | 已覆盖 | commands_tv.py |
| 251 | 数据平台 | toast | 1 | `市场配置：{v1} · {v2} · 日切 {v3}:00` | 已覆盖 | commands_datahub.py |
| 252 | 布局/工作区 | alert | 1 | `布局中的合约无法加载` | 已覆盖 | commands_layout.py |
| 253 | 本地图表 | toast | 1 | `布局加载失败，已回滚 ✓` | 已覆盖 | commands_local.py |
| 254 | 布局/工作区 | alert | 1 | `布局数据不在本地` | 已覆盖 | commands_layout.py |
| 255 | strategy_lab.py | toast | 1 | `建议改用「信号参数优化」（指标信号）；当前这次优化不受影响，可以继续等它跑完。` | 已覆盖 | strategy_lab.py |
| 256 | commands_sim.py | toast | 1 | `开始录制 {v1} 个合约 → {v2}` | 已覆盖 | commands_sim.py |
| 257 | 模板 | toast | 1 | `当前图上还没有指标，无法保存模板` | 已覆盖 | commands_templates.py |
| 258 | 模板 | toast | 1 | `当前图还没有指标，无法保存模板` | 已覆盖 | commands_templates.py |
| 259 | 布局/工作区 | toast | 1 | `当前布局没有可保存的格子` | 已覆盖 | commands_layout.py |
| 260 | 模拟盘/交易 | toast | 1 | `当前接口不支持按单撤单` | 已覆盖 | trading.py |
| 261 | 登录/行情源切换 | login | 1 | `当前是 XTP 运行环境，不能连标准 CTP；请用 run_desk_ctp.cmd 重启` | 已覆盖 | commands_login.py |
| 262 | 平台运维 | toast | 1 | `当前没有到期任务` | 已覆盖 | commands_ops.py |
| 263 | TradingView 指标 | toast | 1 | `当前环境不能选择文件夹` | 已覆盖 | commands_tv.py |
| 264 | 行情报价 | toast | 1 | `快照清理失败：{v1}` | 已覆盖 | commands_quote.py |
| 265 | commands_view.py | toast | 1 | `截图保存失败` | 已覆盖 | commands_view.py |
| 266 | commands_view.py | toast | 1 | `截图失败：{v1}: {v2}` | 已覆盖 | commands_view.py |
| 267 | commands_view.py | toast | 1 | `截图失败：没有图片数据` | 已覆盖 | commands_view.py |
| 268 | 图表/指标 | toast | 1 | `所有行情源当前都正常` | 已覆盖 | commands_chart.py |
| 269 | 图表/指标 | status | 1 | `手动重试行情源…` | 已覆盖 | commands_chart.py |
| 270 | commands_sim.py | toast | 1 | `手续费不能小于 0` | 已覆盖 | commands_sim.py |
| 271 | 协议基础 | menu | 1 | `打开图表` | 已覆盖 | protocol.py |
| 272 | 图表/指标 | toast | 1 | `打开图表：{v1}` | 已覆盖 | commands_chart.py |
| 273 | 编辑器 | toast | 1 | `打开外部编辑器失败` | 已覆盖 | commands_editor.py |
| 274 | 编辑器 | toast | 1 | `打开失败` | 已覆盖 | commands_editor.py |
| 275 | 文件导入导出 | toast | 1 | `打开失败：{v1}` | 已覆盖 | commands_export.py |
| 276 | 文件导入导出 | toast | 1 | `打开导出目录失败：{v1}` | 已覆盖 | commands_export.py |
| 277 | commands_terminal.py | toast | 1 | `打开系统终端失败：{v1}` | 已覆盖 | commands_terminal.py |
| 278 | 文件浏览 | toast | 1 | `打开网页失败：{v1}` | 已覆盖 | commands_explorer.py |
| 279 | 平台运维 | toast | 1 | `执行失败` | 已覆盖 | commands_ops.py |
| 280 | 平台运维 | toast | 1 | `找不到 token` | 已覆盖 | commands_ops.py |
| 281 | commands_workbench.py | toast | 1 | `找不到这个条件单` | 已覆盖 | commands_workbench.py |
| 282 | 策略实验室任务 | toast | 1 | `报告已导出：{v1}` | 已覆盖 | commands_lab.py |
| 283 | 指标库 | toast | 1 | `指标 {v1} 加不上图：{v2}` | 已覆盖 | commands_indicator.py |
| 284 | 指标库 | toast | 1 | `指标统计已重置（实例 {v1} · 任务 {v2}）` | 已覆盖 | commands_indicator.py |
| 285 | 指标库 | toast | 1 | `指标选择器加载失败：{v1}` | 已覆盖 | commands_indicator.py |
| 286 | 数据平台 | toast | 1 | `换月拼接（{v1}）：{v2} 根` | 已覆盖 | commands_datahub.py |
| 287 | 本地图表 | toast | 1 | `换源被拒绝：{v1}` | 已覆盖 | commands_local.py |
| 288 | PI 助手 | toast | 1 | `改写内容不能为空` | 已覆盖 | commands_pi.py |
| 289 | PI 助手 | toast | 1 | `改写失败：会话不存在` | 已覆盖 | commands_pi.py |
| 290 | commands_local_trade.py | toast | 1 | `改单失败：{v1}` | 已覆盖 | commands_local_trade.py |
| 291 | 数据平台 | toast | 1 | `改名失败：{v1}` | 已覆盖 | commands_datahub.py |
| 292 | 数据平台 | toast | 1 | `数据平台任务失败：{v1}` | 已覆盖 | commands_datahub.py |
| 293 | 数据平台 | toast | 1 | `数据平台正在后台处理上一个任务，稍后再试` | 已覆盖 | commands_datahub.py |
| 294 | 数据平台 | toast | 1 | `数据源已登记：{v1}（{v2}）` | 已覆盖 | commands_datahub.py |
| 295 | 文件浏览 | toast | 1 | `数据目录：{v1}（{v2}）` | 已覆盖 | commands_explorer.py |
| 296 | 编辑器 | toast | 1 | `文件不存在或还没保存，无法在外部编辑器打开` | 已覆盖 | commands_editor.py |
| 297 | 文件导入导出 | toast | 1 | `文件不存在：{v1}` | 已覆盖 | commands_export.py |
| 298 | 编辑器 | toast | 1 | `新建失败` | 已覆盖 | commands_editor.py |
| 299 | 账户/切换 | toast | 1 | `期货请切换到「快期模拟」/「TqAccount」/「CTP 交易」` | 已覆盖 | commands_account.py |
| 300 | 编辑器 | toast | 1 | `未找到 VS Code 命令行（code），已用系统默认程序打开；想用 VS Code 请安装 Shell Command: Install "code" command in PATH` | 已覆盖 | commands_editor.py |
| 301 | 数据平台 | toast | 1 | `未找到品种：{v1}` | 已覆盖 | commands_datahub.py |
| 302 | 平台运维 | toast | 1 | `未知外部信号动作：{v1}` | 已覆盖 | commands_ops.py |
| 303 | 指标库 | toast | 1 | `未知指标 {v1}` | 已覆盖 | commands_indicator.py |
| 304 | 本地图表 | toast | 1 | `未连接 {v1} 的行情数据源，无法加载静态数据` | 已覆盖 | commands_local.py |
| 305 | TradingView 指标 | toast | 1 | `未连接股票 / 期货行情，无法在线加载数据` | 已覆盖 | commands_tv.py |
| 306 | 开发者工具 | toast | 1 | `本地 K 线已切换为：{v1}` | 已覆盖 | commands_dev.py |
| 307 | 账户/切换 | toast | 1 | `本地图表只用「本地模拟账户」，不受实盘 / 快期模拟切换影响` | 已覆盖 | commands_account.py |
| 308 | 编辑器 | alert | 1 | `本地图表没有数据` | 已覆盖 | commands_editor.py |
| 309 | 图表/指标 | toast | 1 | `本地图表没有数据，无法叠加研究图层` | 已覆盖 | commands_chart.py |
| 310 | 本地图表 | toast | 1 | `本地布局需要 symbols 列表` | 已覆盖 | commands_local.py |
| 311 | 数据平台 | toast | 1 | `本地数据 {v1} → {v2}` | 已覆盖 | commands_datahub.py |
| 312 | 编辑器 | alert | 1 | `本地数据：{v1}` | 已覆盖 | commands_editor.py |
| 313 | commands_ui.py | toast | 1 | `条件单已触发` | 已覆盖 | commands_ui.py |
| 314 | 行情报价 | toast | 1 | `查询合约超时（tqsdk 30 秒）→ 再点一次「刷新」，或直接打开图表` | 已覆盖 | commands_quote.py |
| 315 | 编辑器 | toast | 1 | `检查点不存在或已清理` | 已覆盖 | commands_editor.py |
| 316 | PI 助手 | toast | 1 | `模型配置格式不对` | 已覆盖 | commands_pi.py |
| 317 | 告警/预警 | toast | 1 | `止损价不合法：{v1}参考价 {v2}` | 已覆盖 | commands_alert.py |
| 318 | 告警/预警 | toast | 1 | `止盈价不合法：{v1}参考价 {v2}` | 已覆盖 | commands_alert.py |
| 319 | 行情报价 | rows_loading | 1 | `正在加载 {v1} 合约…` | 已覆盖 | commands_quote.py |
| 320 | commands_settings.py | toast | 1 | `正在增量更新合约索引…` | 已覆盖 | commands_settings.py |
| 321 | 图表/指标 | status | 1 | `正在手动重连天勤行情…` | 已覆盖 | commands_chart.py |
| 322 | 登录/行情源切换 | login | 1 | `正在检测 {v1}:{v2} …` | 已覆盖 | commands_login.py |
| 323 | 登录/行情源切换 | login | 1 | `正在测试 CTP 行情…` | 已覆盖 | commands_login.py |
| 324 | 登录/行情源切换 | login | 1 | `正在测试 XTP 交易登录…` | 已覆盖 | commands_login.py |
| 325 | 登录/行情源切换 | login | 1 | `正在测试币安…` | 已覆盖 | commands_login.py |
| 326 | 登录/行情源切换 | login | 1 | `正在登录天勤…（首次连接要 3~10 秒）` | 已覆盖 | commands_login.py |
| 327 | 行情报价 | status | 1 | `正在等待自动重连；也可在「登录」面板手动重新连接` | 已覆盖 | commands_quote.py |
| 328 | 登录/行情源切换 | login | 1 | `正在连接 CTP 行情…` | 已覆盖 | commands_login.py |
| 329 | 登录/行情源切换 | login | 1 | `正在连接 FutuOpenD {v1}:{v2}（交易：{v3}，市场：{v4}）…` | 已覆盖 | commands_login.py |
| 330 | 登录/行情源切换 | login | 1 | `正在连接 XTP 交易…` | 已覆盖 | commands_login.py |
| 331 | 登录/行情源切换 | login | 1 | `正在连接加密行情（{v1}）…` | 已覆盖 | commands_login.py |
| 332 | 登录/行情源切换 | status | 1 | `正在连接天勤行情…` | 已覆盖 | commands_login.py |
| 333 | 登录/行情源切换 | login | 1 | `正在连接，请稍候…` | 已覆盖 | commands_login.py |
| 334 | 登录/行情源切换 | status | 1 | `正在重新连接天勤行情…` | 已覆盖 | commands_login.py |
| 335 | 图表/指标 | status | 1 | `正在重试` | 已覆盖 | commands_chart.py |
| 336 | 图表/指标 | toast | 1 | `比较商品不能选择当前图表合约自身` | 已覆盖 | commands_chart.py |
| 337 | 图表/指标 | toast | 1 | `比较商品加载失败：{v1}` | 已覆盖 | commands_chart.py |
| 338 | 文件浏览 | toast | 1 | `没找到 {v1}` | 已覆盖 | commands_explorer.py |
| 339 | 布局/工作区 | toast | 1 | `没找到布局（{v1}）` | 已覆盖 | commands_layout.py |
| 340 | 账户/切换 | toast | 1 | `没有「{v1}」账户，无法切换（请在登录里勾选对应账户后重连）` | 已覆盖 | commands_account.py |
| 341 | PI 助手 | toast | 1 | `没有可恢复的压缩前快照` | 已覆盖 | commands_pi.py |
| 342 | 其它命令 | toast | 1 | `没有可撤的挂单` | 已覆盖 | commands_misc.py |
| 343 | PI 助手 | toast | 1 | `没有可撤销的文件修改` | 已覆盖 | commands_pi.py |
| 344 | 登录/行情源切换 | login | 1 | `没有可用的交易所（MINIBT_DESK_CRYPTO 为空？）` | 已覆盖 | commands_login.py |
| 345 | 账户/切换 | toast | 1 | `没有实盘账户：请在登录里勾选「实盘」并填期货公司 / 资金账号` | 已覆盖 | commands_account.py |
| 346 | commands_replay.py | toast | 1 | `没有未成交的挂单` | 已覆盖 | commands_replay.py |
| 347 | 图表/指标 | toast | 1 | `没有逐笔数据` | 已覆盖 | commands_chart.py |
| 348 | 平台运维 | toast | 1 | `测试告警已发送` | 已覆盖 | commands_ops.py |
| 349 | 平台运维 | toast | 1 | `测试告警部分失败（看明细）` | 已覆盖 | commands_ops.py |
| 350 | PI 助手 | toast | 1 | `浮窗不可用：{v1}` | 已覆盖 | commands_pi.py |
| 351 | 平台运维 | toast | 1 | `添加任务失败：{v1}` | 已覆盖 | commands_ops.py |
| 352 | TradingView 指标 | toast | 1 | `添加分组失败` | 已覆盖 | commands_tv.py |
| 353 | 本地图表 | toast | 1 | `添加文件夹失败：{v1}` | 已覆盖 | commands_local.py |
| 354 | 行情报价 | toast | 1 | `热力图异动：{v1}` | 已覆盖 | commands_quote.py |
| 355 | 平台运维 | toast | 1 | `版本快照失败：{v1}` | 已覆盖 | commands_ops.py |
| 356 | PI 助手 | toast | 1 | `独立浮窗只在桌面版可用（当前没有 Qt 窗口）` | 已覆盖 | commands_pi.py |
| 357 | TradingView 指标 | toast | 1 | `生成指标脚本失败` | 已覆盖 | commands_tv.py |
| 358 | 编辑器 | toast | 1 | `生成配置失败` | 已覆盖 | commands_editor.py |
| 359 | 平台运维 | toast | 1 | `用模板新建失败：{v1}` | 已覆盖 | commands_ops.py |
| 360 | commands_drawings.py | toast | 1 | `画线主文件损坏，已从备份自动恢复（请检查是否有少量丢失）` | 已覆盖 | commands_drawings.py |
| 361 | 告警/预警 | toast | 1 | `画线预警缺少 drawing_id` | 已覆盖 | commands_alert.py |
| 362 | 数据平台 | toast | 1 | `登记数据来源失败：{v1}` | 已覆盖 | commands_datahub.py |
| 363 | 数据平台 | toast | 1 | `登记数据源失败：{v1}` | 已覆盖 | commands_datahub.py |
| 364 | 本地图表 | toast | 1 | `目录不合法：找不到通达信数据` | 已覆盖 | commands_local.py |
| 365 | 文件浏览 | toast | 1 | `目录不存在：{v1}` | 已覆盖 | commands_explorer.py |
| 366 | 策略实验室任务 | toast | 1 | `研究任务已开始` | 已覆盖 | commands_lab.py |
| 367 | 图表/指标 | toast | 1 | `研究图层快照无法恢复（{v1}）：{v2}` | 已覆盖 | commands_chart.py |
| 368 | 策略实验室任务 | toast | 1 | `研究平台不可用` | 已覆盖 | commands_lab.py |
| 369 | commands_tick.py | status | 1 | `离线 · 本地数据（未连接行情）` | 已覆盖 | commands_tick.py |
| 370 | 策略保存/回测/优化 | toast | 1 | `策略 {v1} 已固定合约（{v2}），无法切换到其它合约` | 已覆盖 | commands_strategy.py |
| 371 | 策略保存/回测/优化 | alert | 1 | `策略 {v1} 计算超过 {v2} 秒，已强制解除忙状态；行情 / 风控已恢复。该策略已暂停自动运行，修好后重新「加到图表」即可。` | 已覆盖 | commands_strategy.py |
| 372 | 策略保存/回测/优化 | alert | 1 | `策略 {v1} 运行出错` | 已覆盖 | commands_strategy.py |
| 373 | 图表/指标 | alert | 1 | `策略以固定周期的 K 线计算指标；换周期后取不到该合约对应周期的数据。` | 已覆盖 | commands_chart.py |
| 374 | 策略保存/回测/优化 | alert | 1 | `策略初始化失败：某组 K 线是 None（`klines1..klinesN` 或用 `get_kline(合约)` 取到的那组）` | 已覆盖 | commands_strategy.py |
| 375 | 编辑器 | alert | 1 | `策略合约不在本地数据里` | 已覆盖 | commands_editor.py |
| 376 | 策略保存/回测/优化 | alert | 1 | `策略合约与图表合约对不上` | 已覆盖 | commands_strategy.py |
| 377 | 下单/撤单/交易 | toast | 1 | `策略回放中不可手动下单（指标 / K线 回放可以）` | 已覆盖 | commands_trade.py |
| 378 | 策略实验室任务 | toast | 1 | `策略实验室：{v1}` | 已覆盖 | commands_lab.py |
| 379 | commands_drawings.py | toast | 1 | `策略已保存：{v1}` | 已覆盖 | commands_drawings.py |
| 380 | 策略保存/回测/优化 | alert | 1 | `策略缺少K线数据（数据不够）` | 已覆盖 | commands_strategy.py |
| 381 | 策略保存/回测/优化 | alert | 1 | `策略要用 {v1} 组 K 线（用到了 {v2}），但当前图表只加载了 {v3} 个合约：{v4}` | 已覆盖 | commands_strategy.py |
| 382 | 策略保存/回测/优化 | alert | 1 | `策略计算超时` | 已覆盖 | commands_strategy.py |
| 383 | 策略保存/回测/优化 | toast | 1 | `策略计算超时（>{v1}s），已恢复行情 / 风控` | 已覆盖 | commands_strategy.py |
| 384 | 策略保存/回测/优化 | alert | 1 | `策略里写的合约「{v1}」跟图表加载的合约「{v2}」对不上 —— 这几个名字在本地数据里不存在` | 已覆盖 | commands_strategy.py |
| 385 | commands_settings.py | toast | 1 | `策略需要 {v1} 个图表，不能切到 {v2}x{v3} 布局` | 已覆盖 | commands_settings.py |
| 386 | commands_screener.py | toast | 1 | `筛选器失败：{v1}` | 已覆盖 | commands_screener.py |
| 387 | commands_screener.py | toast | 1 | `筛选器：{v1}` | 已覆盖 | commands_screener.py |
| 388 | 文件浏览 | toast | 1 | `系统目录创建失败` | 已覆盖 | commands_explorer.py |
| 389 | 数据平台 | toast | 1 | `绑定本地数据失败：{v1}` | 已覆盖 | commands_datahub.py |
| 390 | 模拟盘/交易 | toast | 1 | `缺少委托号` | 已覆盖 | trading.py |
| 391 | 登录/行情源切换 | login | 1 | `网关可用：{v1}:{v2} → 可以点「连接」✓` | 已覆盖 | commands_login.py |
| 392 | 开发者工具 | toast | 1 | `股票 K 线已切换为：{v1}` | 已覆盖 | commands_dev.py |
| 393 | 行情报价 | toast | 1 | `股票清单为空：{v1}` | 已覆盖 | commands_quote.py |
| 394 | 登录/行情源切换 | login | 1 | `股票行情已经连上了（无需重复连接）` | 已覆盖 | commands_login.py |
| 395 | 图表/指标 | toast | 1 | `股票行情已连接，无需重复连接` | 已覆盖 | commands_chart.py |
| 396 | 开发者工具 | toast | 1 | `股票行情未连接：复权设置已保存，连接后生效` | 已覆盖 | commands_dev.py |
| 397 | 账户/切换 | toast | 1 | `股票请切换到「富途模拟」或「XTP 交易」` | 已覆盖 | commands_account.py |
| 398 | 登录/行情源切换 | toast | 1 | `股票连接断开（FutuOpenD 已关闭）` | 已覆盖 | commands_login.py |
| 399 | 下单/撤单/交易 | toast | 1 | `自动下单需要二次确认：请确认交易计划后再提交` | 已覆盖 | commands_trade.py |
| 400 | 图表/指标 | alert | 1 | `行情不可用` | 已覆盖 | commands_chart.py |
| 401 | 数据平台 | toast | 1 | `行情库：{v1} 个文件` | 已覆盖 | commands_datahub.py |
| 402 | commands_sim.py | toast | 1 | `行情录制启动失败：{v1}` | 已覆盖 | commands_sim.py |
| 403 | commands_sim.py | toast | 1 | `行情录制已停止` | 已覆盖 | commands_sim.py |
| 404 | commands_sim.py | toast | 1 | `行情录制已开始` | 已覆盖 | commands_sim.py |
| 405 | 行情报价 | status | 1 | `行情源长时间没有新数据（可能网络断开），稍后自动重连…` | 已覆盖 | commands_quote.py |
| 406 | 数据平台 | toast | 1 | `解析品种失败：{v1}` | 已覆盖 | commands_datahub.py |
| 407 | 平台运维 | toast | 1 | `订阅未启动：请先填写订阅 URL` | 已覆盖 | commands_ops.py |
| 408 | 数据平台 | toast | 1 | `设置市场配置失败：{v1}` | 已覆盖 | commands_datahub.py |
| 409 | TradingView 指标 | toast | 1 | `评论失败` | 已覆盖 | commands_tv.py |
| 410 | 开发者工具 | toast | 1 | `诊断包导出失败：{v1}` | 已覆盖 | commands_dev.py |
| 411 | 开发者工具 | toast | 1 | `诊断包已导出` | 已覆盖 | commands_dev.py |
| 412 | 开发者工具 | toast | 1 | `该本地数据没有除权因子：CSV 需含 adj_factor 列 或同名 .adjust.json` | 已覆盖 | commands_dev.py |
| 413 | 编辑器 | alert | 1 | `请先用「布局」切成对应格数，并在每格加载策略需要的本地 CSV，再加策略。` | 已覆盖 | commands_editor.py |
| 414 | 图表/指标 | toast | 1 | `请在「登录」面板重新连接 {v1} 行情源` | 已覆盖 | commands_chart.py |
| 415 | 数据平台 | toast | 1 | `读取品种主数据失败：{v1}` | 已覆盖 | commands_datahub.py |
| 416 | 开发者工具 | toast | 1 | `调试启动失败：{v1}` | 已覆盖 | commands_dev.py |
| 417 | 开发者工具 | toast | 1 | `调试：文件不存在（先保存 ✓）` | 已覆盖 | commands_dev.py |
| 418 | 登录/行情源切换 | toast | 1 | `账户已切换：{v1}` | 已覆盖 | commands_login.py |
| 419 | 开发者工具 | toast | 1 | `还有未保存的改动 → 先 Ctrl+S 保存，再点「调试」` | 已覆盖 | commands_dev.py |
| 420 | 文件导入导出 | toast | 1 | `还没有导出过文件` | 已覆盖 | commands_export.py |
| 421 | PI 助手 | toast | 1 | `这个会话不存在（可能已被删除）` | 已覆盖 | commands_pi.py |
| 422 | PI 助手 | toast | 1 | `这个供应商没有回窗口信息 —— 可在「模型 → 高级」里手填` | 已覆盖 | commands_pi.py |
| 423 | TradingView 指标 | toast | 1 | `这个指标没有可查看的源码文件` | 已覆盖 | commands_tv.py |
| 424 | 本地图表 | toast | 1 | `这个文件里没有 Strategy 类（只读叠加只认策略） —— 普通指标请用「加到图表」` | 已覆盖 | commands_local.py |
| 425 | 策略保存/回测/优化 | alert | 1 | `这个策略没有 `op_config`，无法做参数优化 → 在策略类里加一行 `op_config = dict(...)` 再试` | 已覆盖 | commands_strategy.py |
| 426 | 登录/行情源切换 | login | 1 | `连不上 {v1}:{v2}（{v3}）（请先启动并登录 FutuOpenD）` | 已覆盖 | commands_login.py |
| 427 | 登录/行情源切换 | alert | 1 | `连接失败` | 已覆盖 | commands_login.py |
| 428 | 图表/指标 | toast | 1 | `逐笔 CSV 导入失败：{v1}` | 已覆盖 | commands_chart.py |
| 429 | 图表/指标 | toast | 1 | `逐笔 CSV 读取失败：{v1}` | 已覆盖 | commands_chart.py |
| 430 | 图表/指标 | toast | 1 | `逐笔录制已停止` | 已覆盖 | commands_chart.py |
| 431 | 图表/指标 | toast | 1 | `逐笔录制已开始` | 已覆盖 | commands_chart.py |
| 432 | 本地图表 | toast | 1 | `通达信查询失败：{v1}` | 已覆盖 | commands_local.py |
| 433 | commands_ui.py | toast | 1 | `重启指标进程失败` | 已覆盖 | commands_ui.py |
| 434 | 登录/行情源切换 | status | 1 | `重新打开并登录 FutuOpenD 后，在「登录 → 股票」点「连接」` | 已覆盖 | commands_login.py |
| 435 | TradingView 指标 | toast | 1 | `重载卡片图表失败` | 已覆盖 | commands_tv.py |
| 436 | 数据平台 | toast | 1 | `需要 id / 合约 / 别名 / 本地名 之一` | 已覆盖 | commands_datahub.py |
| 437 | 数据平台 | toast | 1 | `需要 name 与 source` | 已覆盖 | commands_datahub.py |
| 438 | 数据平台 | toast | 1 | `需要 source` | 已覆盖 | commands_datahub.py |
| 439 | 数据平台 | toast | 1 | `需要旧品种与新品种` | 已覆盖 | commands_datahub.py |
| 440 | 数据平台 | toast | 1 | `需要本地 CSV 名` | 已覆盖 | commands_datahub.py |
| 441 | 数据平台 | toast | 1 | `需要查询内容` | 已覆盖 | commands_datahub.py |
| 442 | 告警/预警 | toast | 1 | `预警价格不合法` | 已覆盖 | commands_alert.py |
