/**
 * 新手引导任务卡（onboarding.ts）中→英 UI 词典（Phase 2）✓
 *
 * `ONBOARDING_STEPS` 的导出值保持中文（设置页 / 测试按中文匹配），
 * en 下由 DOM 翻译层按本词典翻译文本节点与 title；zh 原样显示。
 */
export const ONBOARDING_EN: Record<string, string> = {
    '打开示例数据': 'Open Sample Data',
    '用自带合成行情 sample_btc_daily 快速看盘（无需登录 / 无真实行情账户）。':
        'Quickly explore the built-in synthetic data sample_btc_daily (no login or live market account required).',
    '运行示例回测': 'Run Sample Backtest',
    '用内置双均线策略跑一次本地回测，查看权益曲线与交易记录。':
        'Run a local backtest with the built-in dual moving-average strategy and view the equity curve and trade records.',
    '试用 PI 助手 / 导出报告': 'Try PI Assistant / Export Report',
    '向 PI 助手提问，或在图表页右键 / 回测结果页导出分享报告 HTML。':
        'Ask the PI Assistant, or export a shareable HTML report from the chart context menu / backtest results page.',
    '打开 PI 助手': 'Open PI Assistant',
    '1. 打开示例数据': '1. Open Sample Data',
    '2. 运行示例回测': '2. Run Sample Backtest',
    '3. 试用 PI 助手 / 导出报告': '3. Try PI Assistant / Export Report',
    '已完成': 'Done',
    '再次打开': 'Open Again',
    '标记为未完成': 'Mark as not done',
    '标记为已完成': 'Mark as done',
    '3 步快速上手 minibt desk': 'Get started with minibt desk in 3 steps',
    '无需登录：先用自带合成行情体验看盘、回测与 PI 助手；可随时跳过。':
        'No login needed: try charting, backtesting, and the PI Assistant with built-in synthetic data; skip anytime.',
    '可在 设置 → 个性化 重新打开': 'Reopen in Settings → Personalization',
    '跳过引导': 'Skip Tour',
    '已跳过新手引导；可在「设置 → 个性化」重新显示任务卡':
        'Tour skipped. You can show the task card again in Settings → Personalization.',
    '已重新打开 3 步新手引导任务卡': 'The 3-step quick start card has been reopened.',
    '3 步任务全部完成 🎉 现在可以开始自己的研究了':
        'All 3 steps complete 🎉 You can now start your own research.',
    '已记录完成：打开示例数据 ✓': 'Marked complete: Open Sample Data ✓',
    '已记录完成：运行示例回测 ✓': 'Marked complete: Run Sample Backtest ✓',
    '已记录完成：试用 PI 助手 / 导出报告 ✓':
        'Marked complete: Try PI Assistant / Export Report ✓',
    '任务完成：打开示例数据': 'Task complete: Open Sample Data',
    '任务完成：运行示例回测': 'Task complete: Run Sample Backtest',
    '任务完成：试用 PI 助手 / 导出报告':
        'Task complete: Try PI Assistant / Export Report',
};