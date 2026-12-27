"""极简 LSP 服务（**自研，零第三方依赖**）：jedi 提供智能 + 手写 WebSocket。

为什么不用 `jedi-language-server` / `pylsp`？
  * 它们要额外装包（`pygls` 等），desk 是**离线可用**的产品，不能指望用户联网装；
  * 我们只要 LSP 里很小的一个子集：**补全 / 悬停 / 跳转定义 / 引用 / 签名 / 诊断**，
    这些 jedi + `compile()` 就能给，自己实现反而更可控 ✓

结构：

```
CM6 (codemirror-languageserver)
   │  ws://127.0.0.1:<port>
   ▼
LspService（本文件）
   ├─ _WSConnection  手写 WebSocket（握手 / 掩码 / 分片 / ping-pong）
   └─ _LanguageEngine  jedi 补全 / 悬停 / 定义 / 引用 / 签名 + compile 诊断
```

设计要点：
  * **只监听 127.0.0.1**，随机端口，`allow_reuse_address`；
  * 一个连接一个线程（编辑器只开一个连接）；
  * 文档内容保存在内存里（`didOpen` / `didChange` 全量同步），
    jedi 每次请求现建 `Script`（几毫秒），不做常驻缓存，避免脏数据；
  * 诊断用 `compile()`：语法错误 → `severity=1`，带行列 ✓
  * 位置换算：LSP 是 0 基 + **UTF-16 code unit**，jedi 是 1 基行 + 0 基字符，
    这里统一走 `_to_lsp` / `_from_lsp`（中文注释也不会错位 ✓）。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import socketserver
import struct
import sys
import threading
import traceback
from typing import Any, Optional

try:                                                     # jedi 是可选依赖
    import jedi
except Exception:                                        # noqa: BLE001
    jedi = None

#: WebSocket 握手用的固定 GUID（RFC 6455）
_WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'

#: jedi 的 `name.type` → LSP `CompletionItemKind`
_KIND = {
    'module': 9, 'class': 7, 'function': 3, 'method': 2, 'instance': 6,
    'param': 6, 'property': 10, 'statement': 15, 'keyword': 14, 'path': 17,
}

#: 最多返回多少条补全（jedi 有时给几百条）
MAX_COMPLETIONS = 200

#: ruff 可执行文件路径缓存（找不到就是 None，只探一次 ✓）
_RUFF_EXE: Optional[str] = None  # noqa: UP045
_RUFF_PROBED = False


def _ruff_exe() -> Optional[str]:  # noqa: UP045
    """找 `ruff`（PATH / 同目录）；没有就返回 None ✓"""
    global _RUFF_EXE, _RUFF_PROBED
    if _RUFF_PROBED:
        return _RUFF_EXE
    _RUFF_PROBED = True
    import shutil
    try:
        _RUFF_EXE = shutil.which('ruff')
    except Exception:                                        # noqa: BLE001
        _RUFF_EXE = None
    return _RUFF_EXE


def _env_seconds(name: str, default: float,
                  low: float = 0.2, high: float = 60.0) -> float:
    """读取环境变量里的超时秒数（非法值 / 越界自动钳制 ✓）"""
    try:
        value = float(os.environ.get(name, default))
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


# --------------------------------------------------------------------- 工具
def _to_lsp(text: str, line: int, column: int) -> tuple[int, int]:
    """jedi 位置（1 基行 / 0 基字符）→ LSP 位置（0 基行 / UTF-16 列）"""
    lines = text.splitlines() or ['']
    index = max(0, min(len(lines) - 1, int(line) - 1))
    raw = lines[index] if lines else ''
    col = max(0, min(len(raw), int(column)))
    return index, len(raw[:col].encode('utf-16-le')) // 2


def _from_lsp(text: str, line: int, character: int) -> tuple[int, int]:
    """LSP 位置 → jedi 位置（1 基行 / 0 基字符）"""
    lines = text.splitlines() or ['']
    index = max(0, min(len(lines) - 1, int(line)))
    raw = lines[index] if lines else ''
    # UTF-16 列 → 字符列
    count = 0
    col = 0
    for char in raw:
        if count >= character:
            break
        count += 2 if len(char.encode('utf-16-le')) > 2 else 1
        col += 1
    return index + 1, col


def _active_parameter(text: str, line: int, character: int) -> int:
    """根据光标前的代码计算当前参数序号（用于 signatureHelp 高亮 ✓）"""
    row, col = _from_lsp(text, line, character)
    lines = text.split('\n')
    if row < 1 or row > len(lines):
        return 0
    before = lines[row - 1][:col]
    depth = 0
    commas = 0
    for ch in reversed(before):
        if ch in ')]}':
            depth += 1
        elif ch in '([{':
            if depth == 0:
                return commas if ch == '(' else 0
            depth -= 1
        elif ch == ',' and depth == 0:
            commas += 1
        elif ch in ';\n':
            return 0
    return 0


def _apply_range_change(text: str, region: dict, piece: str) -> str:
    """把 LSP 的**增量**改动应用到文本（0 基行 / UTF-16 列 ✓）"""
    start = (region.get('start') or {})
    end = (region.get('end') or {})
    lines = text.split(chr(10))

    def offset(pos) -> int:
        row = max(0, min(int(pos.get('line') or 0), max(0, len(lines) - 1)))
        col = max(0, int(pos.get('character') or 0))
        prefix = sum(len(ln) + 1 for ln in lines[:row])
        return min(len(text), prefix + min(col, len(lines[row])))

    begin = offset(start)
    finish = max(begin, offset(end))
    return text[:begin] + piece + text[finish:]


def _symbol(name: str, kind: int, node, depth: int) -> dict[str, Any]:
    """ast 节点 → LSP DocumentSymbol（带 range / selectionRange ✓）"""
    start = max(0, int(getattr(node, 'lineno', 1)) - 1)
    end = max(start, int(getattr(node, 'end_lineno', start + 1)) - 1)
    col = int(getattr(node, 'col_offset', 0))
    return {
        'name': str(name),
        'kind': kind,
        'depth': depth,
        'range': {'start': {'line': start, 'character': col},
                  'end': {'line': end, 'character': 0}},
        'selectionRange': {'start': {'line': start, 'character': col},
                           'end': {'line': start,
                                   'character': col + len(str(name))}},
    }


def _uri_to_path(uri: str) -> str:
    text = str(uri or '')
    if text.startswith('file://'):  # noqa: FURB188
        text = text[7:]
    if text.startswith('/') and len(text) > 2 and text[2] == ':':
        text = text[1:]                        # /C:/xxx → C:/xxx
    return os.path.normpath(text)


def _path_to_uri(path: str) -> str:
    real = os.path.abspath(path)
    if os.name == 'nt':
        return 'file:///' + real.replace('\\', '/')
    return 'file://' + real.replace('\\', '/')


def available() -> dict[str, Any]:
    """jedi 在不在？给前端显示状态用 ✓"""
    version = getattr(jedi, '__version__', '') if jedi is not None else ''
    return {'ok': jedi is not None, 'jedi': version,
            'reason': '' if jedi is not None
            else '缺少 jedi（pip install jedi）'}


# ------------------------------------------------------------------ WebSocket
class _WSConnection:
    """一条 WebSocket 连接（只支持文本帧 + 分片 + ping/pong ✓）"""

    def __init__(self, sock: socket.socket, rfile):
        self.sock = sock
        self.rfile = rfile
        self.closed = False
        self._lock = threading.Lock()

    # ---- 握手
    def handshake(self) -> bool:
        try:
            data = b''
            while b'\r\n\r\n' not in data:
                chunk = self.rfile.read(1)
                if not chunk:
                    return False
                data += chunk
                if len(data) > 65536:
                    return False
            text = data.decode('latin-1')
            key = ''
            for line in text.split('\r\n'):
                if line.lower().startswith('sec-websocket-key:'):
                    key = line.split(':', 1)[1].strip()
                    break
            if not key:
                return False
            accept = base64.b64encode(hashlib.sha1(
                (key + _WS_GUID).encode('latin-1')).digest()).decode('latin-1')
            self.sock.sendall(
                ('HTTP/1.1 101 Switching Protocols\r\n'
                 'Upgrade: websocket\r\n'
                 'Connection: Upgrade\r\n'
                 f'Sec-WebSocket-Accept: {accept}\r\n\r\n').encode('latin-1'))
            return True
        except OSError:
            return False

    # ---- 读
    def _read_exact(self, count: int) -> bytes:
        data = b''
        while len(data) < count:
            chunk = self.rfile.read(count - len(data))
            if not chunk:
                raise ConnectionError('closed')
            data += chunk
        return data

    def read_message(self) -> Optional[str]:  # noqa: UP045
        """读到一条完整文本消息；连接关闭返回 None"""
        buffer = b''
        while True:
            head = self._read_exact(2)
            first, second = head[0], head[1]
            opcode = first & 0x0F
            fin = bool(first & 0x80)
            masked = bool(second & 0x80)
            length = second & 0x7F
            if length == 126:
                length = struct.unpack('>H', self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack('>Q', self._read_exact(8))[0]
            mask = self._read_exact(4) if masked else b''
            payload = self._read_exact(length) if length else b''
            if mask:
                payload = bytes(value ^ mask[i % 4]
                                for i, value in enumerate(payload))
            if opcode == 0x8:                       # close
                return None
            if opcode == 0x9:                       # ping → pong
                self.send_frame(payload, opcode=0xA)
                continue
            if opcode == 0xA:                       # pong
                continue
            buffer += payload
            if fin:
                try:
                    return buffer.decode('utf-8')
                except UnicodeDecodeError:
                    return buffer.decode('utf-8', 'replace')

    # ---- 写
    def send_frame(self, payload: bytes, opcode: int = 0x1) -> None:
        if self.closed:
            return
        header = bytearray([0x80 | opcode])
        size = len(payload)
        if size < 126:
            header.append(size)
        elif size < 65536:
            header.append(126)
            header += struct.pack('>H', size)
        else:
            header.append(127)
            header += struct.pack('>Q', size)
        try:
            with self._lock:
                self.sock.sendall(bytes(header) + payload)
        except OSError:
            self.closed = True

    def send_json(self, payload: dict[str, Any]) -> None:
        self.send_frame(json.dumps(
            payload, ensure_ascii=False).encode('utf-8'))

    def close(self) -> None:
        self.closed = True
        try:
            self.send_frame(b'', opcode=0x8)
        except OSError:
            ...
        try:
            self.sock.close()
        except OSError:
            ...


# --------------------------------------------------------------------- 引擎
def find_repo_roots(start: str, depth: int = 6) -> list[str]:
    """从 ``start`` 往上找**源码仓库根**（含 ``minibt/__init__.py`` 的目录）✓

    为什么需要：仓库可以**搬家 / 改名**（如 ``pylightcharts`` → ``owen``），
    而 desk 进程里已导入的 ``minibt.__file__`` 可能还指向老位置（或指向装好的旧版）。
    只靠 ``sys.modules`` 不够稳 —— 直接从「正在编辑的文件」往上走一层层看，
    找到带 ``minibt/__init__.py`` 的目录就给编辑器用 ✓

    :param start: 起点（一般是文件所在目录 / 工作区目录）
    :param depth: 最多往上几层（默认 6，足够 ``…/owen/tutorials/basic/x.py``）
    """
    found: list[str] = []
    current = str(start or '').strip()
    if not current:
        return found
    try:
        current = os.path.abspath(os.path.expanduser(current))
    except Exception:                                        # noqa: BLE001
        return found
    if os.path.isfile(current):
        current = os.path.dirname(current)
    for _ in range(max(1, int(depth)) + 1):
        if os.path.isdir(current):
            for name in ('minibt', 'pylightcharts'):
                marker = os.path.join(current, name, '__init__.py')
                if os.path.isfile(marker) and current not in found:
                    found.append(current)
                    break
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return found


def normalize_minibt_path(raw: object) -> str:
    """用户填的路径 → 应该放进 ``sys.path`` 的那个目录（无效则 ``''``）✓

    两种写法都认（用户不用纠结填哪一层）：

    * 仓库根：``C:/.../owen``（里面有 ``minibt/__init__.py``）；
    * 包目录：``C:/.../owen/minibt``（自己就是那个包）。
    """
    text = str(raw or '').strip().strip('"').strip("'")
    if not text:
        return ''
    try:
        path = os.path.abspath(os.path.expanduser(text))
    except Exception:                                        # noqa: BLE001
        return ''
    if not os.path.isdir(path):
        return ''
    # 填的是包目录本身（`.../minibt/__init__.py` 存在）→ 用它的上一层
    if os.path.isfile(os.path.join(path, '__init__.py')) and os.path.basename(path) == 'minibt':
        return os.path.dirname(path)
    if os.path.isfile(os.path.join(path, 'minibt', '__init__.py')):
        return path
    # 仓库根就叫别的名字？只要子目录里有 minibt 包也认
    try:
        for name in os.listdir(path):
            if os.path.isfile(os.path.join(path, name, 'minibt',
                                           '__init__.py')):
                return os.path.join(path, name)
    except Exception:                                        # noqa: BLE001
        ...
    return ''


def editor_sys_path(*extra: str, override: str = '') -> list[str]:
    """编辑器（jedi）用的 ``sys.path`` —— **显式**给，别指望 jedi 自己猜 ✓

    为什么要自己拼：
      * jedi 默认环境（``SameEnvironment``）是在**子进程**里算 ``sys.path`` 的，
        "运行时往 sys.path 里 insert 的路径"它**看不到**（jedi 文档原话：
        *Does not include potential modifications from e.g. appending to sys.path*）；
      * 所以「用源码跑 desk、minibt 没装进 site-packages」时，编辑器里
        ``minibt.`` 的补全 / 悬停全是空的（用户实测 2026-10-31 ✗），
        而当前文件里定义的名字却有 —— 因为那不需要 import；
      * 装进 site-packages 的用户本来是正常的（site-packages 一直在 sys.path），
        但把源码路径也带上，两种方式都稳 ✓。

    顺序：**源码仓库根**（``minibt`` / ``pylightcharts`` 包目录的上一层，
    含「从被编辑文件往上找到的那份」）→ 进程 ``sys.path`` → 调用方给的目录
    （文件所在目录 / 工作区）→ ``PYTHONPATH`` → 用户 site-packages。
    只保留真实存在的目录，去重。

    :param extra: 文件所在目录 / 工作区目录（可以多个）
    """
    paths: list[str] = []

    def add(value: object) -> None:
        text = str(value or '').strip()
        if not text:
            return
        if text in ('.', './'):
            text = os.getcwd()
        try:
            full = os.path.abspath(os.path.expanduser(text))
        except Exception:                                    # noqa: BLE001
            return
        if os.path.isdir(full) and full not in paths:
            paths.append(full)

    # ⓪ **用户手填的 minibt 路径**（设置 → 个性化 → 编辑器；排最前，最优先 ✓）
    custom = normalize_minibt_path(override)
    if custom:
        add(custom)

    # ① **从被编辑文件 / 工作区往上找的仓库根**（最准：仓库搬家 / 改名也能跟 ✓）
    for item in extra:
        for root in find_repo_roots(item):
            add(root)

    # ② minibt / pylightcharts 的**源码仓库根**（包目录的上一层）
    #    必须排在 sys.path 前面：机器上可能装着一个**旧版** minibt（site-packages），
    #    源码跑 desk 时编辑器应该按**当前代码**给补全 / 悬停 ✓
    import importlib.util as _util
    for name in ('minibt', 'pylightcharts'):
        origin = ''
        module = sys.modules.get(name)
        origin = str(getattr(module, '__file__', '') or '')
        if not origin:
            try:
                spec = _util.find_spec(name)
                origin = str(getattr(spec, 'origin', '') or '')
            except Exception:                                # noqa: BLE001
                origin = ''
        if origin and origin.endswith(('.py', '.pyc')):
            add(os.path.dirname(os.path.dirname(origin)))

    # ③ 进程自己的 sys.path（装了 minibt → site-packages 在这里 ✓）
    for entry in list(sys.path):
        add(entry or os.getcwd())

    # ④ 调用方给的目录（工作区 / 文件所在目录）
    for item in extra:
        add(item)

    # ⑤ PYTHONPATH（VS Code 扩展 / 命令行常这么传）
    for entry in str(os.environ.get('PYTHONPATH') or '').split(os.pathsep):
        add(entry)

    # ⑥ 用户 site-packages（pip install --user）
    try:
        import site
        user_site = site.getusersitepackages()
        for entry in ([user_site] if isinstance(user_site, str)
                      else list(user_site or [])):
            add(entry)
    except Exception:                                        # noqa: BLE001
        ...

    return paths


def _editor_environment(sys_path: list[str]):
    """把上面那份 sys_path **喂给 jedi**（``InterpreterEnvironment`` 子类）✓

    用 ``InterpreterEnvironment``（进程内推断，不启子进程）而不是默认的
    ``SameEnvironment``：后者的 ``get_sys_path()`` 是子进程算出来的快照，
    看不到我们在运行时补的源码路径 ✗。
    """
    if jedi is None:
        return None
    try:
        base = getattr(jedi, 'InterpreterEnvironment', None)
        if base is None:                                     # 老版本 jedi
            return jedi.get_default_environment()
        paths = list(sys_path)

        # type: ignore[misc]
        class _EditorEnvironment(base):
            def get_sys_path(self):
                return list(paths)

        return _EditorEnvironment()
    except Exception:                                        # noqa: BLE001
        try:
            return jedi.get_default_environment()
        except Exception:                                    # noqa: BLE001
            return None


class _LanguageEngine:
    """jedi + compile 提供 LSP 的几项能力 ✓"""

    def __init__(self, root: str = '', minibt_path: str = ''):
        self.root = root or os.getcwd()
        try:
            self.project = jedi.Project(self.root) if jedi else None
        except Exception:                                    # noqa: BLE001
            self.project = None
        #: 用户手填的 minibt 路径（设置 → 个性化 → 编辑器；空 = 不启用 ✓）
        self.minibt_override: str = normalize_minibt_path(minibt_path)
        #: 编辑器用的 sys.path（``minibt`` 源码 / site-packages 都覆盖 ✓）
        self.sys_path: list[str] = editor_sys_path(
            self.root, override=self.minibt_override)
        self.environment = _editor_environment(self.sys_path)
        #: 最近一次诊断是否发生 ruff 超时（前端可见的降级信息用 ✓）
        self.ruff_timed_out = False
        self.ruff_skip_reason = ''

    def refresh_paths(self, *extra: str) -> None:
        """工作区 / 文件目录变了 → 重新拼 sys.path（幂等）✓"""
        paths = editor_sys_path(self.root, *extra,
                                override=self.minibt_override)
        if paths != self.sys_path:
            self.sys_path = paths
            self.environment = _editor_environment(paths)

    def set_minibt_path(self, raw: str = '') -> None:
        """设置页改了「minibt 路径」→ 立刻重建 sys.path（空 = 取消）✓"""
        self.minibt_override = normalize_minibt_path(raw)
        self.sys_path = editor_sys_path(self.root,
                                        override=self.minibt_override)
        self.environment = _editor_environment(self.sys_path)

    def _script(self, text: str, path: str):
        if jedi is None:
            return None
        # 文件还没落盘（新建 / 未保存）→ 不传 path，jedi 直接吃内存里的代码 ✓
        use_path = path if (path and os.path.isfile(path)) else None
        if use_path:
            self.refresh_paths(os.path.dirname(str(use_path)))
        try:
            return jedi.Script(code=text, path=use_path,
                               project=self.project,
                               environment=self.environment)
        except TypeError:                                    # 老版本签名
            try:
                return jedi.Script(code=text, path=use_path,
                                   project=self.project)
            except Exception:                                # noqa: BLE001
                return None
        except Exception:                                    # noqa: BLE001
            return None

    # ---- 诊断
    def diagnostics(self, text: str, path: str) -> list[dict[str, Any]]:
        """语法错（compile）+ **ruff 检查**（超时 / 大文件自动降级 ✓）"""
        self.ruff_timed_out = False
        self.ruff_skip_reason = ''
        errors = self._syntax_diagnostics(text, path)
        if errors:                          # 语法都不对就别跑 ruff 了 ✓
            return errors
        max_chars = int(_env_seconds('MINIBT_DESK_LSP_DIAG_MAX_CHARS',
                                     2_000_000, 1000, 50_000_000))
        if len(text or '') > max_chars:
            self.ruff_skip_reason = 'large'
            return [self._info_diagnostic(
                text, '文件过大，已跳过 ruff 检查（仅保留语法检查；'
                      '可通过 MINIBT_DESK_LSP_DIAG_MAX_CHARS 调整）')]
        problems = self._ruff_diagnostics(text, path)
        if self.ruff_timed_out:
            problems = [*problems, self._info_diagnostic(
                text, 'ruff 诊断超时，已降级为语法检查（可增大 '
                      'MINIBT_DESK_LSP_DIAG_TIMEOUT 或保存后重试）')]
        return problems

    @staticmethod
    def _info_diagnostic(text: str, message: str) -> dict[str, Any]:
        lines = (text or '').splitlines() or ['']
        span = 1 if lines and lines[0] else 0
        return {
            'range': {'start': {'line': 0, 'character': 0},
                      'end': {'line': 0, 'character': span}},
            'severity': 3, 'source': 'minibt-lsp', 'message': message,
        }

    def _syntax_diagnostics(self, text: str,
                            path: str) -> list[dict[str, Any]]:
        try:
            compile(text, path or '<editor>', 'exec')
            return []
        except SyntaxError as error:
            lines = text.splitlines() or ['']
            line = max(0, (error.lineno or 1) - 1)
            line = min(line, len(lines) - 1)
            raw = lines[line] if lines else ''
            col = max(0, min(len(raw), (error.offset or 1) - 1))
            # LSP 的 end **不能超过行尾**，否则客户端会丢弃这条诊断 ✓
            span = 1 if col < len(raw) else 0
            return [{
                'range': {'start': {'line': line, 'character': col},
                          'end': {'line': line, 'character': col + span}},
                'severity': 1, 'source': 'python',
                'message': str(error.msg or 'syntax error'),
            }]
        except (ValueError, RecursionError) as error:        # 空字节等
            return [{
                'range': {'start': {'line': 0, 'character': 0},
                          'end': {'line': 0, 'character': 1}},
                'severity': 1, 'source': 'python',
                'message': str(error)[:200],
            }]

    def _ruff_diagnostics(self, text: str,
                          path: str) -> list[dict[str, Any]]:
        """`ruff check --output-format=json` → LSP 诊断（warning / error）✓

        没有 ruff 就返回空（只保留语法检查），完全静默降级 ✓
        """
        exe = _ruff_exe()
        if not exe or not str(text or '').strip():
            return []
        # 规则集：只报**真问题**（语法 / 未定义名 / 未使用导入 / 语句与导入位置）。
        # 风格类（C4「dict() 改字面量」、RUF012「可变类属性」、E501 行长…）
        # 默认**不报** —— 它们会把 `params = dict(...)` 这种正常写法标成问题 ✗
        rules = os.environ.get('MINIBT_DESK_RUFF_SELECT') or 'E4,E7,E9,F'
        # `from minibt import *` 是 minibt 脚本的常规写法 →
        # F403/F405（星号导入）和 E402（导入不在文件顶部）都是**误报**，屏蔽 ✓
        ignores = os.environ.get('MINIBT_DESK_RUFF_IGNORE') or 'E402,F403,F405'
        import json as _json
        import subprocess
        filename = path or 'editor.py'
        timeout = _env_seconds('MINIBT_DESK_LSP_DIAG_TIMEOUT', 6.0)
        try:
            completed = subprocess.run(  # noqa: PLW1510
                [exe, 'check', '--output-format=json', '--isolated',
                 '--select', rules, '--ignore', ignores,
                 '--stdin-filename', filename, '-'],
                input=text, capture_output=True, text=True, timeout=timeout,
                encoding='utf-8', errors='replace',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            self.ruff_timed_out = True
            return []
        except (OSError, subprocess.SubprocessError):
            return []
        payload = (completed.stdout or '').strip()
        if not payload:
            return []
        try:
            items = _json.loads(payload)
        except ValueError:
            return []
        lines = text.splitlines() or ['']
        out: list[dict[str, Any]] = []
        for item in items if isinstance(items, list) else []:
            try:
                location = item.get('location') or {}
                start_line = int(location.get('row') or 1) - 1
                start_col = int(location.get('column') or 1) - 1
                end = item.get('end_location') or {}
                end_line = int(end.get('row') or (start_line + 1)) - 1
                end_col = int(end.get('column') or (start_col + 1)) - 1
            except (TypeError, ValueError):
                continue
            start_line = max(0, min(start_line, len(lines) - 1))
            end_line = max(0, min(end_line, len(lines) - 1))
            if end_line < start_line:  # noqa: PLR1730
                end_line = start_line
            code = str(item.get('code') or '')
            # `F8xx`（语法 / 未定义名）算错误，其余算警告 ✓
            severity = 1 if code.startswith(('F8', 'E9')) else 2
            message = str(item.get('message') or '')
            if code:
                message = f'{message}（{code}）'
            out.append({
                'range': {'start': {'line': start_line,
                                    'character': max(0, start_col)},
                          'end': {'line': end_line,
                                  'character': max(0, end_col)}},
                'severity': severity,
                'source': 'ruff',
                'code': code,
                'message': message,
            })
            if len(out) >= 200:
                break
        return out

    # ---- 补全
    def completion(self, text: str, path: str,
                   line: int, character: int) -> list[dict[str, Any]]:
        script = self._script(text, path)
        if script is None:
            return []
        row, col = _from_lsp(text, line, character)
        try:
            names = script.complete(row, col)
        except Exception:                                    # noqa: BLE001
            return []
        items: list[dict[str, Any]] = []
        for name in names[:MAX_COMPLETIONS]:
            item: dict[str, Any] = {
                'label': getattr(name, 'name', ''),
                'kind': _KIND.get(str(getattr(name, 'type', '')),
                                  15),
            }
            sig = ''
            try:
                sig = str(name.name)
                if getattr(name, 'type', '') in ('function', 'method', 'class'):
                    sig = f'{name.name}(…)'  # noqa: F841
                detail = getattr(name, 'description', '') or ''
                if detail:
                    item['detail'] = detail
            except Exception:                                # noqa: BLE001
                ...
            doc = ''
            try:
                doc = name.docstring(raw=False) or ''
            except Exception:                                # noqa: BLE001
                doc = ''
            if doc:
                item['documentation'] = {'kind': 'markdown',
                                         'value': doc[:4000]}
            try:                                             # 插入文本带括号
                if getattr(name, 'type', '') in ('function', 'class'):
                    item['insertText'] = f'{name.name}()'
                    item['insertTextFormat'] = 2             # snippet
            except Exception:                                # noqa: BLE001
                ...
            items.append(item)
        return items

    # ---- 悬停
    def hover(self, text: str, path: str, line: int,
              character: int) -> Optional[dict[str, Any]]:  # noqa: UP045
        script = self._script(text, path)
        if script is None:
            return None
        row, col = _from_lsp(text, line, character)
        docs: list[str] = []
        try:
            helps = script.help(row, col)
        except Exception:                                    # noqa: BLE001
            helps = []
        if not isinstance(helps, list):
            helps = [helps] if helps else []
        for help_item in helps:
            try:
                signature = help_item.full_name or help_item.name or ''
            except Exception:                                # noqa: BLE001
                signature = ''
            try:
                body = help_item.docstring(raw=False) or ''
            except Exception:                                # noqa: BLE001
                body = ''
            if signature or body:
                docs.append(f'```python\n{signature}\n```\n\n{body}'.strip())
        if not docs:
            try:
                inferred = script.infer(row, col)
            except Exception:                                # noqa: BLE001
                inferred = []
            for item in inferred or []:
                sig = f'{item.name}: {item.type}'
                body = ''
                try:
                    body = item.docstring(raw=False) or ''
                except Exception:                            # noqa: BLE001
                    body = ''
                docs.append(f'```python\n{sig}\n```\n\n{body}'.strip())
        if not docs:
            return None
        return {'contents': {'kind': 'markdown', 'value': '\n\n---\n\n'.join(docs)}}

    # ---- 跳转定义 / 引用
    def _locations(self, results, text: str,
                   fallback: str = '') -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in results or []:
            try:
                # 同一文件里的定义 `module_path` 是 None → 用当前文件 ✓
                path = str(item.module_path or fallback or '')
                if not path:
                    continue
                line = int(item.line or 1) - 1
                col = int(item.column or 0)
                name = str(getattr(item, 'name', '') or '')
                out.append({
                    'uri': _path_to_uri(path),
                    'range': {'start': {'line': line, 'character': col},
                              'end': {'line': line,
                                      'character': col + max(1, len(name))}},
                })
            except Exception:                                # noqa: BLE001 S112
                continue
        return out

    def definition(self, text: str, path: str, line: int,
                   character: int) -> list[dict[str, Any]]:
        script = self._script(text, path)
        if script is None:
            return []
        row, col = _from_lsp(text, line, character)
        try:
            return self._locations(script.goto(row, col), text, path)
        except Exception:                                    # noqa: BLE001
            return []

    def references(self, text: str, path: str, line: int,
                   character: int) -> list[dict[str, Any]]:
        script = self._script(text, path)
        if script is None:
            return []
        row, col = _from_lsp(text, line, character)
        try:
            return self._locations(script.get_references(row, col), text, path)
        except Exception:                                    # noqa: BLE001
            return []

    # ---- 文档符号（大纲 ✓）
    def symbols(self, text: str) -> list[dict[str, Any]]:
        """`textDocument/documentSymbol`：用 `ast` 给出 类 / 函数 / 方法 ✓"""
        import ast

        try:
            tree = ast.parse(text)
        except SyntaxError:
            return []
        kinds = {'class': 5, 'function': 12, 'method': 6}     # LSP SymbolKind
        out: list[dict[str, Any]] = []

        def walk(node, depth: int, method: bool = False) -> None:
            for child in getattr(node, 'body', []):
                name = getattr(child, 'name', None)
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and name:
                    kind = kinds['method'] if method else kinds['function']
                    out.append(_symbol(name, kind, child, depth))
                    walk(child, depth + 1, method=False)
                elif isinstance(child, ast.ClassDef) and name:
                    out.append(_symbol(name, kinds['class'], child, depth))
                    walk(child, depth + 1, method=True)
                elif isinstance(child, (ast.If, ast.For, ast.While, ast.With,
                                        ast.Try)):
                    walk(child, depth, method)     # 块里的定义也算 ✓
                for handler in getattr(child, 'handlers', []) or []:
                    walk(handler, depth, method)

        walk(tree, 0)
        return out

    # ---- 工作区符号（跨文件 class / def 搜索 ✓）
    def workspace_symbols(self, query: str = '') -> list[dict[str, Any]]:
        """扫 `root` 下的 .py，按名字模糊匹配（最多 300 条）✓

        结果带 `location`（uri + range），前端点一下就能打开并跳行 ✓
        """
        import ast

        folder = self.root or os.getcwd()
        text = str(query or '').strip().lower()
        out: list[dict[str, Any]] = []
        # 递归扫（跳过 __pycache__ / 隐藏目录；最多 400 个文件 ✓）
        files: list[str] = []
        for current, dirs, names in os.walk(folder):
            dirs[:] = [item for item in dirs
                       if not item.startswith(('.', '__'))]
            for name in sorted(names):
                if name.lower().endswith(('.py', '.pyi')):
                    files.append(os.path.join(current, name))
            if len(files) >= 400:
                break
        for path in files[:400]:
            try:
                with open(path, encoding='utf-8') as handle:
                    source = handle.read()
                tree = ast.parse(source)
            except (OSError, SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    kind = 5
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    kind = 12
                else:
                    continue
                label = node.name
                if text and text not in label.lower():
                    continue
                start = max(0, int(getattr(node, 'lineno', 1)) - 1)
                out.append({
                    'name': label,
                    'kind': kind,
                    'location': {
                        'uri': _path_to_uri(path),
                        'range': {'start': {'line': start,
                                            'character': 0},
                                  'end': {'line': start,
                                          'character': len(label)}},
                    },
                    'containerName': os.path.basename(path),
                })
                if len(out) >= 300:
                    return out
        return out

    # ---- 折叠范围（类 / 函数 / 多行块 ✓）
    def folding(self, text: str) -> list[dict[str, Any]]:
        """`textDocument/foldingRange`：按 `ast` 给块范围，另加 `#region` ✓"""
        import ast

        out: list[dict[str, Any]] = []
        try:
            tree = ast.parse(text)
        except SyntaxError:
            tree = None
        if tree is not None:
            for node in ast.walk(tree):
                start = getattr(node, 'lineno', None)
                end = getattr(node, 'end_lineno', None)
                if not start or not end or end <= start:
                    continue
                if not isinstance(node, (ast.ClassDef, ast.FunctionDef,
                                         ast.AsyncFunctionDef, ast.If, ast.For,
                                         ast.While, ast.With, ast.Try,
                                         ast.Import, ast.ImportFrom,
                                         ast.Assign, ast.AnnAssign,
                                         ast.List, ast.Dict, ast.Tuple)):
                    continue
                out.append({'startLine': start - 1, 'endLine': end - 1})
        # `#region` / `#endregion`（VS Code 风格 ✓）
        stack: list[int] = []
        for index, line in enumerate(text.splitlines()):
            if line.strip().startswith('#region') or line.strip().startswith('# region'):
                stack.append(index)
            elif (line.strip().startswith('#endregion')
                  or line.strip().startswith('# endregion')) and stack:
                begin = stack.pop()
                out.append({'startLine': begin, 'endLine': index,
                            'kind': 'region'})
        # 去重（同一范围只留一份）
        unique: dict[tuple, dict[str, Any]] = {}
        for item in out:
            key = (item['startLine'], item['endLine'])
            if key[1] > key[0]:
                unique[key] = item
        return list(unique.values())

    # ---- 格式化（black / yapf / 保守清理 ✓）
    def formatting(self, text: str) -> list[dict[str, Any]]:
        """`textDocument/formatting`：整篇替换（和「格式化」按钮同一套工具 ✓）"""
        from . import explorer as _fs
        result = _fs.format_python(text)
        formatted = str(result.get('text') or '')
        if not result.get('ok') or formatted == text:
            return []
        lines = (text.splitlines() or [''])
        return [{
            'range': {'start': {'line': 0, 'character': 0},
                      'end': {'line': len(lines) - 1,
                              'character': len(lines[-1])}},
            'newText': formatted,
        }]

    # ---- 快速修复 / codeAction（2026-12-24）
    def _ruff_fix_text(self, text: str, path: str, code: str) -> str:
        """`ruff check --fix --select <code>` 后的全文；失败 / 无变化返回 ''。"""
        exe = _ruff_exe()
        if not exe or not code:
            return ''
        import subprocess
        timeout = _env_seconds('MINIBT_DESK_LSP_FIX_TIMEOUT', 8.0)
        try:
            completed = subprocess.run(  # noqa: PLW1510
                [exe, 'check', '--fix', '--isolated', '--select', code,
                 '--stdin-filename', path or 'editor.py', '-'],
                input=text, capture_output=True, text=True, timeout=timeout,
                encoding='utf-8', errors='replace',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (OSError, subprocess.SubprocessError):
            return ''
        fixed = completed.stdout or ''
        return fixed if fixed and fixed != text else ''

    @staticmethod
    def _full_document_range(text: str) -> dict[str, Any]:
        lines = text.splitlines() or ['']
        last = lines[-1]
        return {
            'start': {'line': 0, 'character': 0},
            'end': {'line': max(0, len(lines) - 1),
                    'character': len(last.encode('utf-16-le')) // 2},
        }

    @staticmethod
    def _diagnostic_code(diag: dict[str, Any]) -> str:
        code = diag.get('code')
        if isinstance(code, dict):
            return str(code.get('value') or '')
        return str(code or '')

    def code_actions(self, text: str, path: str, uri: str,
                     diagnostics: Any) -> list[dict[str, Any]]:
        """根据诊断提供快速修复（ruff 修复优先 + 本地保守修复兜底）✓"""
        items = diagnostics if isinstance(diagnostics, list) else []
        actions: list[dict[str, Any]] = []
        seen: set[str] = set()
        lines = text.split('\n')

        def push(title: str, code: str, edits: list[dict[str, Any]],
                 preferred: bool = False) -> None:
            key = f'{code}|{title}'
            if key in seen or not edits:
                return
            seen.add(key)
            actions.append({
                'title': title,
                'kind': 'quickfix',
                'isPreferred': preferred,
                'edit': {'changes': {uri: edits}} if uri else {},
            })

        for diag in items:
            if not isinstance(diag, dict):
                continue
            code = self._diagnostic_code(diag)
            message = str(diag.get('message') or '')
            lower = message.lower()
            rng = diag.get('range') or {}
            start = rng.get('start') or {}
            line_index = max(0, min(int(start.get('line') or 0),
                                    max(0, len(lines) - 1)))
            row = lines[line_index] if lines else ''

            # 1) 行尾空白 / 文件末尾换行（本地保守修复，不依赖 ruff）
            if code in ('W291', 'W293') or 'trailing whitespace' in lower:
                trimmed = row.rstrip()
                if len(trimmed) < len(row):
                    start_col = len(trimmed.encode('utf-16-le')) // 2
                    end_col = len(row.encode('utf-16-le')) // 2
                    push(f'清理行尾空白（{code or "W291"}）', code or 'W291', [{
                        'range': {'start': {'line': line_index,
                                            'character': start_col},
                                  'end': {'line': line_index,
                                          'character': end_col}},
                        'newText': '',
                    }], preferred=True)
            if code == 'W292' or 'no newline at end of file' in lower:
                if text and not text.endswith('\n'):
                    push('在文件末尾补换行（W292）', 'W292', [{
                        'range': self._full_document_range(text),
                        'newText': text + '\n',
                    }], preferred=True)
            if code == 'W391' or 'blank line at end of file' in lower:
                fixed = text.rstrip('\n') + '\n'
                if fixed != text:
                    push('删除文件末尾多余空行（W391）', 'W391', [{
                        'range': self._full_document_range(text),
                        'newText': fixed,
                    }])

            # 2) ruff 可修复规则（F401 / E711 / E712 / F841 等）
            if code:
                fixed = self._ruff_fix_text(text, path, code)
                if fixed and fixed != text:
                    push(f'修复 {code}（ruff）', code, [{
                        'range': self._full_document_range(text),
                        'newText': fixed,
                    }], preferred=True)

            # 3) 未使用导入兜底（没有 ruff 时也能删单行 import）
            if code == 'F401' or 'imported but unused' in lower:
                import re as _re
                stripped = row.strip()
                simple = _re.match(
                    r'^(?:import\s+[A-Za-z_][\w.]*(?:\s+as\s+\w+)?'
                    r'|from\s+\S+\s+import\s+[A-Za-z_][\w]*'
                    r'(?:\s+as\s+\w+)?)\s*(?:#.*)?$', stripped)
                if simple and line_index < len(lines):
                    new_lines = list(lines)
                    del new_lines[line_index]
                    fixed = '\n'.join(new_lines)
                    if fixed and text.endswith('\n') and not fixed.endswith('\n'):
                        fixed += '\n'
                    if fixed != text:
                        push('删除未使用的导入（F401）', 'F401', [{
                            'range': self._full_document_range(text),
                            'newText': fixed,
                        }])

        # 3.5) 批量修复：把本次诊断里所有可修复规则一次修完（ruff ✓）
        codes = sorted({
            self._diagnostic_code(diag) for diag in items
            if isinstance(diag, dict)
            and self._diagnostic_code(diag)
            and self._diagnostic_code(diag) not in ('format',)
        })
        if len(codes) >= 2:
            fixed_all = self._ruff_fix_text(text, path, ','.join(codes))
            if fixed_all and fixed_all != text:
                actions.insert(0, {
                    'title': f'修复全部可修复问题（{len(codes)} 类规则 · ruff）',
                    'kind': 'quickfix',
                    'isPreferred': True,
                    'edit': {'changes': {uri: [{
                        'range': self._full_document_range(text),
                        'newText': fixed_all,
                    }]}} if uri else {},
                })
        # 3.6) 整文件自动修复（使用项目配置的 ruff 规则；codeActionProvider
        #      也支持 source.fixAll 语义 ✓）
        rules_all = (os.environ.get('MINIBT_DESK_RUFF_SELECT')
                     or 'E4,E7,E9,F')
        fixed_doc = self._ruff_fix_text(text, path, rules_all)
        if fixed_doc and fixed_doc != text and not any(
                a.get('isPreferred') and '修复全部可修复' in str(a.get('title'))
                for a in actions) and len(codes) < 2:
            actions.insert(0, {
                'title': '修复当前文件全部可自动修复问题（ruff）',
                'kind': 'quickfix.source.fixAll',
                'isPreferred': True,
                'edit': {'changes': {uri: [{
                    'range': self._full_document_range(text),
                    'newText': fixed_doc,
                }]}} if uri else {},
            })

        # 4) 通用兜底：格式化文档（有格式化器时）
        if not actions:
            try:
                edits = self.formatting(text)
                if edits:
                    push('格式化文档', 'format', edits)
            except Exception:                                # noqa: BLE001
                pass
        return actions[:12]

    # ---- 重命名（jedi 引用 → 跨文件 TextEdits ✓ 2026-12-24）
    def rename(self, text: str, path: str, line: int, character: int,
               new_name: str) -> Optional[dict[str, Any]]:  # noqa: UP045
        script = self._script(text, path)
        if script is None or not str(new_name or '').strip():
            return None
        row, col = _from_lsp(text, line, character)
        try:
            references = script.get_references(row, col)
        except TypeError:                                    # 老版本 jedi
            references = script.get_references(row, col)
        except Exception:                                    # noqa: BLE001
            return None
        by_uri: dict[str, list[dict[str, Any]]] = {}
        preview: dict[str, dict[str, str]] = {}
        fingerprints: dict[str, dict[str, Any]] = {}
        seen: set[tuple[str, int, int]] = set()
        text_cache: dict[str, str] = {}
        current = os.path.abspath(path) if path else ''
        if current:
            text_cache[current] = text
        total = 0
        for item in references or []:
            try:
                item_line = int(item.line or 1) - 1
                item_col = int(item.column or 0)
                old = str(getattr(item, 'name', '') or '')
            except Exception:                                # noqa: BLE001 S112
                continue
            if not old or item_line < 0:
                continue
            if total >= 800:                                 # 兜底上限
                break
            raw_path = str(getattr(item, 'module_path', '') or '') or path
            if not raw_path:
                continue
            target = os.path.abspath(raw_path)
            if target not in text_cache:
                target_text = text if target == current else ''
                if not target_text:
                    try:
                        with open(target, encoding='utf-8',
                                  errors='replace') as fh:
                            target_text = fh.read()
                    except OSError:
                        target_text = ''
                text_cache[target] = target_text
            lines = text_cache[target].split('\n') or ['']
            if item_line >= len(lines):
                continue
            # jedi 列是字符偏移 → 转成 LSP UTF-16 列 ✓
            _, lsp_col = _to_lsp(text_cache[target], item_line + 1, item_col)
            key = (target, item_line, lsp_col)
            if key in seen:
                continue
            seen.add(key)
            uri = _path_to_uri(target)
            if uri not in fingerprints:
                try:
                    import hashlib as _hashlib
                    stat = os.stat(target)
                    with open(target, 'rb') as _fh:
                        digest = _hashlib.sha256(_fh.read()).hexdigest()
                    fingerprints[uri] = {
                        'mtime': float(stat.st_mtime),
                        'size': int(stat.st_size),
                        'sha256': digest,
                    }
                except OSError:
                    fingerprints[uri] = {}
            try:
                row_text = lines[item_line]
                bucket = preview.setdefault(uri, {})
                if len(bucket) < 20:
                    bucket[str(item_line)] = row_text[:200]
            except Exception:                                # noqa: BLE001
                pass
            by_uri.setdefault(uri, []).append({
                'range': {'start': {'line': item_line,
                                    'character': lsp_col},
                          'end': {'line': item_line,
                                  'character': lsp_col + len(old)}},
                'newText': str(new_name),
            })
            total += 1
        if not by_uri:
            return None
        for edits in by_uri.values():
            edits.sort(key=lambda e: (e['range']['start']['line'],
                                      e['range']['start']['character']))
        return {'changes': by_uri, 'preview': preview,
                'fingerprints': fingerprints}

    def prepare_rename(self, text: str, path: str, line: int,
                       character: int) -> Optional[dict[str, Any]]:  # noqa: UP045
        """把光标处的标识符回给客户端（预填输入框 ✓）"""
        lines = text.splitlines() or ['']
        if line < 0 or line >= len(lines):
            return None
        raw = lines[line]
        index = min(len(raw), max(0, character))
        start = index
        while start > 0 and (raw[start - 1].isalnum() or raw[start - 1] == '_'):
            start -= 1
        end = index
        while end < len(raw) and (raw[end].isalnum() or raw[end] == '_'):
            end += 1
        word = raw[start:end]
        if not word or word[0].isdigit():
            return None
        return {'range': {'start': {'line': line, 'character': start},
                          'end': {'line': line, 'character': end}},
                'placeholder': word}

    # ---- 签名帮助
    def signature(self, text: str, path: str, line: int,
                  character: int) -> Optional[dict[str, Any]]:  # noqa: UP045
        script = self._script(text, path)
        if script is None:
            return None
        row, col = _from_lsp(text, line, character)
        try:
            signatures = script.get_signatures(row, col)
        except Exception:                                    # noqa: BLE001
            return None
        if not signatures:
            return None
        items = []
        for sig in signatures[:10]:
            try:
                params = [{'label': str(param.name)}
                          for param in (sig.params or [])]
            except Exception:                                # noqa: BLE001
                params = []
            name = str(getattr(sig, 'name', '') or '')
            labels = [str(param.get('label') or '') for param in params]
            label = f"{name}({', '.join(labels)})"
            items.append({
                'label': label,
                'parameters': params,
                'documentation': {'kind': 'markdown',
                                  'value': (sig.docstring(raw=False) or '')[:2000]},
            })
        return {'signatures': items, 'activeSignature': 0,
                'activeParameter': _active_parameter(text, line, character)}


# ---------------------------------------------------------------- 服务主体
class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        service: 'LspService' = self.server.service       # type: ignore[attr-defined] # noqa: UP037
        conn = _WSConnection(self.request, self.request.makefile('rb'))
        if not conn.handshake():
            return
        service._serve(conn)


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class LspService:
    """LSP 服务：`start()` 后拿到 `ws://127.0.0.1:<port>` ✓"""

    def __init__(self, root: str = '', minibt_path: str = ''):
        self.root = root
        self._server: Optional[_Server] = None  # noqa: UP045
        self._thread: Optional[threading.Thread] = None  # noqa: UP045
        self.port = 0
        self.engine = _LanguageEngine(root, minibt_path=minibt_path)
        self._documents: dict[str, dict[str, str]] = {}
        self._lock = threading.Lock()
        # ★ 多开编辑器：每个编辑器一条 WebSocket（以前只记最后一条 →
        #   除第一个编辑器外别的连上就"抢走"回包，表现为「LSP 未启用」✗）
        self._connections: set = set()
        #: 每个「连接 + 文档」一个诊断防抖定时器 ✓
        #: （以前只按 uri 存 → 两条连接同开一个文件会互相取消 ✗）
        self._diag_timers: dict[tuple, threading.Timer] = {}
        self._diag_seq: dict[tuple, int] = {}
        self.status = 'idle'
        self.error = ''

    # ---- 生命周期
    def start(self) -> dict[str, Any]:
        if self._server is not None:
            return self.info()
        if jedi is None:
            self.status = 'missing'
            self.error = available()['reason']
            return self.info()
        try:
            self._server = _Server(('127.0.0.1', 0), _Handler)
            # type: ignore[attr-defined]
            self._server.service = self
            self.port = int(self._server.server_address[1])
            self._thread = threading.Thread(
                target=self._server.serve_forever, name='desk-lsp',
                daemon=True)
            self._thread.start()
            self.status = 'ready'
        except OSError as error:
            self.status = 'error'
            self.error = f'LSP 端口占用：{error!r}'
        return self.info()

    def stop(self) -> None:
        with self._lock:
            for timer in self._diag_timers.values():
                try:
                    timer.cancel()
                except Exception:                            # noqa: BLE001
                    ...
            self._diag_timers.clear()
            self._diag_seq.clear()
        for conn in list(self._connections):
            try:
                conn.close()
            except Exception:                                # noqa: BLE001
                ...
        self._connections.clear()
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:                                # noqa: BLE001
                ...
        self._server = None
        self.status = 'stopped'

    def set_minibt_path(self, raw: str = '') -> dict[str, Any]:
        """设置页改了「minibt 路径」→ 立刻生效（返回最新 info ✓）"""
        try:
            self.engine.set_minibt_path(raw)
        except Exception:                                    # noqa: BLE001
            ...
        return self.info()

    def info(self) -> dict[str, Any]:
        """服务状态 + **诊断信息**（编辑器徽标 tooltip 用 ✓）

        `minibt` / `pylightcharts` 在不在编辑器的 sys.path 上，直接决定
        「悬停能不能看到 minibt 的注释」——以前只能靠猜，现在明牌 ✗→✓
        """
        engine = self.engine
        paths = list(getattr(engine, 'sys_path', []) or [])
        origin = ''
        for entry in paths:
            if os.path.isfile(os.path.join(entry, 'minibt', '__init__.py')):
                origin = os.path.join(entry, 'minibt')
                break
        return {
            'type': 'lsp', 'status': self.status,
            'port': self.port, 'root': self.root,
            'url': f'ws://127.0.0.1:{self.port}' if self.port else '',
            'jedi': (getattr(jedi, '__version__', '') if jedi else ''),
            'error': self.error,
            'sys_path_count': len(paths),
            'minibt_path': origin,
            'minibt_override': str(getattr(engine, 'minibt_override', '') or ''),
        }

    # ---- 连接循环
    def _serve(self, conn: _WSConnection) -> None:
        self._connections.add(conn)
        try:
            while True:
                raw = conn.read_message()
                if raw is None:
                    break
                try:
                    message = json.loads(raw)
                except ValueError:
                    continue
                self._handle(conn, message)
        except (ConnectionError, OSError):
            ...
        finally:
            conn.close()
            self._connections.discard(conn)

    # ---- JSON-RPC
    def _reply(self, conn: _WSConnection, request: dict[str, Any],
               result: Any) -> None:
        conn.send_json({'jsonrpc': '2.0', 'id': request.get('id'),
                        'result': result})

    def _error(self, conn: _WSConnection, request: dict[str, Any],
               message: str) -> None:
        conn.send_json({'jsonrpc': '2.0', 'id': request.get('id'),
                        'error': {'code': -32603, 'message': message}})

    def _notify(self, conn: _WSConnection, method: str,
                params: dict[str, Any]) -> None:
        conn.send_json({'jsonrpc': '2.0', 'method': method, 'params': params})

    #: 所有 **jedi 调用** 串行化：诊断是定时器线程跑的，悬停/补全是请求线程跑的，
    #: 两个线程同时用同一个 `jedi.Script` / `environment` 会偶发报错 → 返回空 ✗
    #: （用户实测：编辑器里**编辑过程中 / 保存后**悬停与补全失效，重新打开又好了）
    engine_lock = threading.RLock()

    def _document(self, uri: str) -> tuple[str, str]:
        with self._lock:
            item = self._documents.get(uri) or {'text': '', 'path': ''}
        return item['text'], item['path']

    def _publish_diagnostics(self, conn: _WSConnection, uri: str,
                             delay: float = 0.3) -> None:
        """算诊断并推给客户端（防抖 + 过期结果丢弃 + 超时降级 ✓）"""
        key = (id(conn), uri)
        with self._lock:
            timer = self._diag_timers.pop(key, None)
            seq = int(self._diag_seq.get(key, 0)) + 1
            self._diag_seq[key] = seq
        if timer is not None:
            try:
                timer.cancel()
            except Exception:                                # noqa: BLE001
                ...

        def current() -> bool:
            with self._lock:
                return int(self._diag_seq.get(key, 0)) == seq

        def run() -> None:
            if not current():
                return
            text, path = self._document(uri)
            try:
                with self.engine_lock:                       # ★ 别和悬停/补全抢 jedi
                    problems = self.engine.diagnostics(text, path)
            except Exception:                                # noqa: BLE001
                return
            if not current():
                return                                   # 期间又改了 / 关了 → 丢弃 ✓
            latest_text, _latest_path = self._document(uri)
            if latest_text != text:
                return                                   # 文档已变化 → 过期结果丢弃 ✓
            try:
                self._notify(conn, 'textDocument/publishDiagnostics', {
                    'uri': uri, 'diagnostics': problems,
                })
            except Exception:                                # noqa: BLE001
                ...

        if delay <= 0:
            run()
            return
        timer = threading.Timer(delay, run)
        timer.daemon = True
        with self._lock:
            self._diag_timers[key] = timer
        timer.start()

    def _handle(self, conn: _WSConnection, message: dict[str, Any]) -> None:
        method = str(message.get('method') or '')
        params = message.get('params') or {}
        has_id = 'id' in message
        try:
            if method == 'initialize':
                root = str((params.get('rootUri') or '')).replace('file://', '')  # noqa: UP034
                if not self.root and root:
                    self.root = _uri_to_path(root)
                    self.engine = _LanguageEngine(self.root)
                self._reply(conn, message, {
                    'capabilities': {
                        'textDocumentSync': 1,          # 全量同步
                        'completionProvider': {
                            'triggerCharacters': ['.', '(', ' ', ':'],
                            'resolveProvider': False,
                        },
                        'hoverProvider': True,
                        'definitionProvider': True,
                        'referencesProvider': True,
                        'signatureHelpProvider': {
                            'triggerCharacters': ['(', ','],
                        },
                        'documentSymbolProvider': True,
                        'workspaceSymbolProvider': True,
                        'foldingRangeProvider': True,
                        'documentFormattingProvider': True,
                        'codeActionProvider': True,
                        'renameProvider': {'prepareProvider': True},
                    },
                    'serverInfo': {
                        'name': 'minibt-desk-jedi',
                        'version': getattr(jedi, '__version__', '?')
                        if jedi else '?',
                    },
                })
                self.status = 'connected'
                return
            if method in ('initialized', 'workspace/didChangeConfiguration',
                          '$/cancelRequest', 'workspace/didChangeWatchedFiles'):
                return
            if method == 'textDocument/didSave':
                # ★ 保存 = 磁盘内容**权威**：重新读一遍放进内存，再重算诊断。
                #   用户实测「编辑过程中 / 保存后悬停与补全失效」→ 只要客户端
                #   的 didChange 有偏差（增量 / 丢包），这里就能自愈 ✓
                doc = params.get('textDocument') or {}
                uri = str(doc.get('uri') or '')
                path = _uri_to_path(uri)
                fresh = ''
                try:
                    if path and os.path.isfile(path):
                        with open(path, encoding='utf-8', errors='replace') as fh:
                            fresh = fh.read()
                except OSError:
                    fresh = ''
                if fresh:
                    with self._lock:
                        self._documents[uri] = {'text': fresh, 'path': path}
                self._publish_diagnostics(conn, uri)
                return
            if method == 'shutdown':
                if has_id:
                    self._reply(conn, message, None)
                return
            if method == 'exit':
                conn.close()
                return
            if method == 'textDocument/didOpen':
                doc = params.get('textDocument') or {}
                uri = str(doc.get('uri') or '')
                with self._lock:
                    self._documents[uri] = {
                        'text': str(doc.get('text') or ''),
                        'path': _uri_to_path(uri),
                    }
                self._publish_diagnostics(conn, uri)
                return
            if method == 'textDocument/didChange':
                doc = params.get('textDocument') or {}
                uri = str(doc.get('uri') or '')
                changes = params.get('contentChanges') or []
                # ★ 同时支持「全量」和「增量」两种同步方式：
                #   带 `range` 的按位置改动应用到当前文本（增量同步的客户端），
                #   不带的当整份文本（LSP 全量同步 ✓）。
                with self._lock:
                    previous = self._documents.get(uri) or {}
                text = str(previous.get('text') or '')
                for change in changes:
                    change = change or {}
                    piece = change.get('text')
                    region = change.get('range')
                    if piece is None:
                        continue
                    if not isinstance(region, dict):
                        text = str(piece)                 # 全量
                        continue
                    try:
                        text = _apply_range_change(text, region, str(piece))
                    except Exception:                     # noqa: BLE001
                        text = str(piece)                 # 兜底：当全量
                with self._lock:
                    previous = self._documents.get(uri) or {}
                    self._documents[uri] = {
                        'text': text,
                        'path': previous.get('path') or _uri_to_path(uri),
                    }
                self._publish_diagnostics(conn, uri)
                return
            if method == 'textDocument/didClose':
                doc = params.get('textDocument') or {}
                uri = str(doc.get('uri') or '')
                key = (id(conn), uri)
                with self._lock:
                    self._documents.pop(uri, None)
                    timer = self._diag_timers.pop(key, None)
                    self._diag_seq[key] = int(self._diag_seq.get(key, 0)) + 1
                if timer is not None:
                    try:
                        timer.cancel()
                    except Exception:                        # noqa: BLE001
                        pass
                self._notify(conn, 'textDocument/publishDiagnostics',
                             {'uri': uri, 'diagnostics': []})
                return
            # ---- 智能功能：都要 (uri, position)
            if method.startswith('textDocument/'):
                # ★ jedi **不是线程安全的**：诊断跑在定时器线程，悬停 / 补全跑在
                #   请求线程 → 并发时会偶发返回空（用户实测：**编辑过程中 / 保存后**
                #   悬停与补全失效，重新打开文件又正常 ✗）→ 统一串行化 ✓
                with self.engine_lock:
                    doc = params.get('textDocument') or {}
                    uri = str(doc.get('uri') or '')
                    position = params.get('position') or {}
                    text, path = self._document(uri)
                    if method == 'textDocument/codeAction':
                        context = params.get('context') or {}
                        self._reply(conn, message, self.engine.code_actions(
                            text, path, uri, context.get('diagnostics') or []))
                        return
                    line = int(position.get('line') or 0)
                    character = int(position.get('character') or 0)
                    if method == 'textDocument/completion':
                        items = self.engine.completion(text, path, line,
                                                       character)
                        self._reply(conn, message,
                                    {'isIncomplete': False, 'items': items})
                        return
                    if method == 'textDocument/hover':
                        self._reply(conn, message,
                                    self.engine.hover(text, path, line,
                                                      character))
                        return
                    if method == 'textDocument/definition':
                        self._reply(conn, message,
                                    self.engine.definition(text, path, line,
                                                           character))
                        return
                    if method == 'textDocument/references':
                        self._reply(conn, message,
                                    self.engine.references(text, path, line,
                                                           character))
                        return
                    if method == 'textDocument/signatureHelp':
                        self._reply(conn, message,
                                    self.engine.signature(text, path, line,
                                                          character))
                        return
                    if method == 'textDocument/documentSymbol':
                        self._reply(conn, message, self.engine.symbols(text))
                        return
                    if method == 'textDocument/foldingRange':
                        self._reply(conn, message, self.engine.folding(text))
                        return
                    if method == 'textDocument/formatting':
                        self._reply(conn, message,
                                    self.engine.formatting(text))
                        return
                    if method == 'textDocument/prepareRename':
                        self._reply(conn, message,
                                    self.engine.prepare_rename(text, path,
                                                               line, character))
                        return
                    if method == 'textDocument/rename':
                        new_name = str(params.get('newName') or '')
                        self._reply(conn, message,
                                    self.engine.rename(text, path, line,
                                                       character, new_name))
                        return

            if method == 'workspace/symbol':
                query = str((params or {}).get('query') or '')
                if has_id:
                    self._reply(conn, message,
                                self.engine.workspace_symbols(query))
                return
            if has_id:                     # 其它请求一律回 null，避免客户端挂住
                self._reply(conn, message, None)
        except Exception as error:                           # noqa: BLE001
            traceback.print_exc()
            if has_id:
                self._error(conn, message, f'{error!r}')


# ------------------------------------------------------------------ 便捷入口
def serve_once(root: str = '') -> LspService:
    """给脚本 / 测试用：起一个服务并返回 ✓"""
    service = LspService(root)
    service.start()
    return service


if __name__ == '__main__':                               # 手测用
    import time
    item = serve_once(os.getcwd())
    print(json.dumps(item.info(), ensure_ascii=False))
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        item.stop()
