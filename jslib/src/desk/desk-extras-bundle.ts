/** 低频辅助模块懒加载入口（指标菜单 / 策略管理 / AI 提示词 / PI 提醒）✓ */
import { openIndicatorMenu, showPersonalManager } from './indicator-menu';
import { StrategyManager } from './chart-extras-api';
import { buildChartAiPrompt } from './chart-ai';
import { piTaskNotice } from './pi-notice';

export {
    openIndicatorMenu, showPersonalManager, StrategyManager, buildChartAiPrompt,
    piTaskNotice,
};
