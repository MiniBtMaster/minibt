# VS Code 扩展：minibt-charts

> 本页为 minibt-charts 0.3.12 的中文更新说明。

## minibt-charts 0.3.12：把 desk 和 PI 助手开进 VS Code

0.3.12 在 0.3.11 的「看盘终端」之上补齐了**AI 那一半**（保持轻量）：

- **PI 助手面板**：左栏会话列表（只列 desk 的会话）+ 右栏对话，思考折叠 /
  工具卡 / 结论 markdown / 用量条 / 圆点导航；附件、`@引用`、模型 / 强度 /
  权限 / 压缩都在输入区；会话、目录、选项与 **desk 双向同步**；
- **技术面面板**：CSV / LocalDatas / desk 当前合约 → TA 汇总 + 信号；
- **MCP**：一键生成 `.vscode/mcp.json` + 自检（Copilot 可直接用 75 个 `desk_*` 工具）；
- **反向通道**：`desk_vscode{state|open|read|insert|run}`（AI 读写 VS Code 里的文件）；
- **CSV → desk 本地图表**：资源管理器右键 `.csv` 直接打开。

「打开 MiniBT 看盘终端」本身（0.3.11 引入）不变：扩展会启动
`python -m minibt desk --browser --json`，等待本地服务 `/healthz` 就绪后把
desk 页面嵌进编辑器页签。它和「在编辑器页运行策略图表」使用同一套
子进程 + 本地服务 + iframe 机制，不需要把 PyQt 窗口塞进 VS Code。

- **入口**：编辑器标题栏 🕯 图标 / 命令面板 / 状态栏「MiniBT 看盘」/ `Ctrl+Alt+D`；
- **启动体检**：有天勤账号 + 密码 → 期货 + 股票；没有天勤但 FutuOpenD 通 →
  只连股票；都没有 → 弹窗选择【输入天勤账号】【只连 Futu 股票】【进入离线演示】；
- **密码安全**：优先使用 VS Code `SecretStorage`，其次 `MINIBT_TQ_PASSWORD`，
  最后才是 `settings.json`；传给子进程走环境变量，不出现在命令行 / `ps` 里；
- **配置项**：`minibt.desk.account` / `password` / `futuHost` / `futuPort` /
  `stocks` / `offline` / `theme` / `autoStart` / `port`，全部有默认值；
- **状态栏**：点「MiniBT 看盘」可启动 / 停止常驻 desk；
- **修复**：浏览器壳 SSE 订阅、`/desk.js` 静态资源 404、VS Code 内不再弹系统浏览器、
  本地开发优先使用工作区里的 minibt 源码。

> ⚠️ **纯 pylightcharts 原生窗口无法嵌入 VS Code** —— 它是 PyQt6 + WebView2 的
> 独立操作系统窗口。扩展用的是**同一个渲染器**的网页版，图形完全一致；
> 需要原生窗口时照旧直接运行策略即可。

详见 [图表引擎与九种运行模式](https://www.minibt.cn/minibt_basic/1.29minibt_chart_modes/)
的「九、在 VS Code 里看图表」一节。
