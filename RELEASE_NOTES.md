# minibt 1.4.2 发布说明

**发布版本**：`1.4.2`
**发布日期**：2026-12-30
**Python**：>= 3.12, < 3.14（3.12 / 3.13 各一份 wheel；3.14 待上游依赖）
**许可证**：Apache-2.0（历史 MIT 许可声明见 `NOTICE`）
**依赖**：`pylightcharts>=0.2.6`（`desk.js?v=afee3ef8`）

## 一句话

1.4.2 修复个人蜡烛型指标副图空白 / OHLC 图例全 `--`、蜡烛副图反复重建、
切换本地数据卡死，以及关窗时全球行情后台线程因 stdout 关闭打印 Traceback 的问题。

## 主要内容

- **蜡烛指标 OHLC 修复**：WS 二进制帧新增 `candles` 五元组形状，修复 `[time, [o,h,l,c]]`
  被压成 `[time, null]`；蜡烛时间轴参与休市缺口压缩；图例按 open / high / low / close
  显示并随十字线更新。
- **副图稳定性**：蜡烛副图按 pane 保留，不再每拍删除重排；序列缓存失效自动重建，
  修复 CCI / MACD 等副图显示异常。
- **本地数据切换**：指标重算移到后台线程，K 线先下发；切换数据集后水印同步刷新。
- **对象 / 数据侧栏策略对象**：本地 / 实时图表右侧栏在指标后列出当前图表
  的策略（含只读叠加），带新K线next / 运行next / 删除三按钮；与策略管理
  弹窗双向联动，任何一边操作另一边同步刷新。
- **策略管理弹窗**：编辑器「策略管理」先等待布局包加载再取真实
  `StrategyManager`，修复点开时右下角提示「策略管理模块加载失败」。
- **本地图表切换恢复十字线慢**：PI 纯布局设置（`pi_side_width` / `pi_input_ratio`
  / `pi_input_height` / 上次会话·文件）只落盘不回推整份 `settings`；前端相同
  `settings` 补丁跳过对所有图表页重画。
- **工作区 / 布局关闭保存**：有保存工作区时不再自动加载样本 CSV 抢占
  `local:1`；本地图表按保存页签 id 各自恢复（同 CSV 多开不合并指标），关闭时
  分别保存页签 / 指标；绑定布局关闭时静默覆盖，layoutSave 去掉大数组避免
  关窗超时；指标增量更新兜住 `Cannot update oldest data`。
- **VP 成交量分布**：修复添加 VP 后整图 K 线/指标消失（锚定序列未走压缩时间轴
  且删除不清理）；自绘层改为画线工具风格固定在 Y 轴左侧、水平镜像、涨跌双色、
  POC/VAH/VAL 文本与鼠标跟随，并按指标 `params.price_bars` 还原档区。
- **完整指标库首次加载**：worker 主线程预热 scipy.linalg / numba / pandas_ta；
  指标目录缓存兼容 patch 版本升级；实时计算任务去重并确保异常时也收尾。
- **后台线程退出安全**：行情源后台日志在 stdout 已关闭时静默兜底，不再抛
  `ValueError: I/O operation on closed file`。
- **新 K 线常用指标消失 / MACD `Value is null`**：内置 6 个常用指标
  （`MA / EMA / BOLL / MACD / KDJ / RSI`）在新 K 线 / 窗口滑动首拍改为完整重算 +
  `_push_indicator` 统一差分；滑动窗口使用 `dropBefore` 裁掉旧点并重建序列，数组不再
  增长；压缩时间轴 `_mapRows()` 对越界夹边产生的重复虚拟时间去重，修复策略帧窗口错位
  时生产版 LWC 折线渲染 `Value is null`。
- **策略删除 → 编辑 → 重新加到图表报 `TargetPosTask` 已结束**：`StrategyRunner.dispose()`
  取消旧任务后清理共享 `TqObjs.TargetPosTask` 并标记已取消；新增
  `ensure_target_pos_task()`（已结束 / 等待天勤回收旧实例时返回 `None`，下一拍重建），
  实盘 `buy/sell/set_target_size` 与 `live_tools` 统一走它。
- **带策略 + 指标页面合并推送**：策略刷新与指标刷新同拍合并为一条补丁（每页每拍
  最多 1 条主指标补丁），同合约多页 `chart:X~2` 的策略线 / MACD 互不串页；多格尾增量
  缓存改为复制替换，不再原地修改共享 rows。
- **前端指标异常隔离与可观测**：`apply()` / `applyLast()` / `_replaceSeriesData()` 逐条
  隔离，单条坏序列不影响其它指标；错误写入图例错误徽标 + 诊断包失败记录。
- **前端包体继续拆包**：键盘精灵独立 `desk-chart-sprite.js`（2.5KB），PI 模型 / 技能
  对话框独立 `desk-editor-pi-dialogs.js`（7.6KB）；`desk-chart-dialogs.js` 25.6KB / 30KB，
  `desk-editor-panel.js` 84.2KB / 100KB；全部路由预算无 WARN，chunk manifest 56 个一致。

## 兼容与升级

- `pip install -U pylightcharts==0.2.6`
- `pip install -U minibt==1.4.2`
- 旧版 `pylightcharts<0.2.6` 不包含蜡烛 WS 二进制帧解码 / 置灰副图修复，请同步升级。

---

# minibt 1.4.1 发布说明

**发布版本**：`1.4.1`
**发布日期**：2026-12-27
**Python**：>= 3.12, < 3.14（3.12 / 3.13 各一份 wheel；3.14 待上游依赖）
**许可证**：Apache-2.0（历史 MIT 许可声明见 `NOTICE`）
**依赖**：`pylightcharts>=0.2.5`（`desk.js?v=062d280a`）

## 一句话

1.4.1 是 **行情源稳定性 / 数据质量 / AI 安全边界 / 全球化体验** 补丁版：
Python 公共 API 零破坏；配套前端 `pylightcharts 0.2.5` 拆分图表低频对话框、
补齐行情源状态面板 / 登录联动 / 诊断包入口 / PI 危险操作确认卡。

## 主要内容

- **行情源健康状态机**：统一 `FeedHealthManager`（状态 / 历史 / 最近错误 /
  capped backoff 5/10/20/40s，最多 4 次、最长 300s；自动重试暂停 / 强制刷新）、
  修复网络断开 30s 卡顿；主线程 `api_locked` non-blocking guard。
- **停止加载 + 行情源 UI**：状态条支持停止加载并保留已有 K 线、状态条 Sources 菜单、
  右侧行情源状态面板、登录框来源错误与每秒倒计时；恢复后补偿刷新 K 线 / 盘口并
  持久化断线事件到 `~/.minibt/desk_feed_events.jsonl`。
- **数据质量 / 来源**：合成样例 / 本地 / 实时 / 延迟 / 历史标识、缺口与末根过旧 /
  完整性检测；右侧品种卡 / 行情源面板 / 回测与分享报告统一展示。
- **PI / MCP 安全边界**：危险工具（下单 / 撤单 / 平仓 / 改账户 / 策略实盘 /
  回放交易 / 删除文件 / 包安装卸载）默认确认；PI 内置 Agent 弹确认卡
  （拒绝 / 超时 / 停止不执行），审计增加风险类别与确认结果；`desk_cmd` 封堵
  交易命令与安全开关；本机桥 Host / Origin / 请求体 1MB 限制 / `bridge.json` 0600。
- **诊断包增强**：数据质量、依赖版本、性能摘要、脱敏 MCP / AI 配置、断线事件、
  可读 `summary.txt`；日志与字符串密钥脱敏；日志页新增「导出诊断包」，
  toast 支持打开文件 / 文件夹。
- **全球化与本地准备**：English UI（DOM i18n 层）、首次进入 3 步任务卡、
  自包含分享报告 HTML、插件 / 适配器模板与校验、Docker / headless docs、
  Benchmark / 对比页 / `llms.txt` / 5 分钟教程、首次引导与本地发布信任材料。
- **前端包体**：预警 / 指标选择器 / 模板 / 商品搜索拆到按需 chunk
  `desk-chart-dialogs.js`，`desk-chart-core.js` 约 627KB（预算 680KB）。
- **测试治理**：`tests/test_test_baseline_governance.py` + `scripts/classify_tests.py`
  失败分类 / new-resolved / `--accept-new`；定时 CI baseline 分类任务。

### 桌面端体验与稳定性补充（2026-12-27）

- **图表交互**：时区切换、休市缺口压缩、实时指标/信号不再越过最后一根 K 线、比较商品与主图指标标签同步、分隔条拖动改为 rAF 合帧并移除 `setPointerCapture`，修复图表 ↔ 侧栏拖动闪退。
- **行情与图表状态**：行情断开暂停/重连、断线提醒与重连按钮完整英译、信息提醒自动隐藏（默认 10 秒）、行情报价页 i18n、全球市场隐藏交易所行、热力图范围默认 All。
- **PI 助手与侧栏**：右侧栏 PI 会话页与图标入口、图表编辑器禁用 PI 能力（保留完整 PI 实现）、PI 发送按钮/状态文案完整英译、PI 面板宽度上限 60%。
- **发布资料**：7 种语言 README（English 默认，简体中文/繁體中文/日本語/한국어/Español/Русский）、中文使用指南 `docs/zh/`、Logo 与 8 图轮播 `desk-slideshow.gif/.mp4`、Apache-2.0 `LICENSE` + `NOTICE`。

## 兼容与升级

- `pip install -U pylightcharts==0.2.5`
- `pip install -U minibt==1.4.1`
- 旧版 `pylightcharts<0.2.5` 不包含新 dialog chunk / 安全确认 / 诊断入口，请同步升级。
- Windows x64 桌面绿色版（`MiniBtDeskFull-1.4.1.7z`）与本次发布同步准备；外部发布步骤见 `docs/RELEASE_CHECKLIST.md` / `RELEASING.md`。
  （壳 + 在线安装器路线留待后续版本。）

---

# minibt 1.4.0 发布说明

**发布版本**：`1.4.0`
**发布日期**：2026-12-10
**Python**：>= 3.12, < 3.14（3.12 / 3.13 各一份 wheel；3.14 待上游依赖）
**许可证**：MIT（1.4.1 起切换为 Apache-2.0；历史声明见 `NOTICE`）
**依赖**：`pylightcharts>=0.2.4`（`desk.js?v=95328d00`；多账户下单按「页 + 格」）

## 一句话

1.4.0 正式版合并原 1.4.1 / 1.4.2 两轮未发布内容：新增 **minibt.lab 研究流水线**
（因子 / walk-forward / 参数扫描 / 台账 / 门槛）、desk 策略实验室 / 因子 / 组合 /
工作流 / RL、多周期图表与回放；同时把 MCP 与下单链路对齐 desk 新功能 ——
同合约多页开得出来、关得掉；下单 / 平仓 / 撤单 / 买卖盘按「页 + 格」取当前账户。
**Python 公共 API 零破坏**。

## 修了什么 / 新增了什么

- **图表右键 AI 分析**：技术面 / 多周期 / 多指标 / 配对 / 基本面 / 建议 / 综合；
  自动读取布局全部合约和已加载指标。
- **指标多实例**：同参数也允许重复添加；设置页应用只更新当前实例。
- **键盘精灵**：PandasTA 等分组可搜索；选择后立即关闭。
- **播放条 / 菜单 / PI 页面**：跑马灯连续滚动、三级菜单定位、窗口最大化重排。
- **MCP**：新增 `desk_chart_context` / `desk_analysis_pack`；工具总数 77。
- **同合约多页时下单用错账户**：新增 `Desk.trade_scope()`（`account` → `page#cell`
  → `page` → `symbol`），`place_order` / 买卖盘 / 持仓右键（平·反·全）/ 委托右键（撤）
  全部按此作用域执行；前端下单与右键带上 `page`(+`cell`) ✓
- **MCP 工具与功能脱节**：`desk_open_chart{new:true}`、`desk_close_chart{page}`
  （以前界面图表不关）、新增 `desk_local_account`、`desk_status` 补多页详情；
  4 个下单工具都支持 `page` / `cell` ✓
- 前端 `close_tab` 支持 `page`（多页关不掉）✓

## 产物

| 文件 | 说明 |
| --- | --- |
| `minibt-1.4.0.tar.gz` | sdist（含 Cython 源码，可自行编 3.12 / 3.13）|
| `minibt-1.4.0-cp312-cp312-win_amd64.whl` | Windows / CPython 3.12 |
| `minibt-1.4.0-cp313-cp313-win_amd64.whl` | Windows / CPython 3.13 |
| `SHA256SUMS.txt` | 上面每个产物的 SHA256 |

```bash
python -m twine check dist/*.whl dist/*.tar.gz
python scripts/check_dist_fresh.py minibt/dist/minibt-1.4.0.tar.gz --root minibt
```

## 已知边界

- `signal_backtest` / `bt_from_signals` 必须有编译好的扩展（没有时抛可读 `RuntimeError`）；
- 6 个 Rust 指标库与 `alpha` 是可选依赖，没装时对应门面在 desk 里自动隐藏；
- **Python 3.14 暂不提供 wheel**：`pandas-ta` 锁 `numba==0.61.2`（该版无 cp314 轮子）、
  `kand` / `tulip-rs` / `vector-ta` / `tulipy` 也无 cp314 轮子 → 等上游就绪后补发。
  （代码层已适配：cp314 可编译、`import minibt` 正常 ✓）
