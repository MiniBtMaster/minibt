"""Shared pytest setup for the miniqt tests.

**一个 QApplication 必须活到整个测试会话结束。** PyQt6 在 ``QApplication`` 被回收时会
连带失效一批「无父对象、且在 app 之后创建」的 Qt 对象 —— qfluentwidgets 的全局
``qconfig`` 正是其中之一。以前每个测试模块各起一个 module 作用域的 app fixture，
模块一结束 app 被回收，下一个模块建控件时就炸::

    RuntimeError: wrapped C/C++ object of type QConfig has been deleted

所以这里用 session 作用域持有它（模块自己的 fixture 仍能通过 ``QApplication.instance()``
拿到同一个 app ✓）。
"""
from __future__ import annotations

import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
# ★ v1.3.7-101：测试**绝不能**碰用户真实的 ops 目录（里面有公众号 token）——
#   否则跑一次 pytest 就会往用户微信推一堆「策略启动:a」（用户实测 ✗）
import tempfile as _tempfile

if not os.environ.get('MINIBT_DESK_OPS_DIR'):
    os.environ['MINIBT_DESK_OPS_DIR'] = _tempfile.mkdtemp(prefix='minibt-pytest-ops-')
if not os.environ.get('PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION'):
    os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION'] = 'python'
if not os.environ.get('MINIBT_DESK_INFO_DB'):
    os.environ['MINIBT_DESK_INFO_DB'] = os.path.join(
        _tempfile.mkdtemp(prefix='minibt-pytest-info-'), 'info.db')
# ★ v1.3.8-6：**AI 目录也要隔离** —— 否则跑一次 pytest 就会往用户真实的
#   `~/.minibt/ai/sessions` 写一堆「定时: ai1 1 条」之类的假会话，
#   VS Code 的「PI 会话」树里就"无限重复"了 ✗（用户实测）
if not os.environ.get('MINIBT_AI_DIR'):
    os.environ['MINIBT_AI_DIR'] = _tempfile.mkdtemp(prefix='minibt-pytest-ai-')
# ★ 系统钥匙串：测试默认**关闭**（否则装了 keyring 的机器上，
#   密码会从文件移到钥匙串，既污染真实钥匙串、也让老测试断言失效 ✗）
os.environ.setdefault('MINIBT_DESK_NO_KEYRING', '1')
# ★ 加密行情合约缓存也隔离：否则单测里的假交易所会往
#   `~/.minibt/desk_crypto_fake_SPOT.json` 写缓存，污染真实 desk（以及
#   后面的用例读到只有 1~2 个合约的假清单 ✗）
if not os.environ.get('MINIBT_DESK_CRYPTO_CACHE'):
    os.environ['MINIBT_DESK_CRYPTO_CACHE'] = _tempfile.mkdtemp(
        prefix='minibt-pytest-crypto-')
# ★ 2026-11-20：**desk 偏好文件也要隔离** —— 以前 pytest 直接读写
#   `~/.minibt/desk_user_prefs.json`：某用例把 `MA` 的参数记成 10，后面的用例
#   （甚至用户自己的 desk）就都变成 MA10 ✗。现在整个会话用临时文件 ✓
if not os.environ.get('MINIBT_DESK_PREFS'):
    os.environ['MINIBT_DESK_PREFS'] = os.path.join(
        _tempfile.mkdtemp(prefix='minibt-pytest-prefs-'), 'desk_user_prefs.json')
# 说明：不设 `MINIBT_DESK_NO_NOTIFY`（通道单测需要真发到 mock urlopen）；
# 隔离 ops 目录后，测试里的 Notifier 用的是**临时** notify.json（没有 token）
# → 不会推到用户微信；再加上 `Notifier._muted()` 对「真实配置 + pytest」
# 的双保险（v1.3.7-101）✓

import pytest

#: 持有的唯一 QApplication 引用（模块级，防止被 GC 回收 ✓）
_APP = None


@pytest.fixture(scope='session', autouse=True)
def _qt_app():
    global _APP
    try:
        from PyQt6.QtWidgets import QApplication
    except ImportError:                       # pragma: no cover - no PyQt6
        yield None
        return
    # QtWebEngineWidgets must be imported (or Qt.AA_ShareOpenGLContexts set)
    # **before** the QApplication exists, otherwise a later import of
    # ``pylightcharts.widgets.QWebEngineView`` raises. Import it here first, so
    # the lazy-attribute tests can still resolve the Qt backend.
    try:
        import importlib
        importlib.import_module('PyQt6.QtWebEngineWidgets')
        importlib.import_module('PyQt6.QtWebEngineCore')
    except ImportError:                       # pragma: no cover - no webengine
        pass
    _APP = QApplication.instance() or QApplication([])
    yield _APP
    # 故意保留 _APP：不要在会话结束时删掉 app


@pytest.fixture(autouse=True)
def _flush_qt_deletions_between_tests():
    """每个测试后清掉待处理的 Qt 删除事件。

    miniqt 的窗口测试会建（并持有）完整的 ``QWidget`` 窗口，一个测试里排队的
    ``deleteLater`` 可能落到**下一个**测试的事件循环里，去碰已经析构的 C++
    对象 —— 表现为解释器直接崩掉（exit 127、没有 pytest 汇总）。测试之间
    flush 一次 ``DeferredDelete`` 就能让它稳定。
    """
    yield
    try:
        from PyQt6.QtWidgets import QApplication
        from PyQt6.QtCore import QCoreApplication, QEvent
    except ImportError:                       # pragma: no cover - no PyQt6
        return
    app = QApplication.instance()
    if app is None:
        return
    try:
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
    except Exception:                         # noqa: BLE001 - 别盖掉真正的失败
        pass


@pytest.fixture(scope='session', autouse=True)
def _isolate_user_state(tmp_path_factory):
    """别让测试读到 / 执行**用户真实环境**里的个人指标目录。

    ``PylightchartsChartWindow.__init__`` 会 ``personal_indicators.ensure_loaded()``
    （扫目录 + ``exec`` 用户的脚本）；不加隔离的话测试会去读
    ``~/.miniqt/personal_indicators.json``、执行用户自己一大堆脚本
    （还会因脚本里的临时文件操作把 pytest 的 capture 文件搞关 ✗）。
    """
    try:
        from miniqt.app.common import personal_indicators
    except Exception:                         # pragma: no cover - no miniqt
        yield
        return
    original = personal_indicators.CONFIG_FILE
    personal_indicators.CONFIG_FILE = str(
        tmp_path_factory.mktemp('personal-indicators') / 'pi.json')
    personal_indicators.reset_cache()
    # 「我的策略」同理：别去读用户真实的 personal_strategies.json ✓
    try:
        from miniqt.app.common import strategy_catalog
        original_strategies = strategy_catalog.PERSONAL_CONFIG_FILE
        strategy_catalog.PERSONAL_CONFIG_FILE = str(
            tmp_path_factory.mktemp('personal-strategies') / 'ps.json')
    except Exception:                         # pragma: no cover - no miniqt
        original_strategies = None
    # 指标收藏 / 点赞评论统计：也别写用户真实文件 ✓
    original_favorites = original_stats = None
    try:
        from miniqt.app.common import indicator_favorites
        original_favorites = indicator_favorites.FAVORITES_FILE
        indicator_favorites.FAVORITES_FILE = str(
            tmp_path_factory.mktemp('favorites') / 'fav.json')
        indicator_favorites._CACHE.clear()
    except Exception:                         # pragma: no cover - no miniqt
        pass
    try:
        from miniqt.app.common import indicator_stats
        original_stats = indicator_stats.STATS_FILE
        indicator_stats.STATS_FILE = str(
            tmp_path_factory.mktemp('stats') / 'stats.json')
        indicator_stats._CACHE.clear()
    except Exception:                         # pragma: no cover - no miniqt
        pass
    yield
    personal_indicators.CONFIG_FILE = original
    personal_indicators.reset_cache()
    if original_strategies is not None:
        strategy_catalog.PERSONAL_CONFIG_FILE = original_strategies
    if original_favorites is not None:
        indicator_favorites.FAVORITES_FILE = original_favorites
        indicator_favorites._CACHE.clear()
    if original_stats is not None:
        indicator_stats.STATS_FILE = original_stats
        indicator_stats._CACHE.clear()


@pytest.fixture(autouse=True)
def _fresh_desk_prefs(tmp_path, monkeypatch):
    """**每个用例**一份全新的 desk 偏好文件（防跨用例串扰 ✓ 2026-11-20）

    以前整个会话共用一个临时 ``prefs.json``：某用例把内置指标 `MA` 的参数记成
    ``length=10``（`remember_indicator_params` 是产品功能，本身没错），下一个用例
    再算 `MA` 就拿到 10 → 断言 ``MA20`` 失败 ✗（`test_minibt_desk_local.py` 之后
    跑 `test_minibt_desk_p6.py` 必现）。

    只隔离"文件"不够 —— 必须**逐用例**换一个新文件，才等于"干净环境"。
    需要预置偏好的用例照旧用自己模块里的 `prefs_file` fixture（它会再盖一次）✓
    """
    try:
        from minibt.desk import user_prefs
    except Exception:                          # pragma: no cover - 没装 desk
        yield
        return
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'desk_user_prefs.json'))
    # ★ 告警 / 模板 / 工作区同样逐用例隔离：以前用例写真实
    #   ``~/.minibt/desk_alerts.json``，后面的用例读回假预警 → 跨用例污染 ✗
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE',
                        str(tmp_path / 'desk_alerts.json'))
    monkeypatch.setattr(user_prefs, 'ALERT_TEMPLATES_FILE',
                        str(tmp_path / 'desk_alert_templates.json'))
    monkeypatch.setattr(user_prefs, 'WORKSPACE_FILE',
                        str(tmp_path / 'desk_workspace.json'))
    yield


@pytest.fixture(scope='session', autouse=True)
def _isolate_desk_personal(tmp_path_factory):
    """别让测试读 / 执行**用户真实**的个人指标脚本与本地数据（v1.3.7）。

    `minibt.desk.personal.scan()` 会 `exec` `~/.minibt/personal/indicators/*.py`；
    用户脚本里如果有临时文件操作，会把 pytest 的 capture 文件搞关 →
    后面所有用例报 ``ValueError: I/O operation on closed file`` ✗。
    这里把 desk 的个人目录 / 本地数据状态指到 tmp，和 miniqt 那边一致 ✓
    """
    try:
        from minibt.desk import local_data, personal
    except Exception:                          # pragma: no cover - 没装 desk
        yield
        return
    root = tmp_path_factory.mktemp('desk-personal')
    original = (personal.CONFIG_FILE, personal.PERSONAL_ROOT,
                local_data.STATE_FILE)
    personal.CONFIG_FILE = str(root / 'personal.json')
    personal.PERSONAL_ROOT = str(root / 'personal')
    local_data.STATE_FILE = str(root / 'local_state.json')
    try:
        from minibt.desk import user_prefs
        user_prefs.PREFS_FILE = str(root / 'prefs.json')
    except Exception:                          # pragma: no cover
        pass
    yield
    personal.CONFIG_FILE, personal.PERSONAL_ROOT,         local_data.STATE_FILE = original


@pytest.fixture(autouse=True)
def _reset_minibt_strategy_instances():
    """每个测试后重置全局策略注册表（`Base._strategy_instances`）。

    `KLine.run(...)` 跑完会把默认策略从注册表里 `pop` 掉（留给它返回的 `Bt`）。
    之后的测试再用一个“已弹出的 sid”查 `strategy_instances[sid]` 时，`addict`
    的 `__missing__` 会报 `AttributeError: 'StrategyInstances' object has no
    attribute '__frozen'`（该属性从未初始化）—— 表现为测试互相污染。
    这里只重置测试态，不动生产代码。
    """
    yield
    try:
        import minibt.utils as _mu
        _mu.Base._strategy_instances = _mu.StrategyInstances()
    except Exception:                         # pragma: no cover - no minibt
        pass


@pytest.fixture(autouse=True)
def _desk_symbol_index(tmp_path, monkeypatch):
    """desk 全市场合约索引：测试里**禁用网络构建**，并把文件指到临时目录 ✓

    （否则 `Desk()` 会在后台线程去拉几万个合约，还会写用户主目录）
    """
    monkeypatch.setenv('MINIBT_DESK_NO_INDEX', '1')
    try:
        from minibt.desk import symbol_cache, symbol_index
        monkeypatch.setattr(symbol_index, 'INDEX_FILE',
                            str(tmp_path / 'desk_symbol_index.sqlite3'))
        # 合约缓存也别读用户主目录里那份（否则搜索结果数会跟本机有关 ✓）
        original = symbol_cache.SymbolCache.__init__

        def _init(self, path=None, ttl_hours=24.0):
            original(self, str(tmp_path / 'desk_symbols.sqlite3'), ttl_hours)

        monkeypatch.setattr(symbol_cache.SymbolCache, '__init__', _init)
    except Exception:                                            # noqa: BLE001
        pass
    yield


@pytest.fixture(autouse=True)
def _reset_indicator_catalog_memory():
    """`indicator_catalog` 有内存缓存（`_MEMORY`）—— 某个测试在“坏包”环境里
    建过目录后，后面的测试会拿到那份不完整的缓存（overlay/参数变少 ✗）。
    这里每个测试前后都清一次 ✓
    """
    try:
        from minibt.desk import indicator_catalog
        indicator_catalog._MEMORY['items'] = None
        indicator_catalog._MEMORY['stamp'] = None
        indicator_catalog._WARNED.clear()
    except Exception:                                            # noqa: BLE001
        pass
    yield
    try:
        from minibt.desk import indicator_catalog
        indicator_catalog._MEMORY['items'] = None
        indicator_catalog._MEMORY['stamp'] = None
    except Exception:                                            # noqa: BLE001
        pass


@pytest.fixture
def isolate_desk_prefs(tmp_path, monkeypatch):
    """每个用例独立的 desk 偏好文件（不读写 ~/.minibt/desk_user_prefs.json）✓"""
    from minibt.desk import user_prefs

    path = tmp_path / 'desk_user_prefs.json'
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(path))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    return str(path)


@pytest.fixture
def no_login_gate():
    """offline 单测：放行换合约前的行情源 / 登录体检闸 ✓

    线上 `_session_tab_reason` 是有意的闸；单测没有登录态，需要显式放行。
    """
    from minibt.desk.app import Desk
    had_own = '_session_tab_reason' in Desk.__dict__
    original = Desk.__dict__.get('_session_tab_reason')
    Desk._session_tab_reason = lambda self, symbol: ''
    yield
    if had_own:
        Desk._session_tab_reason = original
    else:
        # 不能把继承来的方法写进 Desk.__dict__（facade 测试要求只拥有 __init__）
        try:
            delattr(Desk, '_session_tab_reason')
        except AttributeError:
            pass


@pytest.fixture(autouse=True)
def _reset_pit_clock():
    """避免前一个用例异常退出时把线程本地 pit 时钟留给后续用例 ✓"""
    try:
        from minibt import pit
        pit.unbind()
    except Exception:                                            # noqa: BLE001
        pass
    yield
    try:
        from minibt import pit
        pit.unbind()
    except Exception:                                            # noqa: BLE001
        pass


@pytest.fixture(autouse=True)
def _reset_minibt_logger():
    """每个用例前后还原 `minibt` logger（防 handler / level 跨用例串扰）✓"""
    import logging
    logger = logging.getLogger('minibt')
    yield
    logger.handlers = []
    logger.disabled = False
    logger.setLevel(logging.NOTSET)
