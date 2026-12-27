"""外部编辑器桥接（编辑器 → VS Code，定位到行列）✓ 2026-12-24

只做一件事：检测本机 `code`（VS Code CLI）并用 `-g path:line:column` 打开；
找不到时返回 `not_found`，由调用方回退到系统默认程序 / 复制路径。

设计要点：
  * 不依赖第三方包；`shutil.which` 在 PATH 里找，Windows 额外找 `code.cmd`；
  * 路径用绝对路径；所有参数走列表（含空格 / 中文路径也不会被 shell 拆）；
  * Windows 的 `code.cmd` 不能直接 CreateProcess → 走 `cmd.exe /c`；
  * 可测试：`open_in_vscode(..., which=..., popen=...)` 支持注入。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from typing import Any, Callable, Optional

#: 依次尝试的编辑器 CLI（VS Code 优先；兼容 VSCodium / Cursor）
_VSCODE_COMMANDS = ('code', 'code-insiders', 'codium', 'cursor')


def _find_executable(which: Callable[[str], Optional[str]]) -> tuple[str, str]:
    """返回 ``(命令名, 可执行路径)``；找不到返回 ``('', '')``。"""
    candidates = list(_VSCODE_COMMANDS)
    env_cmd = str(os.environ.get('MINIBT_VSCODE_CMD') or '').strip()
    if env_cmd:
        candidates.insert(0, env_cmd)
    for name in candidates:
        found = which(name)
        if found:
            return name, str(found)
        if os.name == 'nt':
            for suffix in ('.cmd', '.exe', '.bat'):
                found = which(name + suffix)
                if found:
                    return name, str(found)
    return '', ''


def _build_command(executable: str, target: str) -> list[str]:
    """构造启动参数；Windows 的 .cmd/.bat 走 cmd.exe /c。"""
    if os.name == 'nt' and executable.lower().endswith(('.cmd', '.bat')):
        comspec = os.environ.get('COMSPEC') or 'cmd.exe'
        return [comspec, '/c', executable, '-g', target]
    return [executable, '-g', target]


def build_location(path: str, line: float = 0, column: float = 0) -> str:
    """``path:line:column``（行 / 列从 1 开始，非法值钳到 1）。"""
    real = os.path.abspath(str(path or ''))
    try:
        row = max(1, int(line or 1))
    except (TypeError, ValueError):
        row = 1
    try:
        col = max(1, int(column or 1))
    except (TypeError, ValueError):
        col = 1
    return f'{real}:{row}:{col}'


def open_in_vscode(
    path: str,
    line: float = 0,
    column: float = 0,
    *,
    which: Callable[[str], Optional[str]] = shutil.which,
    popen: Callable[..., Any] = subprocess.Popen,
) -> dict[str, Any]:
    """用 VS Code 打开文件并定位到行列。

    Returns:
        ``{ok, app, message, error, code, command}``；``code='not_found'``
        表示没装 VS Code CLI（调用方应回退系统默认编辑器）。
    """
    real = os.path.abspath(str(path or '').strip())
    if not path or not os.path.isfile(real):
        return {
            'ok': False, 'app': '', 'code': 'missing_file',
            'error': '文件不存在或还没保存',
            'message': '文件不存在或还没保存，无法在 VS Code 中打开',
            'command': [],
        }
    name, executable = _find_executable(which)
    if not executable:
        return {
            'ok': False, 'app': '', 'code': 'not_found',
            'error': '未找到 VS Code 命令行（code）',
            'message': '未找到 VS Code 命令行（code），请先安装 VS Code '
                       '并在命令面板执行 “Shell Command: Install '
                       '\'code\' command in PATH”',
            'command': [],
        }
    target = build_location(real, line, column)
    try:
        row = max(1, int(line or 1))
    except (TypeError, ValueError):
        row = 1
    command = _build_command(executable, target)
    try:
        popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=(os.name != 'nt'),
            shell=False,
        )
    except Exception as error:                               # noqa: BLE001
        return {
            'ok': False, 'app': name, 'code': 'spawn_failed',
            'error': repr(error),
            'message': f'启动 VS Code 失败：{error}',
            'command': command,
        }
    return {
        'ok': True, 'app': name, 'code': 'ok',
        'error': '', 'message': f'已在 {name} 中打开 {os.path.basename(real)}（第 {row} 行）',
        'command': command,
    }


def open_in_system_default(path: str) -> dict[str, Any]:
    """回退：用系统默认程序打开文件（不依赖 Qt）。"""
    real = os.path.abspath(str(path or '').strip())
    if not path or not os.path.isfile(real):
        return {'ok': False, 'error': '文件不存在或还没保存'}
    try:
        if os.name == 'nt':
            os.startfile(real)                               # type: ignore[attr-defined]
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', real], close_fds=True,
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(['xdg-open', real], close_fds=True,
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        return {'ok': True, 'error': ''}
    except Exception as error:                               # noqa: BLE001
        return {'ok': False, 'error': repr(error)}
