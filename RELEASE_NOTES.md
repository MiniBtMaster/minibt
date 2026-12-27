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
