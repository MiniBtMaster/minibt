"""命令表收口后的行为测试（不读源码字符串 ✓）。

`app.py` 不再内联 330+ 条 `'cmd': self._on_xxx`；每个域模块用
`COMMANDS` 声明自己负责的命令，`command_table.SPECS` 负责合并 / 查重，
`Desk.commands()` 只做绑定。这里锁住四件事：

* 命令集合 / 映射与基线一致（误删或改名立即红）；
* 每个处理方法确实定义在声明它的那个模块里（域归属正确 ✓）；
* 合并时没有重复 key（导入即校验）；
* `build_commands()` 绑定到传入实例，值都可调用。
"""
from __future__ import annotations

import pathlib

import pytest

from minibt.desk.app import Desk
from minibt.desk.command_table import APP_COMMANDS, MODULES, SPECS, build_commands
from minibt.desk.commands_account import AccountCommands
from minibt.desk.commands_chart import ChartCommands
from minibt.desk.commands_datahub import DataHubCommands
from minibt.desk.commands_ops import OpsCommands
from minibt.desk.commands_quote import QuoteCommands
from minibt.desk.commands_screener import ScreenerCommands
from minibt.desk.commands_trade import TradeCommands

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'tests' / 'command_table_baseline.txt'
OWNERS = {
    DataHubCommands: DataHubCommands.COMMANDS,
    QuoteCommands: QuoteCommands.COMMANDS,
    ScreenerCommands: ScreenerCommands.COMMANDS,
    ChartCommands: ChartCommands.COMMANDS,
    TradeCommands: TradeCommands.COMMANDS,
    OpsCommands: OpsCommands.COMMANDS,
    AccountCommands: AccountCommands.COMMANDS,
}


def _baseline() -> dict[str, str]:
    with BASELINE.open(encoding='utf-8') as handle:
        text = handle.read()
    return {line.split(' ', 1)[0]: line.split(' ', 1)[1]
            for line in text.splitlines()
            if line and not line.startswith('#')}


def test_command_mapping_matches_baseline():
    """命令名 / 处理方法不能悄悄变（改名 = 前端按钮失灵 ✗）"""
    assert SPECS == _baseline()
    assert len(SPECS) == 415


def test_no_duplicate_command_between_domains():
    """同一个命令只能注册一次（后注册会静默覆盖 ✓）"""
    seen: dict[str, str] = {}
    for source in (APP_COMMANDS, *(module.COMMANDS for module in MODULES)):
        for command in source:
            assert command not in seen, f'{command} 重复注册'
            seen[command] = source[command]
    assert seen == SPECS


def test_each_domain_owns_its_handlers():
    """域模块只声明自己类里定义的方法（迁移时不会漏搬方法 ✓）"""
    for module, commands in OWNERS.items():
        for command, handler in commands.items():
            assert handler in vars(module), (
                f'{command} → {handler} 不在 {module.__name__} 里')
            assert callable(getattr(module, handler))
    for command, handler in APP_COMMANDS.items():
        assert handler in vars(Desk), f'{command} → {handler} 不在 Desk 里'
        assert callable(getattr(Desk, handler))


def test_build_commands_binds_to_instance():
    """`build_commands(desk)` 返回绑定结果，键与顺序和 SPECS 一致 ✓"""
    class Fake:
        pass

    fake = Fake()
    for handler in SPECS.values():
        setattr(fake, handler, object())
    table = build_commands(fake)
    assert list(table) == list(SPECS)
    for command, handler in SPECS.items():
        assert table[command] is getattr(fake, handler)


def test_handlers_are_callable_on_desk_class():
    """所有处理方法在 `Desk` 上都能取到且可调用（含 staticmethod ✓）"""
    for command, handler in SPECS.items():
        target = getattr(Desk, handler, None)
        assert callable(target), f'{command} → {handler} 不可调用'
    from minibt.desk import command_table as module

    first = next(iter(OpsCommands.COMMANDS))
    with pytest.raises(RuntimeError, match='命令重复注册'):
        module.APP_COMMANDS = {first: 'duplicate'}   # type: ignore[assignment]
        module._merge()
