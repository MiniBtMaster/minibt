"""命令分发表（从 `app.py` 迁出）。

每个域模块用 `COMMANDS: dict[命令, 方法名]` 声明自己负责的命令；
这里按 **原有顺序** 合并，并在导入时检查重复 key。`Desk.commands()`
只调用 :func:`build_commands`，不再内联 300+ 条映射。

用「方法名字符串」而不是绑定方法，避免在类定义期要求实例存在；
真正的绑定发生在 `build_commands(desk)` 里 ✓。
"""
from __future__ import annotations

from typing import Any

from .commands_account import AccountCommands
from .commands_chart import ChartCommands
from .commands_datahub import DataHubCommands
from .commands_info import InfoCommands
from .commands_login import LoginCommands
from .commands_terminal import TerminalCommands
from .commands_lab import LabCommands
from .commands_tv import TradingViewCommands
from .commands_ui import UICommands
from .commands_ai import AICommands
from .commands_layout import LayoutCommands
from .commands_editor import EditorCommands
from .commands_workbench import WorkbenchCommands
from .commands_settings import SettingsCommands
from .commands_dev import DevCommands
from .commands_ta import TACommands
from .commands_strategy import StrategyCommands
from .commands_indicator import IndicatorCommands
from .commands_alert import AlertCommands
from .commands_export import ExportCommands
from .commands_drawings import DrawingCommands
from .commands_local import LocalDataCommands
from .commands_misc import MiscCommands
from .commands_search import SearchCommands
from .commands_local_trade import LocalTradeCommands
from .commands_replay import ReplayCommands
from .commands_view import ViewCommands
from .commands_templates import TemplateCommands
from .commands_pi import PiCommands
from .commands_home import HomeCommands
from .commands_sim import SimCommands
from .commands_explorer import ExplorerCommands
from .commands_ops import OpsCommands
from .commands_quote import QuoteCommands
from .commands_screener import ScreenerCommands
from .commands_trade import TradeCommands

#: 仍留在 `app.py` 的命令（按原有顺序；后续域拆完可继续下沉）
# 原 APP_COMMANDS 已拆到 app_commands.py（保留 'editor_apply_edits' 等键）
from .app_commands import APP_COMMANDS


MODULES = (DataHubCommands, QuoteCommands, ScreenerCommands, ChartCommands,
           TradeCommands, OpsCommands, AccountCommands, InfoCommands,
           LoginCommands, TerminalCommands, LabCommands, TradingViewCommands,
           UICommands, AICommands, LayoutCommands, EditorCommands,
           WorkbenchCommands, ExplorerCommands, HomeCommands, SimCommands,
           PiCommands, SettingsCommands, TemplateCommands, DevCommands,
           TACommands, StrategyCommands, IndicatorCommands, AlertCommands,
           ExportCommands, DrawingCommands, LocalDataCommands,
           MiscCommands, SearchCommands, LocalTradeCommands,
           ReplayCommands, ViewCommands)

#: 命令域 → 声明表（P2-2 供命令总线 / MCP / CLI 共享）✓
DOMAIN_SOURCES: dict[str, dict[str, str]] = {
    'app': APP_COMMANDS,
    'datahub': DataHubCommands.COMMANDS,
    'quote': QuoteCommands.COMMANDS,
    'screener': ScreenerCommands.COMMANDS,
    'chart': ChartCommands.COMMANDS,
    'trade': TradeCommands.COMMANDS,
    'ops': OpsCommands.COMMANDS,
    'account': AccountCommands.COMMANDS,
    'info': InfoCommands.COMMANDS,
    'login': LoginCommands.COMMANDS,
    'terminal': TerminalCommands.COMMANDS,
    'lab': LabCommands.COMMANDS,
    'tv': TradingViewCommands.COMMANDS,
    'ui': UICommands.COMMANDS,
    'ai': AICommands.COMMANDS,
    'layout': LayoutCommands.COMMANDS,
    'editor': EditorCommands.COMMANDS,
    'workbench': WorkbenchCommands.COMMANDS,
    'home': HomeCommands.COMMANDS,
    'sim': SimCommands.COMMANDS,
    'pi': PiCommands.COMMANDS,
    'settings': SettingsCommands.COMMANDS,
    'templates': TemplateCommands.COMMANDS,
    'dev': DevCommands.COMMANDS,
    'ta': TACommands.COMMANDS,
    'strategy': StrategyCommands.COMMANDS,
    'indicator': IndicatorCommands.COMMANDS,
    'alert': AlertCommands.COMMANDS,
    'export': ExportCommands.COMMANDS,
    'drawings': DrawingCommands.COMMANDS,
    'local': LocalDataCommands.COMMANDS,
    'misc': MiscCommands.COMMANDS,
    'search': SearchCommands.COMMANDS,
    'local_trade': LocalTradeCommands.COMMANDS,
    'replay': ReplayCommands.COMMANDS,
    'view': ViewCommands.COMMANDS,
    'explorer': ExplorerCommands.COMMANDS,
}

#: 命令 → 所属域（反向索引）
COMMAND_DOMAIN: dict[str, str] = {
    command: domain
    for domain, specs in DOMAIN_SOURCES.items()
    for command in specs
}


def _merge() -> dict[str, str]:
    specs: dict[str, str] = {}
    for source in (APP_COMMANDS, *(module.COMMANDS for module in MODULES)):
        for command, handler in source.items():
            if command in specs:
                raise RuntimeError(f'命令重复注册：{command}')
            specs[command] = handler
    return specs


#: 合并后的 `命令 → 方法名`（导入时校验一次 ✓）
SPECS: dict[str, str] = _merge()
#: 兼容旧名字（测试 / 外部代码可能读 `command_table.COMMANDS`）✓
COMMANDS: dict[str, str] = SPECS


def build_commands(desk: Any, *, domains: tuple[str, ...] | None = None
                   ) -> dict[str, Any]:
    """把命令表绑定到当前 `Desk` 实例（值都是可调用的方法 ✓）

    ``domains`` 可选：只绑定指定域（命令面板 / 权限裁剪 / 测试用）。
    """
    if domains:
        wanted = set(domains)
        selected = {
            command: handler for command, handler in SPECS.items()
            if COMMAND_DOMAIN.get(command) in wanted
        }
    else:
        selected = SPECS
    return {command: getattr(desk, handler)
            for command, handler in selected.items()}
