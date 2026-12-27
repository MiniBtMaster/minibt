// 策略实验室页（M3）的接线护栏：
// * 页面四个 Tab 都用 `lab_*` 命令，不在前端重算统计 ✓
// * app.ts 注册了 `new LabPage` / `case 'lab'` / 菜单 / 命令面板入口 ✓
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const page = readFileSync('src/desk/lab-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');

describe('策略实验室页', () => {
    it('六个 Tab 齐全', () => {
        // Tab 按钮由 `LAB_TABS.map` 生成（模板里是 `data-lab-tab="${item.id}"`）✓
        expect(page).toContain('data-lab-tab="${item.id}"');
        for (const tab of ['factor', 'overfit', 'scan', 'walkforward',
                           'portfolio', 'experiments']) {
            expect(page).toContain(`id: '${tab}'`);
            expect(page).toContain(`data-lab-panel="${tab}"`);
        }
        for (const label of ['因子评估', '过拟合检验', '参数扫描',
                             '稳健性（WF）', '组合与执行',
                             '实验与发布']) {
            expect(page).toContain(`label: '${label}'`);
        }
    });

    it('只发 lab_* 命令（统计在后端）', () => {
        for (const cmd of ['lab_columns', 'lab_factor', 'lab_factor_corr',
                           'lab_indicator_catalog', 'lab_indicator_probe',
                           'lab_overfit', 'lab_scan', 'lab_walkforward',
                           'lab_pipeline', 'lab_wizard', 'lab_ledger',
                           'lab_portfolio', 'lab_workflow',
                           'lab_local_data']) {
            expect(page).toContain(`'${cmd}'`);
        }
        // 前端不许自己算 DSR / PBO（只做展示）
        expect(page).not.toContain('deflatedSharpe');
        expect(page).not.toContain('Math.log(');
    });

    it('过拟合表单覆盖 DSR / PBO / bootstrap', () => {
        for (const field of ['of-returns', 'of-trials', 'of-var',
                             'of-trial-path', 'of-perf', 'of-boot']) {
            expect(page).toContain(`data-lab="${field}"`);
        }
        expect(page).toContain('DSR ≥ 0.95');
    });

    it('因子评估：列探针 + IC / 分层 + 相关性', () => {
        for (const field of ['fa-price',
                             'fa-returncol', 'fa-horizons',
                             'fa-threshold', 'fa-factors',
                             'chart-contracts', 'chart-factors',
                             'chart-horizons']) {
            expect(page).toContain(`data-lab="${field}"`);
        }
        expect(page).toContain('ICIR');
        expect(page).toContain('分层收益');
        expect(page).toContain('高相关因子对');
        expect(page).toContain('lab-fc-hint');
        expect(page).toContain('price_name');
        // 因子列选择改成 minibt 指标选择器（IndSeries / IndFrame + Line）✓
        expect(page).toContain('IndicatorPicker');
        expect(page).toContain('data-lab-run="factor-add"');
        expect(page).toContain('lab_indicator_probe');
        expect(page).toContain('chooseFactorLines');
        expect(page).toContain('openIndicatorParams');
        // 选择器底部待添加列表 + 确认批量提交 ✓
        expect(page).toContain('factorPickerExtra');
        expect(page).toContain('renderPendingFactors');
        expect(page).toContain('confirmPendingFactors');
        expect(page).toContain('multi: true');
        // 选合约后用它读价格列（不再有 CSV 输入框）✓
        expect(page).toContain('contractSource');
        expect(page).toContain('sendColumns()');
        expect(page).toContain('（先读取列）');
        expect(page).not.toContain('data-lab="fa-data"');
        expect(page).toContain("'lab_analyze'");
        expect(page).toContain("'lab_summary'");
        expect(page).toContain('lab-summary-chart');
        expect(page).toContain('requestSummary');
        // 切主题要重新生成因子图表（iframe 不会自己读 desk CSS）✓
        expect(page).toContain('sendCharts(true)');
        expect(page).toContain('this.data.charts');
    });

    it('稳健性：两种模式 + 样本外曲线 + 参数稳定性', () => {
        for (const field of ['wf-mode', 'wf-returns', 'wf-file', 'wf-data',
                             'wf-train', 'wf-test', 'wf-step', 'wf-window']) {
            expect(page).toContain(`data-lab="${field}"`);
        }
        expect(page).toContain('sparkline');
        expect(page).toContain('参数稳定性');
        expect(page).toContain('窗口明细');
    });

    it('发布向导：一键检查 + 风险预算', () => {
        for (const field of ['wz-root', 'wz-capital', 'wz-risk',
                             'wz-daily', 'wz-warn']) {
            expect(page).toContain(`data-lab="${field}"`);
        }
        expect(page).toContain('data-wz-check');
        expect(page).toContain('renderWizard');
        expect(page).toContain('一键检查');
        expect(page).toContain('风险预算表');
        expect(page).toContain('可上实盘');
    });

    it('合并因子分析：lab_analyze + 多合约 / 多因子 / 多分组', () => {
        expect(page).toContain("'lab_analyze'");
        expect(page).toContain('data-lab-run="factor"');
        expect(page).toContain('data-lab-run="factor-expression"');
        expect(page).toContain('data-lab-run="charts-regenerate"');
        expect(page).toContain('lab-fa-charts');
        expect(page).toContain('renderAnalysis');
        expect(page).toContain('renderAnalysisCharts');
        expect(page).toContain('lab-chart-grid');
        expect(page).toContain('data-lab="fa-contracts"');
        expect(page).toContain('data-lab="chart-contracts"');
        expect(page).toContain('data-lab="chart-factors"');
        expect(page).toContain('data-lab="chart-horizons"');
        expect(page).toContain("'lab_local_data'");
        expect(page).toContain('SymbolSearch');
        expect(page).toContain('contractExtra');
        expect(page).toContain('confirmContracts');
        // 通达信日线 / 5 分钟 / 1 分钟周期 ✓
        expect(page).toContain('lab_local_tdx');
        expect(page).toContain('requestTdx');
        expect(page).toContain('applyLocalTdx');
        expect(page).toContain('通达信');
    });

    it('组合与执行：因子页合约 + TopkDropout + 归因', () => {
        for (const field of ['pf-contracts', 'pf-factor', 'pf-topk',
                             'pf-bottomk', 'pf-longshort', 'pf-maxweight',
                             'pf-ndrop', 'pf-rebalance', 'pf-open',
                             'pf-close', 'pf-limit', 'pf-periods']) {
            expect(page).toContain(`data-lab="${field}"`);
        }
        expect(page).toContain('renderPortfolio');
        expect(page).toContain('收益归因');
        expect(page).toContain('净收益');
        expect(page).toContain('lab_portfolio');
    });

    it('工作流：配置编辑器 + 运行 + 图表', () => {
        expect(page).toContain('data-lab="wf-config"');
        expect(page).toContain('data-lab="wf-root"');
        expect(page).toContain('data-lab-run="workflow-run"');
        expect(page).toContain('data-lab-run="workflow-sample"');
        expect(page).toContain('workflowTemplate');
        expect(page).toContain('renderWorkflow');
        expect(page).toContain('lab_workflow');
    });

    it('实验与发布合并实验记录 / 发布检查', () => {
        expect(page).toContain('loadExperiments');
        expect(page).toContain('renderExperiments');
        expect(page).toContain('data-lab-run="experiments-refresh"');
        expect(page).toContain('data-lab-run="experiments-check"');
        expect(page).toContain('实验记录');
        expect(page).toContain('发布检查');
        expect(page).toContain('data-lab-run="experiments-compare"');
        expect(page).toContain('data-exp-run');
        expect(page).toContain('实验对比');
    });

    it('策略结果卡汇总下游结论（过拟合 / 扫描 / WF）', () => {
        expect(page).toContain('renderDownstreamSummary');
        expect(page).toContain('data-lab="downstream"');
        expect(page).toContain('下游结论');
        expect(page).toContain('refreshDownstream');
        expect(page).toContain('OOS 夏普');
    });

    it('合约 / 因子参数持久化 + 还原按钮', () => {
        expect(page).toContain('minibt.lab.prefs.v1');
        expect(page).toContain('data-contract-reset');
        expect(page).toContain('data-opt-reset');
        expect(page).toContain('defaultParams');
        expect(page).toContain('>还原</button>');
    });

    it('合约参数 + 策略 Config 生成时生效', () => {
        expect(page).toContain('data-lab-run="contract-settings"');
        expect(page).toContain('openContractSettings');
        expect(page).toContain('lab_contract_info');
        expect(page).toContain('data-lab-run="strategy-config"');
        expect(page).toContain('openStrategyConfig');
        expect(page).toContain('contract_settings');
        expect(page).toContain('strategyConfigOverrides');
    });

    it('策略级额外参数可勾选优化', () => {
        expect(page).toContain('data-lab-run="strategy-optimize-settings"');
        expect(page).toContain('strategyOptimizeRows');
        expect(page).toContain('strategyOptimizeRowsBuild');
        expect(page).toContain('strategyOptimizeParams');
        expect(page).toContain('horizon: spec.horizon');
    });

    it('参数优化设置：勾选 + 区间 / 常量候选值', () => {
        expect(page).toContain('参数优化设置');
        expect(page).toContain('data-lab-run="factor-optimize"');
        expect(page).not.toContain('data-lab-run="optimize-settings"');
        expect(page).toContain('该因子的参数优化设置');
        expect(page).toContain('buildOptimizeRows');
        expect(page).toContain('openOptimizeSettings');
        expect(page).toContain('data-opt-enable');
        expect(page).toContain('data-opt-start');
        expect(page).toContain('data-opt-values');
        expect(page).toContain('param_specs');
        expect(page).toContain('布尔值按常量 True / False');
    });

    it('多目标 / 多参数列落到下游 CSV 的正确列', () => {
        expect(page).toContain("targets.length > 1");
        expect(page).toContain("'values_0'");
        expect(page).toContain('`params_${name}`');
        expect(page).toContain("set('sc-objective', trialColumn)");
    });

    it('优化目标 OPTTargetType 多选 + 采样器/剪枝器控件', () => {
        expect(page).toContain('lab_optimize_options');
        expect(page).toContain('openOptimizeTargetPicker');
        expect(page).toContain('data-opt-target-pick');
        expect(page).toContain('data-opt-target-save');
        expect(page).toContain('data-opt-sampler');
        expect(page).toContain('data-opt-pruner');
        expect(page).toContain('data-opt-ntrials');
        expect(page).toContain("values.map(() => '1')");
    });

    it('优化器设置覆盖 target/method/weights/config/n_jobs', () => {
        expect(page).toContain('data-lab-run="optimize-options"');
        expect(page).toContain('openOptimizeOptions');
        expect(page).toContain('data-opt-target');
        expect(page).toContain('data-opt-method');
        expect(page).toContain('data-opt-weights');
        expect(page).toContain('data-opt-sampler');
        expect(page).toContain('data-opt-njobs');
        expect(app).toContain('toggleDockMaximize(true)');
    });

    it('组合图跟随主题 + 主图 1/3 屏幕', () => {
        expect(page).toContain('chart_height');
        expect(page).toContain('const chartHeight = 900');
        expect(page).toContain('payload.factors = selectedFactors');
        expect(page).toContain('data-lab="pf-factor" multiple');
    });

    it('生成策略/参数优化等待进度条（禁止其它操作）', () => {
        expect(page).toContain('showWait');
        expect(page).toContain('hideWait');
        expect(page).toContain('runAfterPaint');
        expect(page).toContain('downstreamPending');
        // ★ 遮罩实现抽到 `wait-mask.ts`（PI 技能搜索也用同一套 ✓）：
        //   进度条 / 「已等待 N 秒」都在那边
        const mask = readFileSync('src/desk/wait-mask.ts', 'utf8');
        expect(mask).toContain('lab-wait-mask');
        expect(mask).toContain('已等待');
        expect(page).toContain('showWaitMask');
        expect(page).toContain('factorOptimizeParams');
    });

    it('生成策略可一键在本地图表 + 编辑器打开', () => {
        expect(page).toContain('在本地图表打开策略');
        expect(page).toContain('data-lab-run="open-strategy"');
        expect(page).toContain('openStrategyLocal');
        expect(page).toContain('onOpenStrategy');
        expect(app).toContain('openStrategyInLocalChart');
        expect(app).toContain("send('editor_open'");
    });

    it('一键跑后续走 job / WF 窗内调参', () => {
        expect(page).toContain("'lab_downstream'");
        expect(page).toContain('data-lab="wf-optimize"');
        expect(page).toContain('optimize_params');
        expect(page).toContain('parts: {overfit, scan, walkforward: walk}');
    });

    it('连续合约构建', () => {
        expect(page).toContain('data-lab-run="roll-contracts"');
        expect(page).toContain('lab_roll');
        expect(page).toContain('构建连续合约');
        expect(page).toContain('data-lab="roll-mode"');
    });

    it('最新信号 / 建议仓位', () => {
        expect(page).toContain('data-lab-run="latest-signal"');
        expect(page).toContain('lab_signal');
        expect(page).toContain('最新信号');
        expect(page).toContain('suggested_lots');
    });

    it('长任务后台 job + 取消 + 轮询', () => {
        expect(page).toContain('lab_job_start');
        expect(page).toContain('lab_job_status');
        expect(page).toContain('lab_job_cancel');
        expect(page).toContain('startJob');
        expect(page).toContain('cancelJob');
    });

    it('下游综合判定：后端门槛 + 前端只展示', () => {
        expect(page).toContain("'lab_verdict'");
        expect(page).toContain('requestVerdict');
        expect(page).toContain('下游综合结论');
        expect(page).toContain('verdict.label');
        expect(page).toContain('verdict.checks');
    });

    it('实验模板 / 自动报告', () => {
        expect(page).toContain('data-lab-run="template-save"');
        expect(page).toContain('data-lab-run="template-apply"');
        expect(page).toContain('data-lab-run="report-current"');
        expect(page).toContain('lab_templates');
        expect(page).toContain('lab_report');
        expect(page).toContain('lab-report-preview');
    });

    it('多策略分配：勾选实验 + 等权 / 风险平价', () => {
        expect(page).toContain('多策略分配');
        expect(page).toContain('data-lab-run="experiments-allocate"');
        expect(page).toContain('exp-alloc-method');
        expect(page).toContain('lab_allocation');
        expect(page).toContain('renderExperiments');
    });

    it('Apply run：还原参数 / 源码 / diff / 冲突不静默覆盖', () => {
        expect(page).toContain('lab_apply_run');
        expect(page).toContain('data-lab-run="apply-run"');
        expect(page).toContain('data-lab-run="apply-run-write"');
        expect(page).toContain('data-lab-run="apply-run-overwrite"');
        expect(page).toContain('data-lab-run="apply-run-backtest"');
        expect(page).toContain('apply-run-goto');
        expect(page).toContain('apply-spec-json');
        expect(page).toContain('renderApplied');
        expect(page).toContain('applyRunToForm');
        expect(page).toContain('Apply run');
        expect(page).toContain('data-lab="apply-spec-json"');
    });

    it('任务队列 + 扫描单格展开：排队 / 内存预算 / 恢复 / 取消', () => {
        expect(page).toContain("id: 'queue'");
        expect(page).toContain("label: '任务队列'");
        expect(page).toContain('data-lab-panel="queue"');
        expect(page).toContain('data-lab-run="queue-refresh"');
        expect(page).toContain('data-lab-run="queue-configure"');
        expect(page).toContain('data-lab-run="queue-clear"');
        expect(page).toContain('data-lab-run="queue-cancel"');
        expect(page).toContain('data-lab-run="queue-resume"');
        expect(page).toContain('data-lab="q-concurrency"');
        expect(page).toContain('data-lab="q-memory"');
        expect(page).toContain('lab_job_queue');
        expect(page).toContain('renderQueue');
        expect(page).toContain('scanCellHtml');
        expect(page).toContain('scanGridHeatmap');
        expect(page).toContain('openScanCell');
        expect(page).toContain('data-scan-cell');
        expect(page).toContain('data-lab-panel="scan"');
        expect(page).toContain('单格分析');
    });

    it('Signal 因子研究：表达式 / 切分 / 多因子 / 多空 / 快照', () => {
        expect(page).toContain("id: 'signal'");
        expect(page).toContain("label: 'Signal 研究'");
        expect(page).toContain('data-lab-panel="signal"');
        expect(page).toContain('data-lab-run="signal-study"');
        expect(page).toContain('data-lab-run="signal-goto-factor"');
        expect(page).toContain('lab_signal_study');
        for (const field of ['sg-expression', 'sg-name', 'sg-horizon',
                             'sg-groups', 'sg-ratios', 'sg-purge',
                             'sg-method', 'sg-direction', 'sg-cost',
                             'sg-timing', 'sg-long-short', 'sg-use-factors',
                             'sg-combine', 'sg-publish', 'sg-contract-hint']) {
            expect(page).toContain(`data-lab="${field}"`);
        }
        expect(page).toContain('sendSignalStudy');
        expect(page).toContain('renderSignalStudy');
        expect(page).toContain('signalCurveSvg');
        expect(page).toContain('signalStudy');
    });

    it('资产配置页：15 种方法 + 约束 / 换手 / 基准 / 自定义 / 快照', () => {
        expect(page).toContain("id: 'allocation'");
        expect(page).toContain('label: \'资产配置\'');
        expect(page).toContain('data-lab-panel="allocation"');
        expect(page).toContain('data-lab-run="allocation-run"');
        expect(page).toContain('data-lab-run="allocation-refresh"');
        for (const method of ['equal', 'inverse_vol', 'min_variance',
                              'max_return', 'max_utility', 'max_sharpe',
                              'risk_parity', 'risk_budget',
                              'max_diversification', 'benchmark_tracking',
                              'hrp', 'herc', 'schur', 'nco', 'custom']) {
            expect(page).toContain(`value="${method}"`);
        }
        for (const field of ['alloc-method', 'alloc-window',
                             'alloc-rebalance', 'alloc-cost',
                             'alloc-minweight', 'alloc-maxweight',
                             'alloc-turnover', 'alloc-benchmark',
                             'alloc-benchmark-weights',
                             'alloc-custom-file', 'alloc-custom-params',
                             'alloc-publish', 'alloc-nclusters']) {
            expect(page).toContain(`data-lab="${field}"`);
        }
        expect(page).toContain('renderAllocation');
        expect(page).toContain('allocationBound');
        expect(page).toContain('allocationJson');
        expect(page).toContain('data-alloc-run');
        expect(page).toContain('data-alloc-budget');
    });

    it('多因子合成 → 权重 / 样本外 IC / 带入组合', () => {
        expect(page).toContain('多因子合成');
        expect(page).toContain('data-lab-run="factor-combine"');
        expect(page).toContain('data-lab="fc-method"');
        expect(page).toContain('data-lab="fc-train"');
        expect(page).toContain('lab_factor_combine');
        expect(page).toContain('combined-to-portfolio');
        expect(page).toContain('signal_path');
    });

    it('参数扫描有热力图 + 平原标注', () => {
        expect(page).toContain('scanHeatmap');
        expect(page).toContain('平原（可接受）');
        expect(page).toContain('尖峰（过拟合）');
        expect(page).toContain('data-lab="sc-params"');
    });

    it('研究图层：实验 / 快照 / 回测结果一键叠到图表 + 图层列表', () => {
        expect(page).toContain('data-lab-run="experiments-overlay"');
        expect(page).toContain('data-lab-run="snapshot-overlay"');
        expect(page).toContain('data-lab-run="strategy-overlay"');
        expect(page).toContain('data-lab-run="layer-remove"');
        expect(page).toContain('data-lab-run="layer-refresh"');
        expect(page).toContain('打开匹配合约后重试');
        expect(page).toContain('applyResearchLayers');
        expect(page).toContain('renderResearchLayers');
        expect(page).toContain("onCommand('research_layer'");
        expect(page).toContain("onCommand('lab_snapshot'");
        expect(app).toContain('openResearchLayer');
        expect(app).toContain('onResearchLayer');
        expect(app).toContain("case 'research_layers':");
        expect(app).toContain("this.send('research_layer'");
    });

    it('研究 Notebook：存储 / 沙箱执行 / run 绑定 / 抽取指标策略', () => {
        expect(page).toContain("id: 'notebook'");
        expect(page).toContain("label: 'Notebook'");
        expect(page).toContain('data-lab-panel="notebook"');
        expect(page).toContain('lab_notebook');
        for (const field of ['nb-select', 'nb-name', 'nb-desc',
                             'nb-run-id', 'nb-version-id', 'nb-data',
                             'nb-extract-name']) {
            expect(page).toContain(`data-lab="${field}"`);
        }
        for (const action of ['nb-refresh', 'nb-new', 'nb-open',
                              'nb-save', 'nb-bind', 'nb-cell-add',
                              'nb-cell-run', 'nb-cell-delete',
                              'nb-cell-extract', 'nb-delete']) {
            expect(page).toContain(`data-lab-run="${action}"`);
        }
        expect(page).toContain('data-nb-cell-source');
        expect(page).toContain('data-notebook-id');
        expect(page).toContain('data-cell-id');
        expect(page).toContain('data-kind="indicator"');
        expect(page).toContain('data-kind="strategy"');
        expect(page).toContain('#lab-nb-list');
        expect(page).toContain('#lab-nb-cells');
        expect(page).toContain('lab-nb-status');
        expect(page).toContain('renderNotebook');
        expect(page).toContain('notebookOutputHtml');
        expect(page).toContain('syncNotebookCells');
        expect(page).toContain('extractNotebookCell');
        expect(page).toContain('runNotebookCell');
        expect(page).toContain('bindNotebook');
        expect(page).toContain('notebookDraft');
    });

    it('app.ts 注册页面 / 补丁 / 入口（懒加载 bundle ✓）', () => {
        // ★ `lab-page.ts` 1.1 万行 → 单独打成 `desk-lab.js`，第一次点才下载；
        //   app.ts 只留**类型**导入 + `loadLabBundle()`，实例化在
        //   `lab-bundle.ts` 里（以前是 `import { LabPage }` + `new LabPage` ✗）
        expect(app).toContain("import type { LabPage } from './lab-page'");
        expect(app).toContain("import { loadLabBundle } from './lab-loader'");
        expect(app).toContain("const LAB_TAB_ID = '__lab'");
        expect(app).toContain('openLab(): LabPage | null');
        expect(app).toContain('loadLabBundle().then((bundle) => {');
        const bundle = readFileSync('src/desk/lab-bundle.ts', 'utf8');
        expect(bundle).toContain('return new LabPage(options as never);');
        expect(app).toContain("case 'lab':");
        expect(app).toContain("run: () => this.openLab()");
        expect(app).toContain("else if (target === 'lab') this.openLab()");
    });
});
