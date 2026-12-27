/** 底部账户 / 交易面板（AccountDock）：首次打开交易/编辑器面板时加载 ✓ */
import * as dock from './account-dock';

(window as unknown as { DeskChartDock?: typeof dock }).DeskChartDock = dock;
