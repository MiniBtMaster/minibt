"""启动时**不能**把 Qt 主线程占满（否则启动动画卡住 / 鼠标一直转圈）✓

用户 2026-12-09：启动动画能看到描边和跳动的省略号，但**卡着不动**、
鼠标变成转圈 —— 因为后端启动时要同步做的事太多：

* `favorites` 命令 → `picker_items()` → `personal.scan()`：import **全部**
  个人脚本（上百个文件），实测 **4.6s**；
* 「指标」菜单 → `indicator_catalog.catalog()`：首次反射 8 个指标库，
  实测 **5.5s**。

Qt 主线程被占满 → webview 没法合成新帧 → 动画定住 ✗。

现在两处都改成「**先给缓存，后台构建，好了再补推**」：

```text
favorites（冷缓存）        4.6s → 16~60 ms
indicator_menu（首次）     5.5s → 15 ms   （建完自动补推一次：1832 条）
```
"""
import os
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault('MINIBT_NO_GUI', '1')


def _desk():
    from minibt.desk.app import Desk
    desk = Desk(offline=True, log_to_stdout=False)
    pushes: list = []
    desk.push = lambda payload=None: pushes.append(payload) \
        if isinstance(payload, dict) else None
    desk.push_log = lambda *a, **k: None
    desk.pushes = pushes
    return desk


def test_personal_scan_async_does_not_block(monkeypatch):
    """`personal.scan_async()`：立即返回缓存，扫描在**后台线程**跑 ✓"""
    from minibt.desk import personal

    done = {}

    def slow_scan(kind='indicator'):
        time.sleep(0.4)
        return [{'key': 'pi:slow/One', 'label': 'One', 'file': 'x.py'}]

    personal._SCAN_CACHE.pop('indicator', None)
    monkeypatch.setattr(personal, 'scan', slow_scan)
    started = time.monotonic()
    first = personal.scan_async('indicator',
                                on_ready=lambda rows: done.update(n=len(rows)))
    cost = time.monotonic() - started
    assert cost < 0.2, f'冷缓存也不能阻塞（{cost:.2f}s）✗'
    assert first == []                    # 先给空的（缓存还没有）
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not done:
        time.sleep(0.02)
    assert done.get('n') == 1             # 后台算完回调 ✓
    # 之后就是缓存了（不再起线程）
    assert [item['key'] for item in personal.cached('indicator')] == [
        'pi:slow/One']
    started = time.monotonic()
    personal.scan_async('indicator')
    assert time.monotonic() - started < 0.05


def test_indicator_catalog_async_does_not_block(monkeypatch):
    """`indicator_catalog.catalog_async()`：冷缓存立即返回 []，后台构建 ✓"""
    from minibt.desk import indicator_catalog as cat

    cat._MEMORY['items'] = None
    cat._MEMORY['stamp'] = ''
    cat._BUILDING.clear()
    monkeypatch.setattr(cat, '_read_cache', lambda stamp: None)
    monkeypatch.setattr(cat, '_write_cache', lambda stamp, items: None)
    monkeypatch.setattr(cat, '_build',
                        lambda: (time.sleep(0.3) or
                                 [{'key': 'pta_x', 'label': 'X'}]))
    done = {}
    started = time.monotonic()
    first = cat.catalog_async(on_ready=lambda rows: done.update(n=len(rows)))
    cost = time.monotonic() - started
    assert cost < 0.2, f'首次构建不能阻塞（{cost:.2f}s）✗'
    assert first == []
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not done:
        time.sleep(0.02)
    assert done.get('n') == 1
    assert cat.catalog_async() == [{'key': 'pta_x', 'label': 'X'}]


def test_favorites_and_menu_are_fast_at_startup():
    """启动时要的两个命令都要**毫秒级**（以前 4.6s / 5.5s ✗）"""
    from minibt.desk import indicator_catalog as cat
    from minibt.desk import personal

    # 冷缓存（模拟刚启动）：清缓存就行，**不要 reload 模块**
    # （reload 会把其他测试里的模块级状态 / 日志句柄一起换掉 ✗）
    personal._SCAN_CACHE.clear()
    personal._SCAN_BUSY.clear()
    cat._MEMORY['items'] = None
    cat._MEMORY['stamp'] = ''
    cat._BUILDING.clear()

    desk = _desk()
    try:
        started = time.monotonic()
        desk._on_favorites({})
        favorites_cost = time.monotonic() - started
        started = time.monotonic()
        desk._on_indicator_menu({'symbol': ''})
        menu_cost = time.monotonic() - started
        assert favorites_cost < 0.5, f'favorites {favorites_cost:.2f}s ✗'
        assert menu_cost < 0.5, f'indicator_menu {menu_cost:.2f}s ✗'
        # 首次菜单至少有常用那几个（个人的 / 完整库稍后补推 ✓）
        menu = [item for item in desk.pushes
                if item.get('type') == 'indicator_menu']
        assert menu and menu[0]['items'], '菜单不能是空的'
    finally:
        desk.close()


def test_background_pushes_followup_menu(monkeypatch):
    """后台建完 → 自动**补推**一次指标菜单（否则用户只看到常用几个）✓"""
    from minibt.desk import indicator_catalog as cat
    from minibt.desk import personal

    monkeypatch.setattr(personal, 'scan_async',
                        lambda kind='indicator', on_ready=None, ttl=0: [])
    calls = {'n': 0}

    def fake_async(on_ready=None, refresh=False):
        calls['n'] += 1
        if on_ready is not None:
            on_ready([])               # 立刻回调（模拟"后台建完"）
        return []

    monkeypatch.setattr(cat, 'catalog_async', fake_async)
    desk = _desk()
    try:
        desk._on_indicator_menu({'symbol': 'X'})
        menus = [item for item in desk.pushes
                 if item.get('type') == 'indicator_menu']
        assert len(menus) >= 2, '后台完成后要补推一次的 ✓'
    finally:
        desk.close()


def test_frontend_boot_does_not_wait_for_personal_scripts():
    """源码护栏：`picker_items()` / 指标菜单里不能再出现同步 `scan()` ✓"""
    from desk_source import legacy_app_source
    app = legacy_app_source()
    picker = app.split('def picker_items(', 1)[1].split('\n    def ', 1)[0]
    assert "_pi.scan('indicator')" not in picker
    assert "_pi.scan('strategy')" not in picker
    assert "_pi.scan_async('indicator'" in picker
    menu = app.split('def _on_indicator_menu(', 1)[1].split('\n    def ', 1)[0]
    assert '_pi.scan(' not in menu
    assert '_cat.catalog_async(' in menu


# ------------------------------------------------ 后台补推**不能**弹菜单
def test_background_menu_refresh_does_not_open_dropdown():
    """后台刷新补推的 `indicator_menu` 必须带 `open=False` ✓

    用户 2026-12-09：「启动后指标搜索面板自己弹出来了」——
    上一轮把个人脚本 / 指标库改成后台补推，但补推用的还是**打开菜单**那条命令，
    前端 `case 'indicator_menu'` 一收到就 `openIndicatorMenu()` ✗
    现在：`open=False` = 只送数据（前端只缓存），用户点「指标」按钮才是 True ✓
    """
    desk = _desk()
    try:
        desk._on_indicator_menu({'symbol': 'X', 'open': False})
        patches = [item for item in desk.pushes
                   if item.get('type') == 'indicator_menu']
        assert patches and patches[-1]['open'] is False
        # 用户点「指标」（默认 open 省略 = True）
        desk._on_indicator_menu({'symbol': 'X'})
        patches = [item for item in desk.pushes
                   if item.get('type') == 'indicator_menu']
        assert patches[-1]['open'] is True
    finally:
        desk.close()


def test_followups_pass_open_false():
    """两个补推入口（个人脚本 / 指标库）都要带 `open: False` ✓"""
    from desk_source import legacy_app_source
    app = legacy_app_source()
    personal = app.split('def _on_personal_scanned(', 1)[1].split(
        '\n    def ', 1)[0]
    assert "'open': False" in personal
    catalog = app.split('def _on_catalog_ready(', 1)[1].split(
        '\n    def ', 1)[0]
    assert "'open': False" in catalog


# ------------------------------------------------- 首页事件日历不卡首帧
def test_home_first_frame_is_fast_and_calendar_is_async():
    """`_on_home` 首帧毫秒级；事件日历（AkShare 冷启动 ~580ms）后台推 ✓

    用户 2026-12-09：「启动时省略号不动，界面像卡住」——事件日历以前算在
    首页首帧里 → Qt 主线程占满 → 启动动画停住 ✗
    """
    desk = _desk()
    try:
        started = time.monotonic()
        desk._on_home({'active': True})
        cost = time.monotonic() - started
        assert cost < 0.2, f'_on_home 不能阻塞（{cost:.2f}s）✗'
        home = [item for item in desk.pushes if item.get('type') == 'home']
        assert home, '首帧要推一条 home 补丁'
        assert 'events' not in home[0], '首帧不要带事件日历（会卡）'
        # 后台算完 → 推 `home_calendar`（前端 home.setCalendar ✓）
        deadline = time.monotonic() + 60
        calendar = []
        while time.monotonic() < deadline:
            calendar = [item for item in desk.pushes
                        if item.get('type') == 'home_calendar']
            if calendar:
                break
            time.sleep(0.05)
        assert calendar, '后台算完要推 home_calendar'
        assert calendar[-1]['events'], '事件列表不能是空的'
    finally:
        desk.close()


def test_slow_command_pumps_events():
    """慢命令（>300ms）之后要 pump 一次事件循环（Qt 才能重绘 / 动画不停）✓"""
    desk = _desk()
    pumped = {'n': 0}
    desk.pump_events = lambda: pumped.update(n=pumped['n'] + 1)

    def slow(_payload):
        time.sleep(0.35)
        return None

    # `commands()` 每次都会**新构造**命令表 → 改返回值没用，得包一层 ✓
    original = desk.commands

    def commands():
        table = dict(original())
        table['__slow_test__'] = slow
        table['__fast_test__'] = lambda _payload: None
        return table

    desk.commands = commands
    try:
        desk.handle('desk_~_' + '{"cmd": "__slow_test__", "payload": {}}')
        assert pumped['n'] == 1, '慢命令之后要 pump 一次'
        pumped['n'] = 0
        desk.handle('desk_~_' + '{"cmd": "__fast_test__", "payload": {}}')
        assert pumped['n'] == 0, '快命令不用 pump（别每拍都 pump）'
    finally:
        desk.close()
