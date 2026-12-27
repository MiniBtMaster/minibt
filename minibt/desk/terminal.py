# coding: utf-8 # noqa
"""desk 编辑器里的**终端**：真 PTY（xterm.js）＋ 管道回退 ✓

两条路：

* **`PtyTerminalSession`（默认，v1.3.10）** —— 真伪终端：
  Windows 用 `pywinpty`（ConPTY，`PtyProcess.spawn`），POSIX 用 `pty.openpty()`。
  前端用 **xterm.js** 渲染 → **真正的 PowerShell / CMD 交互**：Tab 补全、
  PSReadLine 语法高亮 / 历史、ANSI 颜色、`vim` / `top` / 进度条 / `pi` 等
  全屏 TUI 全都能跑 ✓（用户 2026-12-17 要求）。
* **`TerminalSession`（回退）** —— 老的「管道 + 按行输出」：
  没装 `pywinpty` / 老 Windows（无 ConPTY）/ spawn 失败时自动退回，
  界面跟着回到老的行输入 UI（不会崩、不会空白 ✓）。

协议（全部 JSON 行 → desk 补丁）：

| 命令 | 作用 |
| --- | --- |
| `terminal_open` | 起子进程（默认 cwd = 资源管理器根目录）；`cols`/`rows` 给初始尺寸 |
| `terminal_input` | PTY：**原始按键数据**（`xterm onData`）；管道：一行文字（回车由前端补） |
| `terminal_resize` | PTY：`{cols, rows}`（前端 fit 后发） |
| `terminal_signal` | `ctrl-c` / `stop` |
| `terminal_restart` | 杀掉重开 |
| `terminal_paste` | 读系统剪贴板（xterm 里 Ctrl+V 用 ✓） |
| `terminal_clear` | 只清前端输出 |

补丁（后端 → 前端）：`terminal_data`（base64 的原始字节，给 xterm）、
`terminal_output`（管道模式一行文字）、`terminal_cwd`（shell 真实目录）、
`terminal_mode`（`{pty: bool, shell: …}` → 用哪套 UI ✓）。
"""
from __future__ import annotations  # noqa

import base64
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
from typing import Any, Optional


#: 单个子进程最多缓存多少行输出（防止内存涨；前端也会截断 ✓）
MAX_LINES = 4000

#: Windows `cmd.exe` 的提示符 = **当前目录**（`PROMPT=$P$G` → `C:\path>`）
#: 用户 2026-11：`cd ..` 之后输入框前面的 `tradingview>` 不变（前端只能猜用户
#: 敲的 `cd`，猜不到就卡在旧目录 ✗）→ 直接读 shell 自己打的提示符 ✓
#:
#: 注意：cmd 的提示符**没有换行**（`C:\a>C:\b>...` 会粘成一行）✗ →
#: 所以 stdout 要按**字节流**读，不能 `for line in proc.stdout`（那会一直等 \n）
_PROMPT_TAIL = re.compile(r'([A-Za-z]:[\\/][^<>|"]*?)\s*>\s*$')


#: PowerShell 里把**输出**切成 UTF-8（否则中文 Windows 上中文会乱码 ✗）
PS_UTF8 = '[Console]::OutputEncoding=[Text.Encoding]::UTF8'
#: cmd 里切代码页（`> nul` 不打印）
CMD_UTF8 = 'chcp 65001 > nul'


def powershell_exe() -> str:
    """`pwsh`（PowerShell 7）优先，退回 Windows 自带的 `powershell.exe` ✓"""
    return (shutil.which('pwsh')
            or shutil.which('powershell')
            or 'powershell.exe')


def default_shell() -> list[str]:
    """当前系统的 shell 命令 ✓

    ★ Windows 默认用 **PowerShell**（用户 2026-12-17 要求）；cmd.exe 仍然
      可用（`terminal_shell` 设置 / 终端「切换 Shell」菜单里选）✓
    """
    if os.name == 'nt':
        return [powershell_exe(), '-NoLogo', '-NoExit', '-Command', PS_UTF8]
    shell = os.environ.get('SHELL') or '/bin/bash'
    return [shell, '-l']


def bootstrap_commands(argv: list[str]) -> str:
    """启动后要先喂给 shell 的一句（UTF-8 编码引导）—— 不用发就返回 '' ✓"""
    head = str((argv or [''])[0] or '').lower()
    if 'powershell' in head or 'pwsh' in head:
        if '-command' in [item.lower() for item in argv]:
            return ''                     # 已经在 argv 里设过了 ✓
        return PS_UTF8
    if 'cmd' in head:
        return CMD_UTF8
    return ''


class TerminalSession:
    """一个常驻 shell 子进程（流式输出 + 行输入 ✓）"""

    def __init__(self, desk, cwd: str = '', shell: str = '',
                 env: Optional[dict[str, str]] = None) -> None:  # noqa
        self.desk = desk
        #: **真实的**当前目录（跟着 shell 的 `cd` 走 ✓；前端提示符用它）
        self.cwd = os.path.abspath(str(cwd or os.getcwd()))
        self.shell = str(shell or '')
        self.extra_env = dict(env or {})
        self.proc: Optional[subprocess.Popen] = None  # noqa
        self.lines: list[str] = []
        self._lock = threading.Lock()

    # ------------------------------------------------------------ 生命周期
    def start(self) -> None:
        env = dict(os.environ)
        env.update(self.extra_env)
        env.setdefault('PYTHONIOENCODING', 'utf-8')
        env.setdefault('PYTHONUNBUFFERED', '1')
        cmd = shlex.split(self.shell) if self.shell else default_shell()
        creation = 0
        if os.name == 'nt':
            # 独立进程组 → 以后能发 `CTRL_BREAK_EVENT` 当 Ctrl+C 用 ✓
            creation = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
        try:
            self.proc = subprocess.Popen(
                cmd, cwd=self.cwd or None, env=env,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                errors='replace', bufsize=1, creationflags=creation)
        except Exception as error:                               # noqa
            self._push(f'⚠ 终端启动失败：{error!r}')
            return
        self._push(f'$ cd {self.cwd}')
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        """读子进程 stdout（**字节流**：cmd 的提示符不带换行 ✗）"""
        proc = self.proc
        if proc is None or proc.stdout is None:
            return
        buf = ''
        try:
            while True:
                try:
                    chunk = os.read(proc.stdout.fileno(), 4096)
                except (OSError, ValueError):
                    break
                if not chunk:
                    break
                buf += chunk.decode('utf-8', errors='replace')
                buf = self._drain(buf)
            if buf.strip():
                self._push(buf.rstrip('\r\n'))
        finally:
            self._push(f'（终端已退出，退出码 '
                       f'{proc.poll() if proc.poll() is not None else "?"}）')

    def _drain(self, buf: str) -> str:
        """把缓冲区里**能处理的**都处理掉，返回剩下的尾巴 ✓

        1. 有换行的 → 一行一行推出去（普通输出）；
        2. Windows 的提示符（`C:\\path>`，**没有换行**）→ 抽出来当 cwd ✓
        """
        while '\n' in buf:
            line, buf = buf.split('\n', 1)
            line = line.rstrip('\r')
            if line.strip():
                self._push(line)
        if os.name != 'nt':
            return buf
        # ★ 默认 shell 现在是 PowerShell（`PS C:\path>`）→ 兼容模式（管道）
        #   也要能识别 PS 提示符并把 cwd 推给前端 ✓
        clean = _ANSI_RE.sub('', buf)
        ps_matches = list(re.finditer(
            r'(?:^|[\r\n])\s*PS\s+([A-Za-z]:[^<>\r\n]{0,200}?)\s*>',
            clean.rstrip()))
        if ps_matches:
            matched = ps_matches[-1]
            self._set_cwd(matched.group(1).strip())
            return clean[:matched.start()].rstrip()
        prompts: list[str] = []
        work = clean
        while True:
            row = work.rstrip()
            if not row:
                break
            matched = _PROMPT_TAIL.search(row)
            if not matched:
                break
            head = row[:matched.start()]
            # 提示符前面还有别的内容（而且不是上一个提示符）→ 不敢乱剥 ✗
            if head.strip() and not head.rstrip().endswith('>'):
                break
            # 从后往前收集：最后一个就是**最新的**提示符 ✓
            prompts.append(matched.group(1).strip())
            work = head.rstrip()
        if prompts:
            self._set_cwd(prompts[0])
            return work
        return clean

    def _set_cwd(self, path: str) -> None:
        """shell 的真实 cwd 变了 → 推给前端（输入框前面的目录跟着变 ✓）"""
        found = str(path or '').strip()
        if not found:
            return
        if found.lower() != str(self.cwd or '').rstrip('\\/').lower():
            self.cwd = found
            try:
                self.desk.push({'type': 'terminal_cwd', 'cwd': self.cwd})
            except Exception:                                    # noqa: BLE001
                pass

    def _push(self, text: str) -> None:
        text = str(text or '')
        with self._lock:
            self.lines.append(text)
            if len(self.lines) > MAX_LINES:
                self.lines = self.lines[-MAX_LINES:]
        try:
            self.desk.push({'type': 'terminal_output', 'text': text})
        except Exception:                                        # noqa
            pass

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    # ------------------------------------------------------------ 交互
    def write(self, text: str) -> None:
        """写一行（命令 / 交互输入 ✓）；末尾自动补换行"""
        if not self.alive() or self.proc is None or self.proc.stdin is None:
            return
        line = str(text or '')
        # 回显（shell 自己不一定回显，尤其是 Windows）
        self._push(f'> {line}')
        try:
            self.proc.stdin.write(line + '\n')
            self.proc.stdin.flush()
        except Exception as error:                               # noqa
            self._push(f'⚠ 写入失败：{error!r}')

    def signal(self, kind: str = 'ctrl-c') -> None:
        """`ctrl-c`：尽量发中断；`stop`：直接结束进程 ✓"""
        proc = self.proc
        if proc is None:
            return
        if str(kind) == 'stop' or not self.alive():
            self.stop()
            return
        if os.name == 'nt':
            try:
                proc.send_signal(
                    getattr(__import__('signal'), 'CTRL_BREAK_EVENT'))  # noqa
                self._push('（已发送 Ctrl+Break）')
                return
            except Exception:                                    # noqa
                pass
        try:
            proc.terminate()
            self._push('（已结束当前命令）')
        except Exception:                                        # noqa
            pass

    def restart(self) -> None:
        self.stop(quiet=True)
        self.start()

    def stop(self, quiet: bool = False) -> None:
        proc = self.proc
        self.proc = None
        if proc is None:
            return
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except Exception:                                        # noqa
            pass
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except Exception:                                        # noqa
            try:
                proc.kill()
            except Exception:                                # noqa
                pass
        if not quiet:
            self._push('（终端已关闭）')


# ---------------------------------------------------------------- 真 PTY
#: 剥掉 ANSI 控制序列（判 cwd 时用；xterm 自己不需要 ✓）
_ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\x1b[=>]')
#: PowerShell 提示符：`PS C:\\path>` ✓
_PS_CWD_RE = re.compile(r'PS\s+([A-Za-z]:[^<>\r\n]{0,200}?)\s*>')
#: cmd 提示符：行首 `C:\\path>` ✓
_CMD_CWD_RE = re.compile(r'(?:^|[\r\n])\s*([A-Za-z]:[^<>\r\n]{0,200}?)\s*>')


class PtyTerminalSession:
    """**真 PTY** 终端（Windows：pywinpty / ConPTY；POSIX：`pty.openpty`）✓

    和 `TerminalSession`（管道）的区别：子进程拿到的是**伪终端**而不是管道，
    所以 shell 会以为自己在真终端里跑 →

    * PSReadLine / cmd 的**行编辑、语法高亮、Tab 补全菜单、↑↓ 真历史**都在；
    * **ANSI 颜色 / 光标控制 / 进度条**（xterm.js 渲染）；
    * `vim`、`top`、`less`、`conda activate`、`pi` / `claude` 这类**全屏 TUI** 能跑 ✓

    输出走 `terminal_data` 补丁（**base64 的原始字节**，避免半截多字节字符被截断）；
    输入就是 xterm 的 `onData` 原始按键（`\r` / `\x03` / 方向键序列都由 xterm 给）✓
    """

    def __init__(self, desk, cwd: str = '', shell: str = '',
                 env: Optional[dict[str, str]] = None,  # noqa: UP045
                 cols: int = 80, rows: int = 24) -> None:
        self.desk = desk
        self.cwd = os.path.abspath(str(cwd or os.getcwd()))
        self.shell = str(shell or '')
        self.extra_env = dict(env or {})
        self.cols = max(20, min(400, int(cols or 80)))
        self.rows = max(5, min(200, int(rows or 24)))
        self.proc = None
        self.argv: list[str] = []
        self.lines: list[str] = []
        self._fd = -1
        self._lock = threading.Lock()
        self._tail = ''
        self._seq = 0

    # ------------------------------------------------------------ 生命周期
    def start(self) -> bool:
        """起子进程（**失败抛异常** → 调用方退回管道模式 ✓）"""
        argv = shlex.split(self.shell) if self.shell else default_shell()
        self.argv = argv
        env = dict(os.environ)
        env.update(self.extra_env)
        env.setdefault('PYTHONIOENCODING', 'utf-8')
        env.setdefault('PYTHONUNBUFFERED', '1')
        if os.name == 'nt':
            import winpty                       # 没装 → ImportError 往上抛 ✓
            # ★ 默认用 WinPTY 后端：ConPTY 在 pywinpty 3.1 下 `sendintr()`
            #   （Ctrl+C）不生效（实测 PowerShell / ping 都停不下来）；
            #   WinPTY 同样是真 PTY，中文 / ANSI / 颜色 / resize / Ctrl+C 都正常 ✓
            backend = None
            try:
                from winpty.enums import Backend
                backend = Backend.WinPTY
            except Exception:                                # noqa: BLE001
                backend = None
            try:
                self.proc = winpty.PtyProcess.spawn(
                    argv, cwd=self.cwd or None, env=env,
                    dimensions=(self.rows, self.cols), backend=backend)
            except TypeError:
                self.proc = winpty.PtyProcess.spawn(
                    argv, cwd=self.cwd or None, env=env,
                    dimensions=(self.rows, self.cols))
        else:
            self._start_posix(argv, env)
        self._emit(f'$ cd {self.cwd}\r\n')
        threading.Thread(target=self._read, daemon=True,
                         name='desk-pty').start()
        boot = bootstrap_commands(argv)
        if boot:
            # 晚一点再喂（等 shell 把提示符画完）—— PowerShell 默认已经写在
            # argv 的 `-Command` 里 → 这里只会给 cmd / 自定义 shell 用 ✓
            timer = threading.Timer(0.4, lambda: self._safe(
                lambda: self.write(boot + ('\r' if os.name == 'nt' else '\n'))))
            timer.daemon = True
            timer.start()
        return True

    def _start_posix(self, argv: list[str], env: dict[str, str]) -> None:
        import pty
        import subprocess as _sp
        master, slave = pty.openpty()
        self._fd = master
        self.proc = _sp.Popen(
            argv, cwd=self.cwd or None, env=env, stdin=slave, stdout=slave,
            stderr=slave, close_fds=True, preexec_fn=os.setsid)
        try:
            os.close(slave)
        except OSError:
            pass
        self._set_posix_winsize()

    def _set_posix_winsize(self) -> None:
        try:
            import fcntl
            import struct
            import termios
            fcntl.ioctl(self._fd, termios.TIOCSWINSZ,
                        struct.pack('HHHH', self.rows, self.cols, 0, 0))
        except Exception:                                        # noqa: BLE001
            ...

    @staticmethod
    def _safe(run) -> None:
        try:
            run()
        except Exception:                                        # noqa: BLE001
            ...

    # ------------------------------------------------------------ 读
    def _read(self) -> None:
        while True:
            try:
                if os.name == 'nt':
                    chunk = self.proc.read(4096)
                else:
                    chunk = os.read(self._fd, 4096)
            except (EOFError, OSError, ValueError):
                break
            if not chunk:
                break
            text = (chunk if isinstance(chunk, str)
                    else chunk.decode('utf-8', 'replace'))
            if not text:
                continue
            self._emit(text)
            self._detect_cwd(text)
        code = self.exit_code()
        self._emit(f'\r\n（终端已退出，退出码 '
                   f'{code if code is not None else "?"}）\r\n')

    def _emit(self, text: str) -> None:
        """推一段原始输出（base64 → xterm 自己按 UTF-8 解 ✓）"""
        data = str(text or '').encode('utf-8')
        with self._lock:
            self._seq += 1
            seq = self._seq
            self.lines.append(str(text or ''))
            if len(self.lines) > MAX_LINES:
                self.lines = self.lines[-MAX_LINES:]
        try:
            self.desk.push({'type': 'terminal_data',
                            'b64': base64.b64encode(data).decode('ascii'),
                            'seq': seq})
        except Exception:                                        # noqa: BLE001
            ...

    def _detect_cwd(self, text: str) -> None:
        """从提示符里读 shell 的**真实** cwd（cmd 的 `C:\\x>` / PS 的 `PS C:\\x>` ✓）"""
        clean = _ANSI_RE.sub('', str(text or ''))
        tail = (self._tail + clean)[-600:]
        self._tail = tail
        found = ''
        matched = _PS_CWD_RE.findall(tail)
        if matched:
            found = matched[-1]
        else:
            rows = _CMD_CWD_RE.findall(tail)
            if rows:
                found = rows[-1]
        found = str(found or '').strip()
        if not found or found == self.cwd:
            return
        self.cwd = found
        try:
            self.desk.push({'type': 'terminal_cwd', 'cwd': self.cwd})
        except Exception:                                        # noqa: BLE001
            ...

    # ------------------------------------------------------------ 交互
    def write(self, data: str) -> None:
        """写**原始按键数据**（xterm 的 `onData` 直接给过来 ✓）"""
        proc = self.proc
        if proc is None or not self.alive():
            return
        try:
            text = str(data or '')
            if os.name == 'nt':
                proc.write(text)
            else:
                os.write(self._fd, text.encode('utf-8'))
        except Exception as error:                               # noqa: BLE001
            self._emit(f'⚠ 写入失败：{error!r}\r\n')

    def run_line(self, text: str) -> None:
        """把一整条命令**送进去执行**（`desk_terminal_run` 工具用 ✓）"""
        ending = '\r' if os.name == 'nt' else '\n'
        self.write(str(text or '') + ending)

    def resize(self, cols: int, rows: int) -> None:
        """改窗口尺寸（前端 `fit()` 之后发 ✓）"""
        try:
            self.cols = max(20, min(400, int(cols or self.cols)))
            self.rows = max(5, min(200, int(rows or self.rows)))
        except (TypeError, ValueError):
            return
        if not self.alive():
            return
        try:
            if os.name == 'nt':
                self.proc.setwinsize(self.rows, self.cols)
            else:
                self._set_posix_winsize()
        except Exception:                                        # noqa: BLE001
            ...

    def signal(self, kind: str = 'ctrl-c') -> None:
        """`ctrl-c` → 发给 PTY 中断（Windows 用 sendintr）；`stop` → 结束进程"""
        if str(kind) == 'stop' or not self.alive():
            self.stop()
            return
        proc = self.proc
        if os.name == 'nt' and proc is not None:
            try:
                sendintr = getattr(proc, 'sendintr', None)
                if callable(sendintr):
                    sendintr()
                    return
            except Exception:                                    # noqa: BLE001
                ...
        self.write('\x03')

    def alive(self) -> bool:
        proc = self.proc
        if proc is None:
            return False
        try:
            if os.name == 'nt':
                return bool(proc.isalive())
            return proc.poll() is None
        except Exception:                                        # noqa: BLE001
            return False

    def exit_code(self) -> Optional[int]:  # noqa: UP045
        proc = self.proc
        if proc is None:
            return None
        try:
            if os.name == 'nt':
                return int(proc.exitstatus)
            return proc.poll()
        except Exception:                                        # noqa: BLE001
            return None

    def restart(self) -> None:
        self.stop(quiet=True)
        try:
            self.start()
        except Exception as error:                               # noqa: BLE001
            self._emit(f'⚠ 重开失败：{error!r}\r\n')

    def stop(self, quiet: bool = False) -> None:
        proc = self.proc
        self.proc = None
        if proc is None:
            return
        try:
            if os.name == 'nt':
                proc.terminate()
            else:
                proc.terminate()
                proc.wait(timeout=3)
        except Exception:                                        # noqa: BLE001
            try:
                proc.kill()
            except Exception:                                    # noqa: BLE001
                ...
        try:
            if os.name != 'nt' and self._fd >= 0:
                os.close(self._fd)
        except Exception:                                        # noqa: BLE001
            ...
        self._fd = -1
        if not quiet:
            self._emit('（终端已关闭）\r\n')


def pty_available() -> bool:
    """这台机器能不能用**真 PTY**（Windows 要有 pywinpty ✓）"""
    if os.name != 'nt':
        try:
            import pty  # noqa: F401
            return True
        except Exception:                                        # noqa: BLE001
            return False
    try:
        import winpty  # noqa: F401
        return hasattr(winpty, 'PtyProcess')
    except Exception:                                            # noqa: BLE001
        return False


def create_terminal(desk, cwd: str = '', shell: str = '',
                    env: Optional[dict[str, str]] = None,  # noqa: UP045
                    cols: int = 80, rows: int = 24,
                    prefer_pty: bool = True) -> tuple[Any, bool]:
    """建一个终端会话：**真 PTY 优先**，不可用就自动退回管道版 ✓

    返回 ``(session, is_pty)`` —— `is_pty=False` 时前端用老的「行输入」UI ✓
    """
    if prefer_pty and pty_available():
        try:
            session = PtyTerminalSession(desk, cwd, shell, env, cols, rows)
            if session.start():
                return session, True
        except Exception as error:                               # noqa: BLE001
            try:
                desk.push({'type': 'terminal_output',
                           'text': f'（真终端不可用，切换兼容模式：{error!r}）'})
            except Exception:                                    # noqa: BLE001
                ...
    session = TerminalSession(desk, cwd, shell, env)
    session.start()
    return session, False


def open_system_terminal(cwd: str, shell: str = '') -> dict[str, Any]:
    """用**系统终端**打开目录（需要真 TUI 时的兜底 ✓）"""
    cwd = os.path.abspath(str(cwd or os.getcwd()))
    try:
        if os.name == 'nt':
            subprocess.Popen(['cmd', '/c', 'start', '', 'cmd', '/K'],
                             cwd=cwd, shell=False)
        else:
            subprocess.Popen([shell or os.environ.get('SHELL', 'bash')],
                             cwd=cwd)
    except Exception as error:                                   # noqa
        return {'ok': False, 'error': f'{error!r}'}
    return {'ok': True, 'cwd': cwd}


def python_env() -> dict[str, str]:
    """子进程默认环境：确保能 `import minibt`（编辑器的目录可能不在 path）✓"""
    root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    current = os.environ.get('PYTHONPATH', '')
    return {'PYTHONPATH': os.pathsep.join(
        [item for item in (root, current) if item])}


__all__ = ['TerminalSession', 'PtyTerminalSession', 'create_terminal',  # noqa
           'pty_available', 'default_shell', 'powershell_exe',  # noqa
           'open_system_terminal', 'python_env', 'MAX_LINES']  # noqa

if __name__ == '__main__':                                       # pragma: no cover
    print('terminal module', sys.version.split()[0])
