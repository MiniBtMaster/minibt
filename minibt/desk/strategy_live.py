"""策略**实盘 / 模拟盘常驻运行**（方案 C ✓）

desk 原来的「加到图表」只是*图上回放*（`strategy_runner.replay`）——
策略逻辑会跑、但**委托不会真的发出去**。这里补一个常驻运行器：

* 后台线程里跑 `Bt(live=True)`（minibt 自带的实盘循环：tick → 新 K 线 →
  `next()` → 下单），账号沿用 desk 已登录的**天勤账号**（快期模拟 / 实盘都行）；
* 策略的 `print` / 日志会转进 desk 的运行日志（`[策略实盘] …`）；
* 可以随时 `stop()`（置停止标志 + `bt.close()`）。

用法（Python）::

    desk.start_strategy_live(r'~/.minibt/personal/strategies/ma_reverse_test.py')
    desk.stop_strategy_live()

前端/CLI 对应命令：``strategy_live_start`` / ``strategy_live_stop``。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys as _sys
import threading
import time
from typing import Any, Optional


def _real_account(login: dict):
    """实盘账户（`TqAccount`）；信息不全返回 None（= 模拟盘）✓"""
    broker = str(login.get('broker') or '')
    account = str(login.get('account') or '')
    password = str(login.get('password') or '')
    if not (broker and account and password):
        return None
    try:
        from tqsdk import TqAccount
        return TqAccount(broker, account, password)
    except Exception:                                            # noqa
        return None


#: 策略实盘的"单实例锁"（多个 desk 进程同时跑 → 会重复下单 ✗）
LOCK_FILE = os.path.join(os.path.expanduser('~'), '.minibt',
                         'strategy_live.lock')


def _lock_owner() -> int:
    """锁文件里的 pid（0 = 没有锁 / 读不到）"""
    try:
        with open(LOCK_FILE, encoding='utf-8') as handle:
            return int((handle.read() or '0').strip() or 0)
    except (OSError, ValueError):
        return 0


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        import psutil                                   # 可选依赖 # noqa
        return psutil.pid_exists(pid)
    except Exception:                                    # noqa
        pass
    try:
        if os.name == 'nt':
            import subprocess
            out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}'],  # noqa
                                 capture_output=True, text=True, timeout=5)
            return str(pid) in (out.stdout or '')
        os.kill(pid, 0)
        return True
    except Exception:                                    # noqa
        return False


#: 子进程 → 父进程的计数行前缀（`live_runner` 每拍输出，父进程解析不刷日志）
_STATS_PREFIX = '@@MINIBT_LIVE_STATS@@'


class StrategyLive:
    """一个策略文件的实盘线程（**可以同时跑多个**：每个文件一个 ✓）

    每个实例 = 一个子进程（`live_runner`），互不影响；父进程用
    ``desk._strategy_lives``（`file -> StrategyLive`）统一管理。
    """

    def __init__(self, desk, file: str,
                 params: Optional[dict[str, Any]] = None,  # noqa
                 config: Optional[dict[str, Any]] = None):  # noqa
        self.desk = desk
        # ★ 统一成「绝对路径 + 正斜杠」：`_strategy_lives` 的 key、控制文件、
        #   子进程命令行用的都是同一个写法（Windows 上别混反斜杠 ✓）
        try:
            from . import live_control as _control
            self.file = _control.normalize(file) or str(file or '')
        except Exception:                                    # noqa
            self.file = str(file or '')
        self.params = dict(params or {})
        #: 运行开关（策略管理弹窗里可改；子进程读同一个控制文件 ✓）
        self.next_on_new_bar = True
        self.run_next = True
        for key in ('next_on_new_bar', 'run_next'):
            if isinstance(config, dict) and key in config:
                setattr(self, key, bool(config[key]))
        #: 状态变化回调（父进程推 `strategy_live` 补丁用 ✓）
        self.on_change = None
        self.thread: Optional[threading.Thread] = None  # noqa
        self.stop_flag = threading.Event()
        self.error = ''
        self.started_at = 0.0
        self._bt = None
        #: 子进程句柄（`stop()` 直接 terminate ✓）
        self._proc = None
        #: 崩了是否自动重启（默认**不重启**，更安全 ✓）
        self.retry = False
        #: 已自动重启次数（上限 `MAX_RETRIES`）
        self.restarts = 0
        #: 账号（从 desk 记住的登录信息里取）
        self.user = ''
        self.password = ''
        self.real = False
        #: 账户页当前选中的账户（快期模拟 / 实盘）
        self.account_index = 0
        self.account_label = ''
        self.account_real = False
        self.broker = ''
        self.account = ''
        self.trade_password = ''
        #: 已**真正执行**的 `next` 次数（策略实盘日志里能看到 ✓）
        self._bars = 0
        #: `next` 被**调用**的次数（含被门控挡掉的，用于排查 ✓）
        self._calls = 0
        #: 正在异步停止（子进程 terminate 后由后台 reaper 收尾）✓
        self._stopping = False
        self._notified_error = ''

    # ------------------------------------------------------------ 状态
    @property
    def running(self) -> bool:
        # 用户点了停止（stop_flag 已置）→ 立即视为「不在运行」，
        # 不等子进程退出（退出清理在后台 reaper / _run 线程里做 ✓）
        return bool(self.thread and self.thread.is_alive()
                    and not self.stop_flag.is_set())

    @property
    def stopping(self) -> bool:
        """是否正在异步停止上一个子进程（防止重复 start → 双进程下单）✓"""
        return bool(self._stopping and self.thread
                    and self.thread.is_alive())

    def status(self) -> dict[str, Any]:
        proc = self._proc
        return {
            'file': self.file,
            'name': os.path.splitext(os.path.basename(self.file))[0],
            'running': self.running,
            'pid': int(getattr(proc, 'pid', 0) or 0),
            'next_on_new_bar': bool(self.next_on_new_bar),
            'run_next': bool(self.run_next),
            'retry': bool(self.retry),
            'restarts': int(self.restarts),
            'error': self.error,
            'stopping': bool(self.stopping),
            'account': self.account_label,
            'account_real': bool(self.account_real),
            'seconds': round(time.monotonic() - self.started_at, 1)
            if self.started_at else 0,
            'calls': int(self._calls),
            'bars': int(self._bars),
        }

    # ------------------------------------------------------------ 开/关
    def start(self) -> dict[str, Any]:
        if self.running:
            return self.status()
        if self.stopping:
            self.error = '正在停止上一个实盘进程，请稍候再启动'
            return self.status()
        if not self.file or not os.path.isfile(self.file):
            self.error = f'策略文件不存在：{self.file}'
            return self.status()
        # ★ 全局交易开关：allow_trading=False / 未接交易接口时不允许启动
        if not bool(getattr(self.desk, 'trading', True)):
            self.error = '当前禁止交易（allow_trading=False / 未接交易接口）'
            self._log(self.error, 'warning')
            return self.status()
        # ★ 只允许**一个进程**跑策略实盘：否则关掉窗口但进程还在 →
        #   多个实例同时下单（用户实测"关了还在下单"✗）
        owner = _lock_owner()
        if owner and owner != os.getpid() and _pid_alive(owner):
            self.error = (f'已有 desk 进程（PID {owner}）在跑策略实盘 → '
                          '先停止它（或结束该进程）再启动')
            self._log(self.error, 'error')
            return self.status()
        # 账号：从 desk 记住的登录信息取（子进程通过 env 拿到 ✓）
        try:
            from . import user_prefs as _prefs
            login = dict(_prefs.login().get('futures') or {})
        except Exception:                                    # noqa
            login = {}
        login.update(dict(getattr(self.desk, '_login_futures', {}) or {}))
        self.user = str(login.get('username') or login.get('user')
                        or login.get('account') or '')
        self.password = str(login.get('password') or '')
        # ★ 环境变量兜底（无界面的 headless / CI 用法 ✓）
        if not self.user:
            self.user = str(os.environ.get('MINIBT_TQ_USER') or '')
        if not self.password:
            self.password = os.environ.get('MINIBT_TQ_PASSWORD') or ''
        self.broker = str(login.get('broker') or '')
        self.account = str(login.get('account') or '')
        self.trade_password = str(login.get('trade_password') or '')
        # ★ 快期模拟（TqKq）**同样**需要快期账号 auth（tqsdk 的硬要求：
        #   `TqApi` 没有 auth 直接抛「请输入 auth（快期账户）参数」）——
        #   所以没登录就先说清楚，不用等子进程崩一次 ✓
        if not (self.user and self.password):
            self.error = ('缺少天勤（快期）账号 / 密码：先在 desk「登录」里登录'
                          '快期账号（快期模拟 TqKq 也需要 auth，不是只有实盘才要）')
            self._log(self.error, 'warning')
            return self.status()
        # ★ 账户页当前选择：模拟 / 实盘（不再固定看 prefs.real）
        try:
            view = self.desk.account_view()
            labels = view.labels()
            self.account_index = int(view.index)
            self.account_label = labels[self.account_index] if labels else ''
            current = view.current()
            from .accounts import account_is_real
            self.account_real = bool(account_is_real(current))
        except Exception:                                    # noqa
            self.account_index = 0
            self.account_label = ''
            self.account_real = bool(login.get('real'))
        self.real = bool(self.account_real)
        try:
            os.makedirs(os.path.dirname(LOCK_FILE), exist_ok=True)
            with open(LOCK_FILE, 'w', encoding='utf-8') as handle:
                handle.write(str(os.getpid()))
        except OSError:
            pass
        # ★ 运行开关 → 控制文件（子进程每个 tick 读一次 ✓）
        try:
            from . import live_control
            live_control.write(self.file, {
                'next_on_new_bar': self.next_on_new_bar,
                'run_next': self.run_next,
            })
        except Exception:                                    # noqa
            pass
        self.stop_flag.clear()
        self._stopping = False
        self._notified_error = ''
        self.error = ''
        self.started_at = time.monotonic()
        self.thread = threading.Thread(target=self._run, daemon=True,
                                       name='desk-strategy-live')
        self.thread.start()
        return self.status()

    def stop(self) -> dict[str, Any]:
        """**非阻塞**停止：置停止标志 + terminate；等待/收尾放后台 ✓

        以前在命令处理（GUI 主线程）里同步 `proc.wait(3s) + thread.join(3s)`
        → 停策略 / 关页面时界面会卡住最多 6 秒（多个策略逐个叠加）。
        现在主线程只做 terminate（立即返回），进程退出由 reaper 线程收尾；
        关闭程序走 `stop_wait()` 确保子进程确实结束 ✓
        """
        return self._stop(wait=False)

    def stop_wait(self, timeout: float = 3.0) -> dict[str, Any]:
        """阻塞版停止（程序关闭 / 切账户重启用；超时后强杀并返回）✓"""
        return self._stop(wait=True, timeout=timeout)

    def _stop(self, *, wait: bool = False,
              timeout: float = 3.0) -> dict[str, Any]:
        self.stop_flag.set()          # 先置标志：不再接收日志 / 不再推进 ✓
        self._stopping = True
        proc = self._proc
        thread = self.thread
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:                                    # noqa: BLE001
                ...
        if wait:
            self._finish_stop(proc, thread, timeout=timeout)
        elif ((thread is not None and thread.is_alive())
              or (proc is not None and proc.poll() is None)):
            # 别在 GUI 主线程等：后台线程负责 wait/kill + join ✓
            threading.Thread(
                target=self._reap_stop, args=(proc, thread),
                name='desk-strategy-live-stop', daemon=True).start()
        else:
            self._stopping = False
            self.thread = None
            self._proc = None
            self._bt = None
            self._release_lock()
        self._log(f'已停止（不再下单 ✓）｜next 调用 {self._calls} 次、'
                  f'实际执行 {self._bars} 次')
        return self.status()

    def _finish_stop(self, proc, thread, *, timeout: float = 3.0) -> None:
        # 先让 `_run_once` 线程自己收尾（它负责 wait/日志/on_change），
        # 避免两个线程同时对同一个 Popen 调 `wait()` 触发 ChildProcessError ✓
        if (thread is not None and thread.is_alive()
                and thread is not threading.current_thread()):
            try:
                thread.join(timeout=max(0.1, float(timeout)))
            except Exception:                                    # noqa: BLE001
                ...
        if (proc is not None and proc.poll() is None
                and (thread is None or not thread.is_alive())):
            try:
                proc.wait(timeout=1.0)
            except Exception:                                    # noqa: BLE001
                ...
        if thread is not None and thread.is_alive():
            # 线程卡住（tqsdk close 不返回）→ 强杀子进程再等一小会儿
            if proc is not None and proc.poll() is None:
                try:
                    proc.kill()
                except Exception:                                # noqa: BLE001
                    ...
            try:
                thread.join(timeout=1.0)
            except Exception:                                    # noqa: BLE001
                ...
        alive = bool(thread is not None and thread.is_alive())
        self._stopping = alive
        if not alive:
            self.thread = None
            self._proc = None
            self._bt = None
            self._release_lock()

    def _reap_stop(self, proc, thread) -> None:
        """后台收尾：等 `_run_once` 线程退出；超时强杀子进程，不阻塞 GUI ✓"""
        try:
            if (thread is not None and thread.is_alive()
                    and thread is not threading.current_thread()):
                try:
                    thread.join(timeout=2.0)
                except Exception:                                # noqa: BLE001
                    ...
            if (proc is not None and proc.poll() is None
                    and (thread is None or not thread.is_alive())):
                try:
                    proc.wait(timeout=0.5)
                except Exception:                                # noqa: BLE001
                    ...
            if thread is not None and thread.is_alive():
                if proc is not None and proc.poll() is None:
                    try:
                        proc.kill()
                    except Exception:                            # noqa: BLE001
                        ...
                try:
                    thread.join(timeout=1.0)
                except Exception:                                # noqa: BLE001
                    ...
            alive = bool(thread is not None and thread.is_alive())
            self._stopping = alive
            if not alive:
                if self.thread is thread:
                    self.thread = None
                self._proc = None
                self._bt = None
                self._release_lock()
        except Exception:                                        # noqa: BLE001
            ...

    def _release_lock(self) -> None:
        """释放单实例锁（只删自己的锁，避免误删别的 desk 进程 ✓）

        ★ 同一个 desk 里可以同时跑**多个**策略实盘 → 还有别的在跑就不能删，
        否则第二个 desk 进程会以为没人在跑（重复下单 ✗）。
        """
        others = [item for item in
                  (getattr(self.desk, '_strategy_lives', {}) or {}).values()
                  if item is not self and getattr(item, 'running', False)]
        if others:
            return
        if _lock_owner() != os.getpid():
            return
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass

    # ------------------------------------------------------------ 子进程体
    def _log(self, text: str, level: str = 'info') -> None:
        try:
            self.desk.push_log(f'[策略实盘] {text}', level)
        except Exception:                                        # noqa
            print(f'[策略实盘] {text}', flush=True)

    def _run(self) -> None:
        """起一个**子进程**跑 `Bt(live=True)`（P206 ✓）

        线程里跑 `Bt.run(live=True)` 会把解释器卡住（tqsdk asyncio + 全局锁）
        → 主线程被挡、停不下来、关了界面还在下单 ✗
        子进程版：停止 = `terminate()`（进程级，一定停得掉），日志逐行回传 ✓
        """
        try:
            while not self.stop_flag.is_set():
                self._run_once()
                if self.stop_flag.is_set() or not self.retry:
                    break
                if self.restarts >= self.MAX_RETRIES:
                    self._log(f'已自动重启 {self.restarts} 次，停止重试',
                              'warning')
                    break
                self.restarts += 1
                self._log(f'子进程异常退出 → {self.RETRY_DELAY:.0f} 秒后第 '
                          f'{self.restarts}/{self.MAX_RETRIES} 次自动重启',
                          'warning')
                for _ in range(int(self.RETRY_DELAY * 10)):
                    if self.stop_flag.is_set():
                        return
                    time.sleep(0.1)
        finally:
            self._stopping = False
            # ★ 子进程自然退出 / 重启上限到 / 启动失败 → 锁都要清掉，
            #   否则下一次启动会被残留的 PID 锁挡住 ✓
            self._release_lock()
            # ★ 通知父进程刷「策略管理 / 停止实盘」状态（以前只在启动时推
            #   一次 → 子进程崩了界面还显示"运行中" ✗）
            try:
                if callable(self.on_change):
                    self.on_change()
            except Exception:                                # noqa
                pass

    #: 自动重启上限 / 间隔（`retry=True` 时才用 ✓）
    MAX_RETRIES = 3
    RETRY_DELAY = 3.0

    def _run_once(self) -> None:
        """起一次子进程（崩了由 `_run` 决定是否重启 ✓）"""
        self.error = ''
        self._log(f'启动：{os.path.basename(self.file)}'
                  f'（天勤{"实盘" if self.real else "快期模拟"}'
                  f'{" · " + self.account_label if self.account_label else ""}）')
        env = dict(os.environ)
        env['PYTHONIOENCODING'] = 'utf-8'
        env['PYTHONUNBUFFERED'] = '1'
        env['MINIBT_TQ_USER'] = self.user
        env['MINIBT_TQ_PASSWORD'] = self.password
        # ★ 子进程固定构造 [TqKq, TqAccount]；UI 的 account_index 可能来自
        #   另一套列表（Python API 只建了一个实盘账户 → index=0），
        #   直接把 UI 下标传过去会把实盘策略跑到快期模拟 ✗
        child_index = 1 if self.real else 0
        env['MINIBT_TQ_ACCOUNT_INDEX'] = str(child_index)
        env['MINIBT_TQ_BROKER'] = self.broker
        env['MINIBT_TQ_ACCOUNT'] = self.account
        env['MINIBT_TQ_TRADE_PASSWORD'] = self.trade_password
        # ★ 策略参数覆盖（编辑器 / Python API 传入）→ 子进程 addstrategy(params=)
        if self.params:
            try:
                env['MINIBT_LIVE_PARAMS'] = json.dumps(
                    self.params, ensure_ascii=False, default=str)
            except Exception:                                # noqa: BLE001
                ...
        cmd = [_sys.executable, '-u', '-m', 'minibt.desk.live_runner',
               '--file', self.file, '--account-index', str(child_index)]
        if self.real:
            cmd.append('--real')
        try:
            self._proc = subprocess.Popen(
                cmd, cwd=os.path.dirname(os.path.dirname(
                    os.path.dirname(os.path.abspath(__file__)))) or None,
                env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace', bufsize=1,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except Exception as error:                               # noqa
            self.error = f'启动子进程失败：{type(error).__name__}: {error}'
            self._log(self.error, 'error')
            return
        self._log(f'子进程 PID {self._proc.pid} 已启动')
        pending_lines: list[str] = []
        flushed_at = time.monotonic()

        def flush_lines() -> None:
            nonlocal flushed_at
            if not pending_lines:
                return
            self._emit_child_lines(pending_lines)
            pending_lines.clear()
            flushed_at = time.monotonic()

        try:
            assert self._proc.stdout is not None
            for line in self._proc.stdout:
                text = (line or '').rstrip()
                if not text:
                    continue
                if self.stop_flag.is_set():
                    break
                # ★ 子进程统计行（不刷到运行日志，只更新 stop 摘要 ✓）
                if text.startswith(_STATS_PREFIX):
                    self._apply_stats_line(text)
                    continue
                pending_lines.append(text)
                now = time.monotonic()
                if len(pending_lines) >= 32 or now - flushed_at >= 0.08:
                    flush_lines()
            flush_lines()
            self._proc.wait(timeout=5)
        except Exception as error:                               # noqa
            flush_lines()
            if not self.stop_flag.is_set():
                self.error = f'{type(error).__name__}: {error}'
        finally:
            flush_lines()
            code = None
            try:
                code = self._proc.poll() if self._proc else None
            except Exception:                                    # noqa
                code = None
            self._kill()
            if self.stop_flag.is_set():
                self._log('子进程已结束（不再下单 ✓）')
            else:
                if code not in (0, None):
                    self.error = f'子进程退出（code={code}）'
                self._log(f'子进程退出（code={code}）', 'warning')

    def _apply_stats_line(self, text: str) -> None:
        try:
            payload = json.loads(str(text or '')[len(_STATS_PREFIX):].strip())
            if isinstance(payload, dict):
                if 'calls' in payload:
                    self._calls = max(0, int(payload.get('calls') or 0))
                if 'executed' in payload:
                    self._bars = max(0, int(payload.get('executed') or 0))
        except Exception:                                        # noqa: BLE001
            ...

    def _emit_child_lines(self, lines: list[str]) -> None:
        """合并子进程输出：高频 print 不逐行 push 补丁（避免主线程刷日志卡）✓"""
        lines = [str(item) for item in (lines or []) if str(item or '').strip()]
        if not lines:
            return
        if len(lines) > 16:
            text = '\n'.join(lines[:16]) + f'\n…（其余 {len(lines) - 16} 行已合并）'
        else:
            text = '\n'.join(lines)
        self._log(text)

    def _kill(self) -> None:
        """结束子进程（进程级，一定停得掉 ✓）"""
        proc = self._proc
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except Exception:                                # noqa
                    proc.kill()
        except Exception:                                        # noqa
            pass
        self._proc = None

    @staticmethod
    def _safe_close(bt) -> None:
        try:
            bt.close()
        except Exception:                                    # noqa
            pass
