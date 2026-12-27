# 示例插件 manifest

这里演示 P1 插件契约的最小 manifest（指标 / 数据源 / 模块）：
通过 `PluginManifest.from_dict()` 解析，再用 `PluginRegistry` 完成
`register → disable → enable → uninstall` 生命周期。旧 `manifest.json`
与 `packages.py` / `module_sdk.py` / `BaseFeed` 仍可继续使用。


当前示例覆盖 5 类插件：指标（indicator）、数据源（data）、模块（module）、
策略（strategy）与执行器（executor）。可用 ``minibt plugins --all --json`` 查询索引。
