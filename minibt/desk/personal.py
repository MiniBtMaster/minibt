"""个人指标 / 策略（持久化）：让用户把自己的脚本加进 desk 的指标菜单。

配置：``~/.minibt/desk_personal.json``

```json
{"directories": [
    {"path": "D:/my_inds", "category": "my_inds", "kind": "indicator"},
    {"path": "D:/my_strats", "category": "my_strats", "kind": "strategy"}
]}
```

* **类别名 = 目录名**（同 miniqt）；
* 目录下每个 ``.py``（``_`` 开头跳过）都会被导入，然后按类型收集：

  - **指标**（``kind='indicator'``）：模块里**顶层函数**（可以带参数）都能当指标用；
    计算时调用 ``func(df, **params)``，返回值可以是 ``Series`` / ``DataFrame`` /
    ``ndarray``（和内置指标一样转成线）。
    可选：模块级 ``__desk_indicator__ = {'label': '…', 'overlap': True}``。
  - **策略**（``kind='strategy'``）：模块里 ``minibt.Strategy`` 的子类；这里只
    **登记 + 展示**（真正跑回测/实盘还是用 ``Bt``），保证菜单里能看到自己的策略 ✓。

* 路径**不存在**时自动跳过（下次也不会报错，只是列表里没有 ✓）；
* 导入失败只记一条错误，不影响别的脚本 ✓。
"""
from __future__ import annotations

import ast
import importlib.util
import inspect
import json
import os
import sys
import threading
import time
from collections import OrderedDict
from typing import Any, Optional

#: 配置文件（就是一份 JSON；改坏了只是不加载 ✓）
CONFIG_FILE = os.path.join(os.path.expanduser('~'), '.minibt',
                           'desk_personal.json')

#: key 前缀（前端/后端靠它区分内置指标 ✓）
PREFIX = 'pi:'

_LOCK_MARK = '_desk_personal_module'

#: 已经报过错的 (路径, mtime)：同一个坏文件只提示一次 ✓
_BROKEN_FILES: set = set()

#: 导入用户脚本时的互斥（同一文件避免两个线程同时 exec）✓
_IMPORT_LOCK = threading.RLock()


class _SafeStdio:
    """导入脚本期间的 stdout / stderr 代理：不拥有底层流，关闭请求无效 ✓

    某些教程 / 用户脚本会在模块顶层重绑 ``sys.stdout``（例如
    ``tutorials/basic/signal_stop.py`` 里直接包一层
    ``io.TextIOWrapper(sys.stdout.buffer, ...)``）。直接换掉会让旧 wrapper
    被回收并关闭共享的底层 buffer，随后新的 wrapper 也变成已关闭流 → 之后
    所有 ``print`` 都 ``ValueError: I/O operation on closed file``（TqApi 通知 /
    登录重连必崩 ✗）。导入期间套一层代理：脚本照常拿到 ``.buffer`` / 写入，
    但代理本身不会关闭真实流；退出导入时再安全 detach 掉脚本新建的 wrapper
    并恢复真实流 ✓
    """

    def __init__(self, stream):
        self._stream = stream

    @property
    def buffer(self):
        return getattr(self._stream, 'buffer', None)

    @property
    def closed(self):
        return bool(getattr(self._stream, 'closed', False))

    @property
    def encoding(self):
        return getattr(self._stream, 'encoding', 'utf-8') or 'utf-8'

    def write(self, text):
        return self._stream.write(text)

    def writelines(self, lines):
        return self._stream.writelines(lines)

    def flush(self):
        return self._stream.flush()

    def isatty(self):
        fn = getattr(self._stream, 'isatty', None)
        return bool(fn()) if callable(fn) else False

    def fileno(self):
        return self._stream.fileno()

    def reconfigure(self, *args, **kwargs):
        fn = getattr(self._stream, 'reconfigure', None)
        if callable(fn):
            return fn(*args, **kwargs)
        return None

    def close(self):
        # 导入的脚本不能把宿主进程的 stdout / stderr 关掉 ✓
        return None

    def __getattr__(self, name):
        return getattr(self._stream, name)


class _ProtectStdio:
    """上下文管理器：导入期间保护 stdout / stderr 不被脚本换掉 / 关闭 ✓"""

    def __init__(self):
        self._out = None
        self._err = None
        self._proxy_out = None
        self._proxy_err = None

    @staticmethod
    def _neutralize(stream, proxy, original) -> None:
        if stream is None or stream is proxy or stream is original:
            return
        detach = getattr(stream, 'detach', None)
        if callable(detach):
            try:
                detach()          # 解除共享 buffer 的所有权 → 回收时不会关流 ✓
            except Exception:                                    # noqa: BLE001
                ...

    def __enter__(self):
        self._out = sys.stdout
        self._err = sys.stderr
        self._proxy_out = _SafeStdio(self._out)
        self._proxy_err = _SafeStdio(self._err)
        sys.stdout = self._proxy_out
        sys.stderr = self._proxy_err
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        cur_out, cur_err = sys.stdout, sys.stderr
        self._neutralize(cur_out, self._proxy_out, self._out)
        self._neutralize(cur_err, self._proxy_err, self._err)
        sys.stdout = self._out
        sys.stderr = self._err
        return False


def _protect_stdio() -> _ProtectStdio:
    return _ProtectStdio()


def _log(message: str) -> None:
    print(f'[desk-personal] {message}', flush=True)


# ------------------------------------------------------------------ 配置
def load_config() -> dict[str, Any]:
    try:
        with open(CONFIG_FILE, encoding='utf-8') as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return {'directories': []}
    except (OSError, ValueError) as error:
        _log(f'读配置失败：{error!r}')
        return {'directories': []}
    if not isinstance(data, dict):
        return {'directories': []}
    cleaned = []
    for item in data.get('directories') or []:
        if not isinstance(item, dict):
            continue
        path = str(item.get('path') or '').strip()
        if not path:
            continue
        cleaned.append({
            'path': path,
            'category': str(item.get('category') or category_name(path)),
            'kind': 'strategy' if str(item.get('kind')) == 'strategy'
            else 'indicator',
        })
    return {'directories': cleaned}


def save_config(config: dict[str, Any]) -> bool:
    try:
        folder = os.path.dirname(CONFIG_FILE)
        if folder:
            os.makedirs(folder, exist_ok=True)
        payload = json.dumps({'directories': list(
            (config or {}).get('directories') or [])}, ensure_ascii=False,
            indent=2)
        with open(CONFIG_FILE, 'w', encoding='utf-8') as handle:
            handle.write(payload)
        return True
    except OSError as error:
        _log(f'写配置失败：{error!r}')
        return False


def category_name(path: str) -> str:
    name = os.path.basename(os.path.abspath(str(path or '')).rstrip('\\/'))
    return name or '我的脚本'


def directories() -> list[dict[str, Any]]:
    """配置里的目录（**过滤掉已经不存在的** ✓）"""
    return [item for item in load_config()['directories']
            if os.path.isdir(item['path'])]


def add_directory(path: str, kind: str = 'indicator',
                  category: str = '') -> dict[str, Any]:
    """登记一个目录（存在才登记；重复则更新 kind ✓）"""
    path = os.path.abspath(os.path.expanduser(str(path or '')))
    if not os.path.isdir(path):
        return {'ok': False, 'error': f'目录不存在：{path}'}
    kind = 'strategy' if kind == 'strategy' else 'indicator'
    config = load_config()
    entries = config['directories']
    for item in entries:
        if os.path.abspath(item['path']) == path:
            item['kind'] = kind
            if category:
                item['category'] = category
            save_config(config)
            return {'ok': True, 'path': path, 'kind': kind,
                    'category': item['category'], 'updated': True}
    entry = {'path': path, 'kind': kind,
             'category': category or category_name(path)}
    entries.append(entry)
    save_config(config)
    return {'ok': True, 'path': path, 'kind': kind,
            'category': entry['category'], 'updated': False}


def remove_directory(path_or_category: str) -> bool:
    config = load_config()
    key = str(path_or_category or '')
    kept = [item for item in config['directories']
            if item['path'] != key and item['category'] != key]
    if len(kept) == len(config['directories']):
        return False
    config['directories'] = kept
    return save_config(config)


# ------------------------------------------------------------------ 扫描
#: `(path, mtime) → module`：指标每拍重算时不要反复 exec 用户脚本 ✓
_MODULE_CACHE: dict[Any, Any] = {}


def _heal_generated_script(py_path: str) -> None:
    """老版本生成的脚本补上 TradingView 依赖导入（只碰我们自己的文件 ✓）"""
    try:
        with open(py_path, 'r', encoding='utf-8') as handle:
            head = handle.read(400)
    except OSError:
        return
    if 'tradingview import' in head:
        return
    if not head.startswith('# coding: utf-8'):
        return
    try:
        from . import tv_page as _tv
        with open(py_path, 'r', encoding='utf-8') as handle:
            text = handle.read()
        _tv._ensure_tv_import(text, py_path)
    except Exception:                                            # noqa: BLE001
        ...


def _retry_with_tv_import(spec: Any, py_path: str, name: str,
                          stamp: Any) -> Optional[Any]:  # noqa: UP045
    """NameError 时给**我们自己生成的**脚本补 `tradingview import *` 再试一次 ✓"""
    try:
        from . import tv_page as _tv
        with open(py_path, 'r', encoding='utf-8') as handle:
            text = handle.read()
        fixed = _tv._ensure_tv_import(text, py_path)
    except Exception:                                            # noqa: BLE001
        return None
    if not fixed or fixed == text:
        return None
    retry = importlib.util.module_from_spec(spec)
    sys.modules[name] = retry
    try:
        with _protect_stdio():
            spec.loader.exec_module(retry)
    except Exception:                                            # noqa: BLE001
        sys.modules.pop(name, None)
        return None
    setattr(retry, _LOCK_MARK, py_path)
    for old_stamp in list(_MODULE_CACHE):
        if old_stamp[0] == stamp[0] and old_stamp != stamp:
            _MODULE_CACHE.pop(old_stamp, None)
    _MODULE_CACHE[stamp] = retry
    return retry


def _import_file(py_path: str) -> Optional[Any]:  # noqa: UP045
    """按路径导入模块（不污染 sys.path；同名互相不覆盖 ✓）"""
    with _IMPORT_LOCK:
        return _import_file_locked(py_path)


def _import_file_locked(py_path: str) -> Optional[Any]:  # noqa: UP045
    try:
        stamp = (os.path.abspath(str(py_path)), os.path.getmtime(py_path))
    except OSError:
        return None
    cached = _MODULE_CACHE.get(stamp)
    if cached is not None:
        return cached
    # ★ 我们自己生成的脚本（头部是 `# coding: utf-8` + `from minibt import …`）
    #   如果缺 `from minibt.indicators.tradingview import *`，先补上再 import ——
    #   否则类体里的 `np` / `LineStyle` 会在**实例化**时 `NameError`
    #   （用户 2026-11-02 实测：卡片缩略图 / 加到图表都算不出来 ✗）
    _heal_generated_script(py_path)
    name = f'desk_personal_{abs(hash(stamp))}'
    spec = importlib.util.spec_from_file_location(name, py_path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        with _protect_stdio():
            spec.loader.exec_module(module)
        # ★ 用户文件里的 **`Stop` 子类**自动登记到 `BtStop`（`BtStop.MyStop` ✓）：
        #   教程常把 `BtStop.MyStop = MyStop` 写在 `if __name__ == "__main__"`
        #   里 → desk import 模块时不执行 → 策略里 `stop=BtStop.MyStop` 是 None
        #   （止损不生效 / `'NoneType' object has no attribute 'close'` ✗）
        try:
            from ..stop import register_module_stops
            register_module_stops(module)
        except Exception:                                        # noqa: BLE001
            ...
    except Exception as error:                                   # noqa: BLE001
        sys.modules.pop(name, None)
        # ★ 老版本「指标和策略」生成的脚本缺 TradingView 依赖导入
        #   （`LineStyle` / `Plot` …）→ 补一行后**重试一次**（用户 2026-11-02 实测）；
        #   其它错误（含重试后的错误）照旧「只提示一次 + 跳过」✓
        if isinstance(error, NameError):
            retry = _retry_with_tv_import(spec, py_path, name, stamp)
            if retry is not None:
                return retry
            error = NameError(f'{error}（已尝试补 TradingView 依赖导入）')
        # 同一个文件（同一 mtime）只提示一次：否则每保存一次都刷一屏 ✗
        stamp = (py_path, os.path.getmtime(py_path))
        if stamp not in _BROKEN_FILES:
            _BROKEN_FILES.add(stamp)
            hint = ''
            if isinstance(error, SyntaxError):
                hint = (f'（第 {error.lineno or 0} 行：{error.msg}）'
                        '—— 修好保存后会自动重新加载')
            elif isinstance(error, (TypeError, NameError, AttributeError,
                                    ImportError)):
                # ★ 最常见的原因：脚本用的 API 比**当前运行的 minibt** 新
                #   ——典型是 `python -m minibt` 用到了 site-packages 里的旧版
                #   （用户 2026-11-27：`Config(multi_period_layout=…)` 报
                #    TypeError、`RollingVolumeProfile` 报 NameError，都是这个）
                #   把**错误原文 + 版本 + 安装路径**打出来，一眼能看出来 ✓
                hint = (f' —— {error}'
                        f'（当前 minibt {_running_version()} @ {_running_root()}；'
                        '脚本可能要用更新的版本，或从仓库根目录启动 desk）')
            else:
                hint = f' —— {error}'
            _log(f'跳过 {os.path.basename(py_path)}：{type(error).__name__}{hint}')
        return None
    setattr(module, _LOCK_MARK, py_path)
    try:
        from . import security as _security
        _security.bind_module(module)
    except Exception:                                            # noqa: BLE001
        ...
    try:
        with open(py_path, encoding='utf-8', errors='ignore') as handle:
            source_text = handle.read()
        setattr(module, '__desk_uses_security__',
                'request_security' in source_text or 'security(' in source_text)
    except Exception:                                            # noqa: BLE001
        ...
    # 同一路径旧 mtime 的缓存删掉，避免越积越多 ✓
    for old_stamp in list(_MODULE_CACHE):
        if old_stamp[0] == stamp[0] and old_stamp != stamp:
            _MODULE_CACHE.pop(old_stamp, None)
    _MODULE_CACHE[stamp] = module
    return module


def _running_version() -> str:
    """当前运行的 minibt 版本（日志里排查"是不是装的旧版"用 ✓）"""
    try:
        from .. import __version__ as version
        return str(version or '?')
    except Exception:                                            # noqa: BLE001
        return '?'


def _running_root() -> str:
    """当前运行的 minibt 安装位置（区分仓库 / site-packages ✓）"""
    try:
        import minibt as _pkg
        return os.path.dirname(os.path.abspath(str(_pkg.__file__)))
    except Exception:                                            # noqa: BLE001
        return '?'


def _python_files(path: str) -> list[str]:
    try:
        names = sorted(os.listdir(path))
    except OSError:
        return []
    result = []
    for name in names:
        if name.startswith('_') or not name.endswith('.py'):
            continue
        full = os.path.join(path, name)
        if os.path.isfile(full):
            result.append(full)
    return result


#: 函数式指标里第一个参数常见的名字（K 线 DataFrame ✓）
FRAME_PARAM_NAMES = {'df', 'data', 'source', 'frame', 'kline', 'klines',
                     'bars', 'ohlc', 'kl', 'k'}


def _takes_frame(func) -> bool:
    """这个函数像不像**函数式指标**（`func(frame, ...)`）✓

    `tutorials/basic/signal_stop.py` 这种**测试脚本**里是一堆
    `def test_1_baseline(): ...` / `def test_20_mixed_callback_args(plot=False,
    gui=None)` —— 以前被当成"函数式指标"调用 → `TypeError: takes 0 positional
    arguments but 1 was given`，一屏 20 条报错（用户实测 ✗）。

    判定规则：**第一个位置参数**要么是必填（`def calc(df, n=20)`），
    要么名字就是 `df/data/source/frame/kline…`（允许 `=None` 那种默认值）。
    """
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return False
    positional = [parameter for parameter in signature.parameters.values()
                  if parameter.kind in (inspect.Parameter.POSITIONAL_ONLY,
                                        inspect.Parameter.POSITIONAL_OR_KEYWORD)]
    if not positional:
        return any(parameter.kind is inspect.Parameter.VAR_POSITIONAL
                   for parameter in signature.parameters.values())
    first = positional[0]
    if first.default is inspect.Parameter.empty:
        return True
    return str(first.name).strip().lower() in FRAME_PARAM_NAMES


def _params_of(func) -> list[dict[str, Any]]:
    """函数签名 → 参数表（跳过 df/source/self 等 ✓）"""
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return []
    skip = {'df', 'data', 'source', 'self', 'kline', 'frame'}
    params = []
    for index, (name, parameter) in enumerate(signature.parameters.items()):
        if name in skip or name.startswith('_'):
            continue
        if parameter.kind in (inspect.Parameter.VAR_POSITIONAL,
                              inspect.Parameter.VAR_KEYWORD):
            continue
        default = parameter.default
        if default is inspect.Parameter.empty:
            continue
        if not isinstance(default, (bool, int, float, str)):
            continue
        kind = ('float' if isinstance(default, float)
                else ('int' if isinstance(default, int)
                      and not isinstance(default, bool)
                      else ('bool' if isinstance(default, bool) else 'str')))
        params.append({'name': name, 'default': default, 'type': kind})
    return params


def _file_stem(py_path: str) -> str:
    return os.path.splitext(os.path.basename(str(py_path or '')))[0]


def _split_key(key: str) -> tuple[str, str, str]:
    """`pi:<分类>/<名字>` → ``(分类, '', 名字)``

    `pi:<分类>/<文件>#<名字>` → ``(分类, 文件, 名字)``（同名指标在不同文件时 ✓）
    """
    text = str(key or '')
    if text.startswith(PREFIX):
        text = text[len(PREFIX):]
    category, _, rest = text.partition('/')
    stem, sep, name = rest.partition('#')
    if not sep:
        return category, '', rest
    return category, stem, name



#: 扫描结果缓存（`kind` → (时间戳, 条目)）；`scan()` 要 import 每个脚本，
#: 100 个文件能花好几秒 → **不能**在启动时同步跑（会把界面冻住 ✗）
_SCAN_CACHE: dict[str, tuple[float, list]] = {}
_SCAN_LOCK = threading.Lock()
_SCAN_BUSY: dict[str, bool] = {}
#: 缓存多久算过期（秒）；文件改动本身靠 `_import_file` 的 mtime 缓存兜住 ✓
SCAN_TTL = 30.0


def cached(kind: str = 'indicator') -> list:
    """**只看缓存**（不 import 任何脚本 → 立即返回 ✓）

    缓存过期 / 冷启动时返回上一次的结果（可能空），并**在后台**刷新 ✓
    """
    with _SCAN_LOCK:
        hit = _SCAN_CACHE.get(str(kind))
    return list(hit[1]) if hit else []


def scan_async(kind: str = 'indicator', on_ready=None,
               ttl: float = SCAN_TTL) -> list:
    """拿缓存（可能是旧的 → 立即返回），过期就在**后台线程**重扫 ✓

    为什么要它（用户 2026-12-09：「启动动画卡着不动、鼠标变成转圈」）：
    desk 启动时前端会要 `favorites` / 指标选择器，`picker_items()` 里
    `personal.scan()` 要 import 全部个人脚本（`tutorials/` + `我的脚本`
    上百个文件，实测 4.6s）→ **Qt 主线程被占满** → 启动动画停住、界面假死 ✗
    现在：先返回缓存（首帧瞬间），后台算完再调 `on_ready(items)` 让调用方补推 ✓
    """
    kind = str(kind or 'indicator')
    with _SCAN_LOCK:
        hit = _SCAN_CACHE.get(kind)
        items = list(hit[1]) if hit else []
        fresh = bool(hit) and (time.monotonic() - hit[0]) < max(1.0, ttl)
        busy = bool(_SCAN_BUSY.get(kind))
    # ★ 把 `on_ready` 也交给后台线程：这样后台结果只回**一次**（最新的那次 ✓）
    if fresh or busy:
        return items
    with _SCAN_LOCK:
        if _SCAN_BUSY.get(kind):
            return items
        _SCAN_BUSY[kind] = True

    def work() -> None:
        try:
            fresh_items = scan(kind)
        except Exception:                                        # noqa: BLE001
            fresh_items = []
        with _SCAN_LOCK:
            _SCAN_CACHE[kind] = (time.monotonic(), list(fresh_items))
            _SCAN_BUSY[kind] = False
        if on_ready is not None:
            try:
                on_ready(list(fresh_items))
            except Exception:                                    # noqa: BLE001
                ...

    threading.Thread(target=work, name=f'personal-scan-{kind}',
                     daemon=True).start()
    return items


def scan(kind: str = 'indicator') -> list[dict[str, Any]]:
    """扫描所有登记的目录 → 菜单条目（指标：函数；策略：Strategy 子类 ✓）

    ★ **同名指标去重**：不同文件里都叫 `CompressedCandle` 时（如
    `tutorials/styles/03_category.py` 和 `06_overlap.py`），以前 key 完全一样
    ``pi:styles/CompressedCandle`` → 菜单里看不出区别，后端 `compute` 按“第一个
    找到的”算 → 用户在 06 里设的 `overlap=True` 实际用的是 03 那个（副图）✗。
    现在同名时 key 变成 ``pi:<分类>/<文件>#<名字>``，并按文件区分显示 ✓
    """
    out: list[dict[str, Any]] = []
    for entry in directories():
        if entry['kind'] != kind:
            continue
        category = entry['category']
        for py_path in _python_files(entry['path']):
            module = _import_file(py_path)
            if module is None:
                continue
            file_name = os.path.basename(py_path)
            if kind == 'indicator':
                out.extend(_scan_indicators(module, category, py_path,
                                            file_name))
            else:
                out.extend(_scan_strategies(module, category, py_path,
                                            file_name))
    return _disambiguate(out)


def _scan_strategies(module, category: str, py_path: str,
                     file_name: str) -> list[dict[str, Any]]:
    """一个模块里的策略类（`Strategy` 子类）✓"""
    out: list[dict[str, Any]] = []
    for name, obj in vars(module).items():
        if name.startswith('_') or not inspect.isclass(obj):
            continue
        if getattr(obj, '__module__', '') != module.__name__:
            continue
        if not _is_strategy(obj):
            continue
        out.append({
            'key': f'{PREFIX}{category}/{name}',
            'name': name,
            'category': category,
            'label': f'{name} · {category}',
            'group': f'个人策略 · {category}',
            'overlap': False,
            'params': [],
            'path': py_path,
            'file': file_name,
            'personal': True,
            'strategy': True,
        })
    return out


def _ast_defines_name(py_path: str, name: str) -> bool:
    """不执行脚本，仅看顶层是否定义了同名类 / 函数 ✓"""
    try:
        with open(py_path, encoding='utf-8', errors='ignore') as handle:
            tree = ast.parse(handle.read())
    except Exception:                                            # noqa: BLE001
        return False
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)) and node.name == name:
            return True
    return False


def _key_norm(text: Any) -> str:
    return str(text or '').lower().replace('_', '')


def entry_for_key(key: str, kind: str = 'indicator'
                  ) -> Optional[dict[str, Any]]:  # noqa: UP045
    """按单个 key 快速找个人脚本条目（**只导入需要的那个文件** ✓）

    启动恢复本地图表的个人指标时，`_preflight_personal_key()` 以前同步
    `scan()` 导入教程目录里的全部脚本（实测数秒，还会触发脚本顶层副作用）。
    这里按 key 里的分类 + 名字直接定位候选文件：先看扫描缓存，再按文件名 /
    AST 定义名挑出目标文件，只导入它 ✓。找不到返回 None（调用方自会处理）。
    """
    raw = str(key or '')
    if not raw.startswith(PREFIX):
        return None
    target_kind = 'strategy' if str(kind or '') == 'strategy' else 'indicator'
    for item in cached(target_kind):
        if str(item.get('key') or '') == raw:
            return dict(item)
    category, stem, name = _split_key(raw)
    name = str(name or '').split(':', 1)[0]
    if not category or not name:
        return None
    for directory in directories():
        if str(directory.get('kind') or '') != target_kind:
            continue
        if str(directory.get('category') or '') != category:
            continue
        exact: list[str] = []
        guess: list[str] = []
        rest: list[str] = []
        for py_path in _python_files(str(directory.get('path') or '')):
            file_stem = _file_stem(py_path)
            if stem and file_stem.lower() == str(stem).lower():
                exact.append(py_path)
            elif not stem and (file_stem.lower() == name.lower()
                               or _key_norm(file_stem) == _key_norm(name)):
                guess.append(py_path)
            else:
                rest.append(py_path)
        seen: set[str] = set()
        for py_path in exact + guess + rest:
            if py_path in seen:
                continue
            seen.add(py_path)
            likely = (py_path in exact or py_path in guess
                      or _ast_defines_name(py_path, name))
            if not likely:
                continue
            module = _import_file(py_path)
            if module is None:
                continue
            if target_kind == 'indicator':
                items = _scan_indicators(module, category, py_path,
                                         os.path.basename(py_path))
            else:
                items = _scan_strategies(module, category, py_path,
                                         os.path.basename(py_path))
            for item in items:
                if str(item.get('name') or '') == name:
                    return item
            if items and py_path in exact and not stem:
                # 旧 key 是文件级（`pi:<分类>/<文件 stem>`）→ 取该文件第一个 ✓
                return items[0]
    return None


def _disambiguate(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """同名（同分类）的指标 → key 加文件名，避免“点 06 算成 03” ✗

    名字**唯一**的保持旧 key ``pi:<分类>/<名字>``（已保存的参数 / 布局不动 ✓）；
    只有冲突的那几个才改成 ``pi:<分类>/<文件>#<名字>``。
    """
    counts: dict[tuple, int] = {}
    for entry in entries:
        if entry.get('strategy'):
            continue
        pair = (str(entry.get('category') or ''),
                str(entry.get('name') or ''))
        counts[pair] = counts.get(pair, 0) + 1
    if not any(count > 1 for count in counts.values()):
        return entries
    for entry in entries:
        pair = (str(entry.get('category') or ''),
                str(entry.get('name') or ''))
        if counts.get(pair, 0) <= 1:
            continue
        stem = _file_stem(str(entry.get('file') or ''))
        if not stem:
            continue
        entry['key'] = (f"{PREFIX}{entry.get('category')}/{stem}"
                        f"#{entry.get('name')}")
        entry['label'] = (f"{entry.get('name')}（{stem}）"
                          f"· {entry.get('category')}")
        entry['stem'] = stem
    return entries


def _is_strategy(obj) -> bool:
    try:
        from ..strategy.strategy import Strategy
        return (inspect.isclass(obj) and issubclass(obj, Strategy)
                and obj is not Strategy)
    except Exception:                                            # noqa: BLE001
        return False


# ------------------------------------------------------------------ 计算
_ALIAS_CACHE: dict[tuple, str] = {}


def resolve_key(key: str, entries=None) -> str:
    """旧工作区 / 旧布局里的 `pi:<分类>/<文件stem>` → 当前合法 key ✓

    历史版本保存过 `pi:basic/live_trading_modes`（文件级 key）；后来扫描
    指标改成 `pi:<分类>/<文件>#<类名>`（`live_trading_modes#CCI`）。
    旧工作区重启加载时仍带着老 key → `_on_add_indicator` 说“不在我的脚本里”
    （用户实测 9 格布局第 4/8 格加载失败 ✗）。

    这里兼容：精确命中 → 原样；否则按分类 + 文件名 stem 找该文件里的第一个
    指标条目（同名多文件/多类时取扫描顺序第一个）。结果按
    `(PERSONAL_ROOT, CONFIG_FILE, key)` 缓存，避免每拍扫描 ✓。
    """
    text = str(key or '')
    if not text.startswith(PREFIX):
        return text
    cache_key = (str(PERSONAL_ROOT), str(CONFIG_FILE), text)
    hit = _ALIAS_CACHE.get(cache_key)
    if hit:
        return hit
    if entries is None:
        try:
            entries = scan('indicator')
        except Exception:                                    # noqa: BLE001
            return text
    else:
        entries = list(entries)
    keys = {str(item.get('key') or '') for item in entries}
    if text in keys:
        _ALIAS_CACHE[cache_key] = text
        return text
    category, stem, name = _split_key(text)
    legacy = str(stem or name or '')
    candidates = []
    for item in entries:
        if str(item.get('category') or '') != category:
            continue
        entry_key = str(item.get('key') or '')
        entry_stem = str(item.get('stem') or '')
        if not entry_stem:
            entry_stem = _file_stem(str(item.get('file') or ''))
        if entry_key.startswith(text + '#'):
            candidates.append(item)
        elif legacy and entry_stem.lower() == legacy.lower():
            candidates.append(item)
    if candidates:
        resolved = str(candidates[0].get('key') or text)
        _ALIAS_CACHE[cache_key] = resolved
        return resolved
    _ALIAS_CACHE[cache_key] = text
    return text


def _indicator_modules(category: str, stem: str = ''):
    """遍历这个分类下（指定文件）可导入的模块 ✓

    `stem` 来自 key ``pi:<分类>/<文件>#<名字>``（同名指标区分文件）——
    为空时保持旧行为（同分类下按文件名顺序找第一个匹配的）✓
    """
    for entry in directories():
        if entry['kind'] != 'indicator' or entry['category'] != category:
            continue
        for py_path in _python_files(entry['path']):
            if stem and _file_stem(py_path).lower() != str(stem).lower():
                continue
            module = _import_file(py_path)
            if module is not None:
                yield module


def uses_security(key: str = '') -> bool:
    """该个人指标 / 策略是否使用 request.security（需主进程 provider）✓"""
    text = str(key or '')
    if not text.startswith(PREFIX):
        return False
    category, stem, name = _split_key(text)
    for module in _indicator_modules(category, stem):
        if name and not hasattr(module, name):
            continue
        if bool(getattr(module, '__desk_uses_security__', False)):
            return True
    return False


_DIGEST_CACHE: dict[tuple, str] = {}


def digest_for(key: str = '') -> str:
    """个人指标脚本代码摘要（文件内容哈希；编辑后立即变化）✓"""
    import hashlib
    text = str(key or '')
    if not text.startswith(PREFIX):
        return text
    category, stem, name = _split_key(text)
    path = ''
    for module in _indicator_modules(category, stem):
        if name and not hasattr(module, name):
            continue
        path = str(getattr(module, '__file__', '') or '')
        if path:
            break
    if not path:
        return text
    try:
        stat = os.stat(path)
        cache_key = (path, int(stat.st_mtime_ns), int(stat.st_size))
        digest = _DIGEST_CACHE.get(cache_key)
        if digest is None:
            with open(path, 'rb') as handle:
                digest = hashlib.sha1(handle.read()).hexdigest()[:16]
            _DIGEST_CACHE[cache_key] = digest
            while len(_DIGEST_CACHE) > 256:
                _DIGEST_CACHE.pop(next(iter(_DIGEST_CACHE)), None)
        return digest
    except OSError:
        return text


def _security_scope(frame, symbol: str = '', cycle: int = 0,
                    provider=None):
    """个人指标 / 策略运行时的 request.security 上下文 ✓"""
    import contextlib
    from . import security as _security
    sym, cyc = _security_frame_hints(frame)
    target_symbol = str(symbol or sym or '')
    target_cycle = int(cycle or cyc or 60)
    existing = _security.current_context()
    if existing is not None:
        if not existing.symbol and target_symbol:
            existing.symbol = target_symbol
        if existing.frame is None and frame is not None:
            existing.frame = frame
        if not existing.cycle:
            existing.cycle = target_cycle
        return contextlib.nullcontext(existing)
    return _security.security_context(
        symbol=target_symbol, cycle=target_cycle, frame=frame,
        provider=provider)


def _security_frame_hints(frame) -> tuple[str, int]:
    attrs = getattr(frame, 'attrs', None)
    if isinstance(attrs, dict):
        symbol = str(attrs.get('symbol') or attrs.get('desk_symbol') or '')
        try:
            cycle = int(attrs.get('cycle') or attrs.get('desk_cycle') or 0)
        except (TypeError, ValueError):
            cycle = 0
        if symbol or cycle:
            return symbol, cycle
    symbol = ''
    cycle = 0
    try:
        if 'symbol' in getattr(frame, 'columns', []):
            values = [str(item) for item in frame['symbol'].tolist()
                      if str(item or '')]
            if values:
                symbol = values[-1]
    except Exception:                                            # noqa: BLE001
        ...
    try:
        if 'duration' in getattr(frame, 'columns', []):
            values = [int(float(item)) for item in frame['duration'].tolist()
                      if float(item or 0) > 0]
            if values:
                cycle = values[-1]
    except Exception:                                            # noqa: BLE001
        ...
    return symbol, cycle


def compute(frame, key: str, params: Optional[dict[str, Any]] = None,  # noqa: UP045
            limit: int = 600,
            errors: Optional[dict[str, str]] = None,  # noqa: UP045
            symbol: str = '', cycle: int = 0,
            security_provider=None
            ) -> list[dict[str, Any]]:
    """算一个个人指标（``pi:<category>/<func>``）✓

    ``errors``：出错时填 ``{key: 错误信息}``（调用方据此不把指标加上去 ✓）
    """
    import numpy as np

    if frame is None or len(frame) == 0 or not str(key).startswith(PREFIX):
        return []
    # ★ 天勤占位行（datetime=0 / close=NaN）先剔掉（同 indicator_catalog ✓）
    try:
        from .protocol import drop_placeholder_bars
        frame = drop_placeholder_bars(frame)
    except Exception:                                        # noqa: BLE001
        ...
    if frame is None or len(frame) == 0:
        return []
    category, stem, name = _split_key(key)
    matched = False
    for module in _indicator_modules(category, stem):
        func = getattr(module, name, None)
        if _is_bt_indicator(func):
            # `BtIndicator` 类 → 用 KLine 实例化（带 PlotInfo 样式 ✓）
            return compute_class(frame, key, params, limit,
                                 errors=errors, symbol=symbol, cycle=cycle,
                                 security_provider=security_provider)
        if not callable(func) or not inspect.isfunction(func):
            continue
        if not _takes_frame(func):
            # 0 个位置参数（`def test_1_baseline():` 这种脚本函数）
            # → 不是指标，别调用（否则 TypeError 刷屏 ✗）
            continue
        matched = True
        values = {param['name']: param['default']
                  for param in _params_of(func)}
        values.update(params or {})
        try:
            with _security_scope(frame, symbol, cycle,
                                 security_provider):
                result = func(frame, **values)
        except Exception as error:                               # noqa: BLE001
            _log(f'计算失败 {name}：{error!r}')
            if errors is not None:
                errors[str(key)] = f'{type(error).__name__}: {error}'
            return []
        return _to_items(key, name, module, result, frame, np, limit)
    if not matched:
        resolved = resolve_key(key)
        if resolved != str(key):
            return compute(frame, resolved, params, limit, errors=errors,
                           symbol=symbol, cycle=cycle,
                           security_provider=security_provider)
    return []



def _to_items(key: str, name: str, module, result, frame, np,
              limit: int) -> list[dict[str, Any]]:
    meta = getattr(module, '__desk_indicator__', {}) or {}
    color = str(meta.get('color') or '#ffb300')
    #: 函数式多列：一列一个颜色（以前全用同一个 `color` ✗）
    palette = ('#f6c343', '#2196f3', '#e91e63', '#26a69a',
               '#9c27b0', '#ff9800', '#00bcd4', '#8bc34a')
    stamps = []
    for value in frame['datetime'].tolist():
        try:
            from .protocol import to_seconds
            stamps.append(to_seconds(value))
        except (TypeError, ValueError):
            stamps.append(0)
    columns: list[str] = []
    matrix = None
    if isinstance(result, np.ndarray):
        matrix = result if result.ndim == 2 else result.reshape(-1, 1)
    elif hasattr(result, 'columns'):
        columns = [str(column) for column in result.columns]
        matrix = result.to_numpy()
    elif hasattr(result, 'to_numpy'):
        matrix = result.to_numpy().reshape(-1, 1)
    if matrix is None or not len(matrix):
        return []
    rows = matrix.shape[0]
    offset = max(0, len(stamps) - rows)
    out = []
    for index in range(matrix.shape[1]):
        label = columns[index] if index < len(columns) else name
        series = []
        for row in range(rows):
            try:
                number = float(matrix[row][index])
            except (TypeError, ValueError, IndexError):
                number = None
            position = offset + row
            if position >= len(stamps):
                break
            # 保留 NaN 空白点，LWC 才会在缺口处断线 ✓
            if number is None or number != number:  # noqa: PLR0124
                series.append([stamps[position], None])
                continue
            series.append([stamps[position], number])
        if not series:
            continue
        out.append({
            'key': f'{key}:{label}',
            'label': f'{name}.{label}' if len(columns) > 1 else name,
            'overlay': bool(meta.get('overlap')),
            # ★ 同一个指标的列共用**一个副图**（以前一列一个 pane ✗）
            'pane': name,
            'kind': 'line',
            # 多列 → 按列取色（单列仍用 meta.color ✓）
            'color': (palette[index % len(palette)]
                      if len(columns) > 1 else color),
            'data': series[-int(limit):],
        })
    return out


# --------------------------------------------------------------- 编辑器（P46）
#: 默认个人目录（首次使用时自动建 + 登记 ✓）
PERSONAL_ROOT = os.path.join(os.path.expanduser('~'), '.minibt', 'personal')

#: 两种源码（指标 / 策略）→ 子目录名
KIND_DIRS = {'indicator': 'indicators', 'strategy': 'strategies'}

#: 单文件大小上限（超过就不让编辑，避免把 20MB 的日志当代码打开 ✗）
MAX_SOURCE_BYTES = 512 * 1024

#: 编辑器里**可以打开**的文本类文件（用户 2026-11：支持更多格式 ✓）
TEXT_SUFFIXES = (
    # Python / 数据
    '.py', '.pyi', '.ipynb', '.json', '.jsonl', '.jsonc', '.csv', '.tsv',
    '.dat', '.ndjson',
    # 文档
    '.md', '.markdown', '.rst', '.txt', '.log', '.tex',
    # 配置
    '.yaml', '.yml', '.toml', '.ini', '.cfg', '.conf', '.env', '.properties',
    '.editorconfig', '.gitignore', '.dockerignore',
    # 脚本 / 构建
    '.sh', '.bash', '.zsh', '.bat', '.cmd', '.ps1', '.makefile', '.mk',
    # 前端 / 网页
    '.html', '.htm', '.css', '.scss', '.less', '.js', '.jsx', '.mjs', '.cjs',
    '.ts', '.tsx', '.vue', '.svelte',
    # 其它语言（AI 读源码 / 改代码都要能打开 ✓）
    '.c', '.h', '.cpp', '.hpp', '.cc', '.cs', '.java', '.kt', '.go', '.rs',
    '.rb', '.php', '.pl', '.lua', '.sql', '.r', '.m', '.swift', '.dart',
    '.scala', '.vb', '.asm', '.gradle', '.cmake', '.proto',
    # 图表 / 数据交换
    '.svg', '.xml', '.xsl', '.plist', '.graphql', '.gql',
    # 日志 / 其它
    '.text', '.out', '.err', '.diff', '.patch',
)

#: **图片 / 图表**（用户 2026-11：PI 助手「至少可以支持图表的打开」✓）
IMAGE_SUFFIXES = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.ico',
                  '.svg')
#: 图片预览的大小上限（8MB；再大就别塞进 JS 了 ✗）
MAX_IMAGE_BYTES = 8 * 1024 * 1024


#: 没有扩展名但也是文本的常见文件（Makefile / .gitignore / .env …）✓
TEXT_BASENAMES = ('makefile', 'dockerfile', 'gitignore', 'dockerignore',
                  'editorconfig', '.env', '.gitignore', '.dockerignore',
                  '.editorconfig', 'requirements', 'license', 'readme')


def is_text_file(path: str) -> bool:
    """能不能在编辑器里打开（按**后缀**判断，不问内容 ✓）"""
    name = str(path or '')
    base = os.path.basename(name).lower()
    if base in TEXT_BASENAMES or base.lstrip('.') in TEXT_BASENAMES:
        return True
    return os.path.splitext(name.lower())[1] in TEXT_SUFFIXES


def is_image_file(path: str) -> bool:
    """是不是图片 / 图表文件（PNG / JPG / SVG… → 走**预览** ✓）"""
    return os.path.splitext(str(path or '').lower())[1] in IMAGE_SUFFIXES


#: 指标模板（`BtIndicator` + 一个函数式入口；保存后能在「指标 → 个人」里加到图上）
INDICATOR_TEMPLATE = '''# -*- coding: utf-8 -*-
"""__NAME__ — 个人指标（minibt desk 编辑器生成）

两种写法 desk 都能直接加到图上：

1. **函数**：第一个参数是 K 线 DataFrame，返回 Series / DataFrame；
2. **`BtIndicator` 类**：写 `next()`（返回线数据），`lines` / `params` /
   `overlap` 由框架读成 PlotInfo（主图 or 副图、颜色、虚线都对 ✓）。

改完 Ctrl+S，就能在「指标 → 个人」里看到；点「加到图表」直接上屏。
"""
from minibt import BtIndicator


def __NAME__(frame, length: int = 20, color: str = '#ffb300'):
    """函数式指标：收盘价均线（desk 默认入口 ✓）"""
    close = frame['close']
    return close.rolling(int(length)).mean().rename('ma')


class __NAME___indicator(BtIndicator):
    """类式指标：`next()` 返回一条线（`overlap=True` = 画在主图 ✓）"""

    lines = ('ma',)
    params = dict(length=20)
    overlap = True

    def next(self):
        return self.close.rolling(int(self.params.length)).mean()
'''

STRATEGY_TEMPLATE = '''# -*- coding: utf-8 -*-
"""__NAME__ — 个人策略（minibt desk 编辑器生成）

⚠ desk 里**不能**直接跑策略（没有回测引擎）；写好后用：

    from minibt import Bt
    Bt(strategy=__NAME__).run()

`self.get_kline()` 拿到 K 线（不传参数 = 用回测/看盘给的那一份 ✓）。
"""
from minibt import Strategy


class __NAME__(Strategy):
    """示例：双均线交叉"""

    params = dict(fast=5, slow=20, size=1)

    def __init__(self):
        self.kline = self.get_kline()
        close = self.kline.close
        self.fast = close.rolling(int(self.params.fast)).mean()
        self.slow = close.rolling(int(self.params.slow)).mean()

    def next(self):
        fast = self.fast[-1]
        slow = self.slow[-1]
        if fast != fast or slow != slow:
            return
        if fast > slow and self.position == 0:
            self.buy(size=self.params.size)
        elif fast < slow and self.position > 0:
            self.sell(size=self.position)
'''


def ensure_directories() -> dict[str, str]:
    """保证两个默认目录存在并**登记**到配置里（幂等 ✓）"""
    out: dict[str, str] = {}
    for kind, folder in KIND_DIRS.items():
        path = os.path.join(PERSONAL_ROOT, folder)
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as error:
            _log(f'创建目录失败 {path}: {error!r}')
            continue
        out[kind] = path
        config = load_config()
        entries = config.get('directories') or []
        real = os.path.abspath(path)
        match = next((item for item in entries
                      if os.path.abspath(str(item.get('path') or '')) == real),
                     None)
        if match is None:
            add_directory(path, kind=kind,
                          category='我的指标' if kind == 'indicator'
                          else '我的策略')
            continue
        # ★ 已经登记过、但 kind 不对（`strategies` 被记成 indicator 就永远
        #   `scan('strategy')` 扫不到 → 菜单里没有策略，用户 2026-11-02 实测 ✗）
        if str(match.get('kind') or '') != kind:
            match['kind'] = kind
            save_config(config)
    return out


def _safe_file(name: str, kind: str = 'indicator') -> Optional[str]:  # noqa: UP045
    """``名称`` → 磁盘路径（只允许**本目录内**的 .py，防目录穿越 ✗）"""
    folder = os.path.join(PERSONAL_ROOT, KIND_DIRS.get(kind, 'indicators'))
    raw = str(name or '').strip()
    # 带路径分隔符的名字**直接拒绝**（比静默改名更不容易让人困惑 ✓）
    if any(char in raw for char in ('/', chr(92))) or '..' in raw:
        return None
    text = os.path.basename(raw)
    if not text:
        return None
    if not text.endswith('.py'):
        text += '.py'
    bad = ('\\', '/', ':', '*', '?', '"', '<', '>', '|')
    if any(char in text for char in bad):
        return None
    return os.path.join(folder, text)


def _entries(kind: str) -> list[dict[str, Any]]:
    """某个 kind 的文件清单（默认目录 + 用户登记的目录 ✓）"""
    ensure_directories()
    items: list[dict[str, Any]] = []
    seen = set()
    for entry in directories():
        if entry['kind'] != kind:
            continue
        for path in _python_files(entry['path']):
            real = os.path.abspath(path)
            if real in seen:
                continue
            seen.add(real)
            try:
                size = os.path.getsize(real)
                mtime = os.path.getmtime(real)
            except OSError:
                size, mtime = 0, 0.0
            items.append({
                'name': os.path.basename(real),
                'path': real,
                'kind': kind,
                'category': entry['category'],
                'default': os.path.abspath(entry['path']).startswith(
                    os.path.abspath(PERSONAL_ROOT)),
                'size': size,
                'mtime': mtime,
                'editable': size <= MAX_SOURCE_BYTES,
            })
    items.sort(key=lambda item: (not item['default'],
                                 str(item['category']).lower(),
                                 item['name'].lower()))
    return items


def list_files() -> dict[str, Any]:
    """编辑器文件树：``{indicators: [...], strategies: [...], root: ...}`` ✓"""
    ensure_directories()
    return {'root': PERSONAL_ROOT,
            'indicators': _entries('indicator'),
            'strategies': _entries('strategy')}


#: **在编辑器里打开过**的文件（绝对路径，LRU）—— 打开过的都允许保存 ✓
#:
#: 以前只允许写「个人目录 / 已登记目录 / 当前资源管理器根目录内的文件」，
#: 从仓库其它地方打开的文件（如 `tutorials/...`、`minibt/indicators/...`）
#: 点保存就弹「只能保存个人目录 / 当前资源管理器根目录内的文件」（用户实测 ✗）。
#: 现在：**只要是在编辑器里打开过的文件都能保存**（用户要求 ✓），
#: 写盘入口仍是「先打开、后保存」两步，HTTP 端不能凭空写任意路径 ✓。
_OPENED: "Ordereddict[str, None]" = OrderedDict()  # noqa: UP037 F821
_OPENED_MAX = 256


def remember_opened(path: str) -> None:
    """记住一个「已打开」的文件（保存白名单 ✓）"""
    real = os.path.abspath(str(path or ''))
    if not real:
        return
    _OPENED[real] = None
    _OPENED.move_to_end(real)
    while len(_OPENED) > _OPENED_MAX:
        _OPENED.popitem(last=False)


def opened_files() -> list:
    """已打开过的文件（测试 / 诊断用 ✓）"""
    return list(_OPENED)


def is_opened(path: str) -> bool:
    real = os.path.abspath(str(path or ''))
    return bool(real) and real in _OPENED


#: 图片翻页名单最多列多少个（一个目录里几百张图足够 ✓）
IMAGE_SIBLING_LIMIT = 400


def _natural_key(name: str) -> tuple:
    """自然排序：`2.png` 排在 `10.png` 前面（用户 2026-11：翻页顺序要对 ✓）"""
    import re
    parts = re.split(r'(\d+)', str(name or '').lower())
    return tuple((0, int(part)) if part.isdigit() else (1, part)
                 for part in parts if part != '')


def image_siblings(path: str, limit: int = IMAGE_SIBLING_LIMIT) \
        -> list[dict[str, str]]:
    """**同一个目录**里的全部图片 → `[{name, path}]`（← → 翻页用 ✓）

    只列当前这一层（不递归），按自然序（1, 2, 10…）；含当前这张。
    """
    real = os.path.abspath(str(path or ''))
    folder = os.path.dirname(real)
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    rows = [name for name in names
            if is_image_file(name) and os.path.isfile(os.path.join(folder, name))]
    rows.sort(key=_natural_key)
    return [{'name': name, 'path': os.path.join(folder, name)}
            for name in rows[:limit]]


def read_image(path: str) -> dict[str, Any]:
    """读图片 / 图表 → `data:` URL（编辑器里只读预览 ✓）"""
    import base64
    import mimetypes
    real = os.path.abspath(str(path or ''))
    if not is_image_file(real) or not os.path.isfile(real):
        return {'ok': False, 'error': f'文件不存在 / 不是图片：{real}'}
    size = os.path.getsize(real)
    if size > MAX_IMAGE_BYTES:
        return {'ok': False,
                'error': f'图片太大（{size // 1024} KB），不预览'}
    mime = mimetypes.guess_type(real)[0] or 'image/png'
    if real.lower().endswith('.svg'):
        mime = 'image/svg+xml'
    try:
        with open(real, 'rb') as handle:
            raw = handle.read()
    except OSError as error:
        return {'ok': False, 'error': f'读取失败：{error!r}'}
    encoded = base64.b64encode(raw).decode('ascii')
    remember_opened(real)
    # ★ 用户 2026-11：图表页左右各一个箭头 → 翻**目录内所有图片** ✓
    siblings = image_siblings(real)
    here = os.path.normcase(real)
    index = next((pos for pos, item in enumerate(siblings)
                  if os.path.normcase(item['path']) == here), -1)
    return {'ok': True, 'path': real, 'name': os.path.basename(real),
            'kind': 'image', 'mime': mime,
            'data': f'data:{mime};base64,{encoded}',
            'size': size, 'mtime': os.path.getmtime(real),
            'siblings': siblings, 'index': index}


def read_file(path: str) -> dict[str, Any]:
    """读一个文本文件（`.py` 之外也支持 md / txt / json… ✓）；图片走 preview ✓"""
    real = os.path.abspath(str(path or ''))
    if is_image_file(real) and os.path.isfile(real):
        return read_image(real)
    if not is_text_file(real) or not os.path.isfile(real):
        return {'ok': False, 'error': f'文件不存在 / 不支持的类型：{real}'}
    try:
        size = os.path.getsize(real)
        if size > MAX_SOURCE_BYTES:
            return {'ok': False, 'error': f'文件太大（{size} 字节），不打开'}
        with open(real, encoding='utf-8') as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as error:
        return {'ok': False, 'error': f'读取失败：{error!r}'}
    if real.lower().endswith(('.py', '.pyi')):
        kind = ('strategy' if (os.sep + KIND_DIRS['strategy']) in real
                or 'strateg' in real.lower() else 'indicator')
    else:
        kind = 'text'
    remember_opened(real)                    # 打开过 → 允许保存 ✓
    return {'ok': True, 'path': real, 'name': os.path.basename(real),
            'kind': kind, 'text': text, 'mtime': os.path.getmtime(real)}


def check_source(text: str, filename: str = '<editor>') -> dict[str, Any]:
    """语法检查（`compile()` 只解析不执行 ✓）+ 顺带认一下类名"""
    source = str(text or '')
    try:
        compile(source, filename, 'exec')
    except SyntaxError as error:
        return {'ok': False, 'line': int(error.lineno or 0),
                'col': int(error.offset or 0),
                'error': f'{type(error).__name__}: {error.msg}'}
    except (ValueError, TypeError) as error:
        return {'ok': False, 'line': 0, 'col': 0, 'error': repr(error)}
    import ast as _ast
    kinds = []
    try:
        tree = _ast.parse(source)
        for node in tree.body:
            if not isinstance(node, _ast.ClassDef):
                continue
            bases = [getattr(base, 'id', getattr(base, 'attr', ''))
                     for base in node.bases]
            if 'BtIndicator' in bases:
                kinds.append({'kind': 'indicator', 'name': node.name})
            elif 'Strategy' in bases:
                kinds.append({'kind': 'strategy', 'name': node.name})
    except SyntaxError:
        pass
    return {'ok': True, 'line': 0, 'col': 0, 'error': '', 'defines': kinds}


def _under_root(path: str, root: str) -> bool:
    real = os.path.abspath(str(path or ''))
    base = os.path.abspath(str(root or ''))
    return bool(real and base) and (real == base or
                                    real.startswith(base + os.sep))


def _personal_kind_for_path(path: str) -> str:
    """是不是个人指标 / 策略文件；返回 ``indicator`` / ``strategy`` / ``''`` ✓

    只有个人目录里的 `.py` 才做完整预检：仓库里打开的普通 Python 文件
    保存时仍然只做语法检查，避免误伤非 desk 脚本 ✓
    """
    real = os.path.abspath(str(path or ''))
    if not real:
        return ''
    root = os.path.abspath(PERSONAL_ROOT)
    if real.startswith(root + os.sep):
        rel = real[len(root) + 1:].replace('\\', '/').lower()
        if rel.startswith('strategies/') or rel == 'strategies':
            return 'strategy'
        if rel.startswith('indicators/') or rel == 'indicators':
            return 'indicator'
    for entry in directories():
        if _under_root(real, entry.get('path') or ''):
            return 'strategy' if str(entry.get('kind')) == 'strategy' else (
                'indicator')
    return ''


def write_file(path: str, text: str, *, check: bool = True,
               root: str = '') -> dict[str, Any]:
    """保存（先语法检查，报错就不写盘）

    ``root`` = 编辑器当前资源管理器根目录；不传时允许个人目录 / 已登记目录。
    **在编辑器里打开过的文件一律允许保存**（`remember_opened()`，用户要求 ✓
    —— 以前从仓库其它目录打开的文件保存会弹「只能保存个人目录 …」✗）。
    写盘仍是「先打开、后保存」两步，HTTP / 编辑器命令不能凭空写任意路径 ✓
    """
    real = os.path.abspath(str(path or ''))
    if not is_text_file(real):
        return {'ok': False, 'error': '只能保存文本类文件（.py / .md / .txt …）'}
    # ★ 打开过的文件 → 直接允许保存（任何目录 ✓）
    if is_opened(real):
        allowed = True
    elif root:
        allowed = _under_root(real, root)
    else:
        allowed = _under_root(real, PERSONAL_ROOT) or any(
            _under_root(real, entry.get('path') or '')
            for entry in directories())
    if not allowed:
        return {'ok': False, 'error': '只能保存个人目录 / 打开过的文件 / '
                                      '当前资源管理器根目录内的文件'}
    # 非 Python 文件不做语法检查（md / json / txt 没有 Python 语法 ✓）
    check = bool(check) and real.lower().endswith(('.py', '.pyi'))
    folder = os.path.dirname(real) or PERSONAL_ROOT
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as error:
        return {'ok': False, 'error': f'创建目录失败：{error!r}'}
    if check:
        result = check_source(text, real)
        if not result.get('ok'):
            return {'ok': False, 'error': result.get('error', '语法错误'),
                    'line': result.get('line', 0), 'col': result.get('col', 0)}
        # ★ A5：个人指标 / 策略保存前做 AST + 合成数据冒烟预检（缺入口只警告
        #   → 允许保存辅助模块；危险调用 / 运行时报错直接拒绝，不写盘 ✓）
        kind = _personal_kind_for_path(real)
        if kind:
            try:
                from . import indicator_preflight as _pf
                pre = _pf.preflight_source_safe(
                    str(text or ''), real, kind=kind, smoke=True,
                    require_entry=False, timeout=_pf.DEFAULT_TIMEOUT)
                if not pre.get('ok'):
                    return {
                        'ok': False,
                        'error': str(pre.get('error') or '预检失败'),
                        'line': int(pre.get('line') or 0),
                        'col': int(pre.get('col') or 0),
                        'stage': str(pre.get('stage') or 'preflight'),
                        'preflight': pre,
                    }
            except Exception as error:                           # noqa: BLE001
                _log(f'预检异常（跳过）：{error!r}')
    try:
        with open(real, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(str(text or ''))
    except OSError as error:
        return {'ok': False, 'error': f'写入失败：{error!r}'}
    return {'ok': True, 'path': real, 'name': os.path.basename(real),
            'mtime': os.path.getmtime(real)}


def delete_file(path: str) -> dict[str, Any]:
    """删文件（只能删个人目录 / 登记目录里的 ✓）"""
    real = os.path.abspath(str(path or ''))
    if not real.endswith('.py') or not os.path.isfile(real):
        return {'ok': False, 'error': '文件不存在'}
    root = os.path.abspath(PERSONAL_ROOT)
    allowed = any(real.startswith(os.path.abspath(entry['path']))
                  for entry in directories())
    if not real.startswith(root) and not allowed:
        return {'ok': False, 'error': '只能删除个人目录里的文件'}
    try:
        os.remove(real)
    except OSError as error:
        return {'ok': False, 'error': f'删除失败：{error!r}'}
    return {'ok': True, 'path': real}


def create_file(kind: str, name: str,
                overwrite: bool = False, template: str = '') -> dict[str, Any]:
    """按模板新建（指标 / 策略 ✓；可选 `template` 选用模板目录中的模板）"""
    kind = 'strategy' if kind == 'strategy' else 'indicator'
    target = _safe_file(name, kind)
    if target is None:
        return {'ok': False, 'error': '文件名不合法'}
    if os.path.exists(target) and not overwrite:
        return {'ok': False, 'error': f'已存在：{os.path.basename(target)}',
                'exists': True, 'path': target}
    title = os.path.splitext(os.path.basename(target))[0]
    source = ''
    if template:
        try:
            from . import developer as _developer
            source = _developer.template_source(template, title) or ''
        except Exception:                                       # noqa: BLE001
            source = ''
    if source:
        text = source.replace('__NAME__', title)
    else:
        base_template = (STRATEGY_TEMPLATE if kind == 'strategy'
                         else INDICATOR_TEMPLATE)
        text = base_template.replace('__NAME__', title)
    result = write_file(target, text, check=False)
    if not result.get('ok'):
        return result
    ensure_directories()
    return {'ok': True, 'path': target, 'name': os.path.basename(target),
            'kind': kind, 'text': text}


def reload_path(path: str = '') -> dict[str, Any]:
    """热重载：清掉指定文件 / 目录的模块缓存并重新扫描 ✓

    给 D4「单文件热重载」用；保存后也会自动调用 `_refresh_personal()` ✓
    """
    raw = str(path or '').strip()
    target = os.path.abspath(raw) if raw else ''
    base = os.path.normcase(target) if target else ''
    cleared = 0
    for stamp in list(_MODULE_CACHE):
        file_path = os.path.normcase(os.path.abspath(str(stamp[0])))
        if not base or file_path == base or file_path.startswith(base + os.sep):
            _MODULE_CACHE.pop(stamp, None)
            cleared += 1
    for stamp in list(_BROKEN_FILES):
        file_path = os.path.normcase(os.path.abspath(str(stamp[0])))
        if not base or file_path == base or file_path.startswith(base + os.sep):
            _BROKEN_FILES.discard(stamp)
    with _SCAN_LOCK:
        _SCAN_CACHE.clear()
    kind = ''
    if target and os.path.isfile(target):
        kind = _personal_kind_for_path(target)
        if not kind:
            kind = ('strategy' if target.lower().endswith('.py')
                    and 'strateg' in target.lower() else 'indicator')
    entries: list[dict[str, Any]] = []
    if kind:
        entries = scan(kind)
        with _SCAN_LOCK:
            _SCAN_CACHE[kind] = (time.monotonic(), list(entries))
    return {'ok': True, 'path': target, 'kind': kind, 'cleared': cleared,
            'entries': entries}


# ------------------------------------------------------- BtIndicator 类（P57）
def _bt_indicator_cls():
    """`BtIndicator` 基类（拿不到就返回 None，不影响函数式指标 ✓）"""
    try:
        from ..indicators.core import BtIndicator
        return BtIndicator
    except Exception:                                            # noqa: BLE001
        try:
            from minibt import BtIndicator
            return BtIndicator
        except Exception:                                        # noqa: BLE001
            return None


def _is_bt_indicator(obj) -> bool:
    base = _bt_indicator_cls()
    if base is None or not inspect.isclass(obj):
        return False
    try:
        return issubclass(obj, base) and obj is not base
    except Exception:                                            # noqa: BLE001
        return False


def _class_params(cls) -> list[dict[str, Any]]:
    """`BtIndicator.params`（dict / 属性）→ 参数表 ✓"""
    raw = getattr(cls, 'params', None)
    if isinstance(raw, dict):
        items = dict(raw)
    else:
        items = {}
        for name in dir(cls):
            if name.startswith('_'):
                continue
            value = getattr(cls, name, None)
            if isinstance(value, (bool, int, float, str)):
                items[name] = value
    params = []
    for name, value in items.items():
        if not isinstance(value, (bool, int, float, str)):
            continue
        kind = ('float' if isinstance(value, float)
                else ('int' if isinstance(value, int)
                      and not isinstance(value, bool)
                      else ('bool' if isinstance(value, bool) else 'str')))
        params.append({'name': str(name), 'default': value, 'type': kind})
    params.sort(key=lambda item: item['name'])
    return params


def _scan_indicators(module, category: str, py_path: str,
                     file_name: str) -> list[dict[str, Any]]:
    """一个模块里的指标：**函数** + `BtIndicator` 子类（都列出来 ✓）"""
    meta = getattr(module, '__desk_indicator__', {}) or {}
    out: list[dict[str, Any]] = []
    for name, obj in vars(module).items():
        if name.startswith('_'):
            continue
        if getattr(obj, '__module__', '') != module.__name__:
            continue
        if inspect.isclass(obj):
            if not _is_bt_indicator(obj):
                continue
            out.append({
                'key': f'{PREFIX}{category}/{name}',
                'name': name,
                'category': category,
                'label': f'{name} · {category}',
                'group': f'个人指标 · {category}',
                'overlap': bool(_class_overlap(obj)),
                'params': _class_params(obj),
                'path': py_path,
                'file': file_name,
                'personal': True,
                'cls': True,           # 前端/后端靠它区分「类」和「函数」✓
                'lines': list(getattr(obj, 'lines', ()) or ()),
            })
            continue
        if not inspect.isfunction(obj):
            continue
        if not _takes_frame(obj):
            continue          # 0 个位置参数 = 脚本函数，不是指标 ✓
        out.append({
            'key': f'{PREFIX}{category}/{name}',
            'name': name,
            'category': category,
            'label': f'{meta.get("label") or name} · {category}',
            'group': f'个人指标 · {category}',
            'overlap': bool(meta.get('overlap')),
            'params': _params_of(obj),
            'path': py_path,
            'file': file_name,
            'personal': True,
        })
    return out


def _class_overlap(cls) -> bool:
    """类上的 `overlap`（bool / dict 都认 ✓）"""
    value = getattr(cls, 'overlap', False)
    if isinstance(value, dict):
        return any(bool(item) for item in value.values())
    return bool(value)


def compute_class(frame, key: str,
                  params: Optional[dict[str, Any]] = None,  # noqa: UP045
                  limit: int = 600,
                  errors: Optional[dict[str, str]] = None,  # noqa: UP045
                  symbol: str = '', cycle: int = 0,
                  security_provider=None
                  ) -> list[dict[str, Any]]:
    """算一个 **`BtIndicator` 类**（用 KLine 实例化 → 带 PlotInfo 样式 ✓）"""
    if frame is None or len(frame) == 0 or not str(key).startswith(PREFIX):
        return []
    # ★ 天勤占位行（datetime=0 / close=NaN）先剔掉（同 indicator_catalog ✓）
    try:
        from .protocol import drop_placeholder_bars
        frame = drop_placeholder_bars(frame)
    except Exception:                                        # noqa: BLE001
        ...
    if frame is None or len(frame) == 0:
        return []
    category, stem, name = _split_key(key)
    for module in _indicator_modules(category, stem):
        cls = getattr(module, name, None)
        if not _is_bt_indicator(cls):
            continue
        try:
            from . import indicator_catalog as _cat
            kline = _cat._kline_of(frame)
            if kline is None:
                return []
            with _security_scope(frame, symbol, cycle,
                                 security_provider):
                instance = cls(kline, **(params or {}))
        except Exception as error:                           # noqa: BLE001
            _log(f'指标类 {name} 计算失败：{error!r}')
            if errors is not None:
                from .indicator_catalog import error_text
                errors[str(key)] = error_text(error)
            return []
        plotinfo = getattr(instance, '_plotinfo', None)
        _apply_class_watermark(plotinfo, cls)
        overlap = _class_overlap(cls)
        if plotinfo is not None:
            try:
                overlap = bool(_per(plotinfo.overlap, name, overlap))
            except Exception:                                # noqa: BLE001
                ...
        try:
            from . import indicator_catalog as _cat
            item = {'name': name, 'overlap': overlap}
            items = _cat._to_items(key, item, instance,
                                   _cat._stamps(frame), _np(),
                                   limit, frame, plotinfo)
            # ★ 只有**本类自己**写了 `watermark` 才保留水印条目：
            #   minibt 的 PlotInfo 在多个指标之间会串（实测 StyleZoo_Osc
            #   也带上了 Main 的 'STYLE ZOO' ✗）
            if not isinstance(
                    (getattr(cls, '__dict__', {}) or {}).get('watermark'),
                    (str,)) and not _is_watermark(cls):
                items = [entry for entry in items
                         if entry.get('kind') != 'watermark']
            return items
        except Exception as error:                           # noqa: BLE001
            _log(f'指标类 {name} 转线条失败：{error!r}')
            if errors is not None:
                from .indicator_catalog import error_text
                errors[str(key)] = error_text(error)
            return []
    return []


def compute_path(frame, path: str,
                 params: Optional[dict[str, Any]] = None,  # noqa: UP045
                 limit: int = 600,
                 errors: Optional[dict[str, str]] = None  # noqa: UP045
                 ) -> list[dict[str, Any]]:
    """按**文件路径**算一个个人指标（「指标和策略」卡片缩略图用 ✓）

    和 `compute_class` 同一套逻辑，只是来源是任意 `.py`：
    先找 `BtIndicator` 子类（用 KLine 实例化 → 带 PlotInfo 样式），
    再退化成普通 `func(df, **params)`。算不出来就返回 `[]`（卡片只画 K 线 ✓）
    """
    frames = frame
    if frames is None or len(frames) == 0:
        return []
    py_path = str(path or '')
    if not os.path.isfile(py_path):
        return []
    module = _import_file(py_path)
    if module is None:
        return []
    name = os.path.splitext(os.path.basename(py_path))[0]
    try:
        from . import indicator_catalog as _cat
        kline = _cat._kline_of(frames)
    except Exception:                                            # noqa: BLE001
        kline = None
    # ---- ① BtIndicator 类（先找和文件名同名的，再找任意一个）----
    classes = [value for value in vars(module).values()
               if isinstance(value, type) and _is_bt_indicator(value)]
    classes.sort(key=lambda cls: 0 if cls.__name__ == name else 1)
    if classes and kline is not None:
        cls = classes[0]
        try:
            instance = cls(kline, **(params or {}))
            plotinfo = getattr(instance, '_plotinfo', None)
            key = f'file:{py_path}'
            items = _cat._to_items(key, {'name': cls.__name__,
                                         'overlap': _class_overlap(cls)},
                                   instance, _cat._stamps(frames), _np(),
                                   max(1, int(limit)), frames, plotinfo)
            return [row for row in items if row.get('kind') != 'watermark']
        except Exception as error:                               # noqa: BLE001
            if errors is not None:
                from .indicator_catalog import error_text
                errors[py_path] = error_text(error)
            return []
    # ---- ② 普通函数指标 `func(df, **params)` ----
    func = getattr(module, name, None)
    if callable(func) and inspect.isfunction(func):
        try:
            result = func(frames.copy(), **(params or {}))
            key = f'file:{py_path}'
            return _to_items(key, name, module, result, frames, _np(),
                             max(1, int(limit)))
        except Exception as error:                               # noqa: BLE001
            if errors is not None:
                from .indicator_catalog import error_text
                errors[py_path] = error_text(error)
            return []
    return []


def check_strategy_file(path: str) -> dict[str, Any]:
    """回测 / 参数优化前的体检（**只读源码，不执行** ✓）

    返回 ``{ok, reason, strategies, has_op_config}``：

    1. 文件存在吗？
    2. **语法**能过吗（`ast.parse`）？
    3. 有 ``Strategy`` 子类吗（按 AST 找 ``class X(...Strategy)``）？
    4. 策略里有没有 ``op_config``（参数优化才需要）？

    只看源码、不 import，避免用户脚本的副作用（读文件 / 连数据库 / 跑回测）✗
    """
    import ast

    real = os.path.abspath(str(path or ''))
    if not real or not os.path.isfile(real):
        return {'ok': False, 'reason': f'文件不存在：{real or "(空路径)"}',
                'strategies': [], 'has_op_config': False}
    try:
        with open(real, encoding='utf-8') as handle:
            source = handle.read()
    except OSError as error:
        return {'ok': False, 'reason': f'读文件失败：{error!r}',
                'strategies': [], 'has_op_config': False}
    try:
        tree = ast.parse(source, filename=real)
    except SyntaxError as error:
        line = error.lineno or 0
        where = f'第 {line} 行' if line else ''
        return {'ok': False,
                'reason': f'语法错误（{where}）：{error.msg}',
                'strategies': [], 'has_op_config': False}

    def _base_name(node) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        if isinstance(node, ast.Subscript):                 # Generic[...] 之类
            return _base_name(node.value)
        return ''

    strategies = []
    has_op_config = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [_base_name(base) for base in node.bases]
        if not any('Strategy' in name for name in bases):
            continue
        strategies.append(node.name)
        for child in node.body:
            # `op_config = dict(...)` / `op_config: dict = ...` / `def op_config`
            if isinstance(child, (ast.Assign, ast.AnnAssign)):
                targets = (child.targets if isinstance(child, ast.Assign)
                           else [child.target])
                for target in targets:
                    if isinstance(target, ast.Name) and target.id == 'op_config':
                        has_op_config = True
            if isinstance(child, ast.FunctionDef) and child.name == 'op_config':
                has_op_config = True
    if strategies:
        return {'ok': True, 'reason': '', 'strategies': strategies,
                'has_op_config': has_op_config, 'mode': 'strategy'}

    # ---- 没有 Strategy：再看看是不是**指标信号**（miniqt 同款 ✓）----
    # `class X(BtIndicator)` + 有 `long_signal`/`short_signal` 就能
    # `ind.signal_backtest(...)` 回测 / 优化；返回的实例本身也是 `Strategy`
    # 子类（`SignalIndicatorStrategy`），所以出图 / 交易记录链路完全复用 ✓
    indicators = []
    signal_names = {'long_signal', 'short_signal',
                    'exitlong_signal', 'exitshort_signal'}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [_base_name(base) for base in node.bases]
        if not any('Indicator' in name for name in bases):
            continue
        found = False
        for child in node.body:
            names = []
            if isinstance(child, (ast.Assign, ast.AnnAssign)):
                targets = (child.targets if isinstance(child, ast.Assign)
                           else [child.target])
                names = [t.id for t in targets if isinstance(t, ast.Name)]
            elif isinstance(child, ast.FunctionDef):
                names = [child.name]
            if any(name in signal_names for name in names):
                found = True
                break
            # `lines = ['ma1', 'long_signal', ...]` 也算 ✓
            if isinstance(child, (ast.Assign, ast.AnnAssign)):
                try:
                    value = child.value
                    if isinstance(value, (ast.List, ast.Tuple)):
                        elements = [elt.value for elt in value.elts
                                    if isinstance(elt, ast.Constant)]
                        if any(str(item) in signal_names for item in elements):
                            found = True
                            break
                except Exception:                                # noqa: BLE001
                    ...
        if found:
            indicators.append(node.name)
    indicator_op_config = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if node.name not in indicators:
            continue
        for child in node.body:
            targets = []
            if isinstance(child, ast.Assign):
                targets = child.targets
            elif isinstance(child, ast.AnnAssign):
                targets = [child.target]
            if any(isinstance(t, ast.Name) and t.id == 'op_config'
                   for t in targets):
                indicator_op_config = True
    if indicators:
        return {'ok': True, 'reason': '', 'strategies': indicators,
                'has_op_config': indicator_op_config, 'mode': 'indicator'}
    return {'ok': False,
            'reason': ('这个文件里既没有 `Strategy` 子类，也没有带交易信号的'
                       ' `BtIndicator`（要 `long_signal` / `short_signal`'
                       ' 或 `exitlong_signal` / `exitshort_signal`）'),
            'strategies': [], 'has_op_config': False, 'mode': 'none'}


def _apply_class_watermark(plotinfo, cls) -> None:
    """类体里写的 ``watermark = WaterMark(...)`` / ``watermark = '文字'``
    → 落到 ``PlotInfo.watermark`` ✓

    ``BtIndicator`` 的构造参数只转发 ``linestyle / spanstyle / bandstyle /
    tablestyle ...``，**不转发 ``watermark``**，所以类属性会被静默丢掉；
    这里补一次（只影响个人指标类，不动 minibt 本体 ✓）
    """
    if plotinfo is None:
        return
    if getattr(plotinfo, 'watermark', None) is not None:
        return
    raw = (getattr(cls, '__dict__', {}) or {}).get('watermark')
    if raw is None or raw is False:
        return
    try:
        from ..utils import WaterMark
    except Exception:                                            # noqa: BLE001
        return
    if not isinstance(raw, (WaterMark, str)):      # `property` / True 之类一律忽略
        return
    if isinstance(raw, WaterMark):
        plotinfo.watermark = raw
    elif raw.strip():
        plotinfo.watermark = WaterMark(text=raw.strip())


def _is_watermark(cls) -> bool:
    """类体里写的是不是 `WaterMark(...)` ✓"""
    raw = (getattr(cls, '__dict__', {}) or {}).get('watermark')
    try:
        from ..utils import WaterMark
        return isinstance(raw, WaterMark)
    except Exception:                                            # noqa: BLE001
        return False


def _per(value, name: str, default):
    """PlotInfo 的 bool / dict / list 三种写法 ✓"""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, dict):
        return value.get(name, default)
    if isinstance(value, (list, tuple)):
        return bool(value[0]) if value else default
    return bool(value)


def _np():
    import numpy as np
    return np


def has_class(key: str) -> bool:
    """这个 `pi:` key 是不是 **BtIndicator 类**（compute 分流用 ✓）"""
    if not str(key).startswith(PREFIX):
        return False
    category, stem, name = _split_key(key)
    for module in _indicator_modules(category, stem):
        if _is_bt_indicator(getattr(module, name, None)):
            return True
    return False
