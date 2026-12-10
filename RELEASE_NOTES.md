# minibt 1.4.0 发布说明

**发布版本**：`1.4.0`
**发布日期**：2026-12-10
**Python**：>= 3.12, < 3.14（3.12 / 3.13 各一份 wheel；3.14 待上游依赖）
**许可证**：MIT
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
python scripts/check_dist_fresh.py dist/minibt-1.4.0.tar.gz
```

## 已知边界

- `signal_backtest` / `bt_from_signals` 必须有编译好的扩展（没有时抛可读 `RuntimeError`）；
- 6 个 Rust 指标库与 `alpha` 是可选依赖，没装时对应门面在 desk 里自动隐藏；
- **Python 3.14 暂不提供 wheel**：`pandas-ta` 锁 `numba==0.61.2`（该版无 cp314 轮子）、
  `kand` / `tulip-rs` / `vector-ta` / `tulipy` 也无 cp314 轮子 → 等上游就绪后补发。
  （代码层已适配：cp314 可编译、`import minibt` 正常 ✓）
