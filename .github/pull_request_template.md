## 变更说明

<!-- 简要描述改了什么、为什么 -->

## 检查清单

- [ ] 修改了 `jslib/src/`：已重建对应入口并运行 `node scripts/postbuild.mjs`
- [ ] 修改了后端 / 前端逻辑：已补充或更新测试并跑过定向回归
- [ ] 新增 / 修改 Desk 命令：已同步 `tests/command_table_baseline.txt` 与工具矩阵
- [ ] 涉及图表渲染 / 多格布局 / 指标层：已运行真实桌面稳定探针（或说明不适用）
  - `python _ab_shell/run_client_probe_stable.py --runs 3 --min-pass 2 --refresh-baseline`
  - 或说明为何无需复测
- [ ] 发布相关改动：`python scripts/check_perf_baseline.py --quiet` 通过

## 验证记录

<!-- 贴关键测试输出：pytest / vitest / 构建 / 探针结果 -->
