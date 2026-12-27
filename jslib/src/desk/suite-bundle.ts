/**
 * 扩展功能页懒加载包（IIFE → 全局 `DeskSuiteBundle`）✓
 *
 * 交易工作台 / 策略研究 / 数据平台 / 平台运维 / 定时任务 / 告警中心
 * 都是按需打开的二级页面，统一拆成 `desk-suite.js`。
 */
import {
    AlertLogPage, DataPage, OpsPage, ResearchPage, SchedulePage,
    WorkbenchPage,
} from './suite-pages';

const bundle = {
    AlertLogPage, DataPage, OpsPage, ResearchPage, SchedulePage,
    WorkbenchPage,
};

(window as unknown as { DeskSuiteBundle?: typeof bundle })
    .DeskSuiteBundle = bundle;
