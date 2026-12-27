# coding: utf-8
"""宏观冷启动：**抓完就推**（去掉 20s 死等）+ 冷启动分两波（核心先到）✓

2026-12-26：
* 以前 `_on_info_macro` 的 work() 里 `event.wait(20.0)` —— 冷启动全量 31 条
  ≈ 20s 正好卡在边界，网络慢一点就永远推不出去 ✗
* 现在：`_info.macro(..., on_done=…)` **回调里直接 push**；
* 「缺得多」（pending > 12 且没指定 names）时**分两波**：先抓
  `CORE_MACRO_KEYS`（中国 6 条 + 各国央行利率 ≈ 7s），剩下的补完再推一次 ✓
"""
from __future__ import annotations

import pytest

from minibt.desk import commands_info as cmds
from minibt.desk import info as info_pkg
from minibt.desk.info import providers, service


class _Stub:
    """只要 `push` / `push_log`（命令 mixin 只用这两个 + `_core_macro_keys`）"""

    def __init__(self):
        self.sent: list[dict] = []
        self.logs: list[tuple] = []

    def push(self, payload) -> None:
        self.sent.append(dict(payload))

    def push_log(self, text, level='info') -> None:
        self.logs.append((level, str(text)))

    _core_macro_keys = cmds.InfoCommands._core_macro_keys


def _patches(stub: _Stub) -> list[dict]:
    return [row for row in stub.sent if row.get('type') == 'info_macro']


def test_core_keys_are_cn_plus_central_banks():
    core = providers.CORE_MACRO_KEYS
    assert 'cpi' in core and 'm2' in core          # 中国那几条
    for key in providers.CB_RATE_KEYS:             # 五家央行利率
        assert key in core, key
    assert len(core) < len(providers.MACRO_SERIES)
    # 海外 CPI / GDP 那些不在「核心」里（第二波才抓 ✓）
    assert 'au_cpi' not in core and 'ch_gdp_yoy' not in core


def test_service_macro_reports_spawned_flag(monkeypatch):
    def fake_fetch(names, limit):
        return [{'key': name, 'name': name, 'points': [], 'latest': None}
                for name in (names or [])]

    monkeypatch.setattr(providers, 'fetch_macro', fake_fetch)
    payload = service.macro(['cpi'], limit=3)
    # 有 pending（缺 cpi）→ 起了后台抓取 → spawned True ✓
    assert payload['pending'] == ['cpi']
    assert payload['spawned'] is True


def test_macro_command_pushes_when_done_without_waiting(monkeypatch):
    """**抓完就推**：不再 `event.wait(20)` ✓"""
    calls: list[dict] = []
    state = {'done': False}

    def fake_macro(names=None, limit=12, refresh=False, on_done=None,
                   spawn=True):
        calls.append({'names': names, 'refresh': refresh, 'spawn': spawn,
                      'on_done': on_done is not None})
        if not spawn:                            # peek：只读不抓 ✓
            return {'ok': True, 'items': [{'key': 'cpi'}], 'names': ['cpi'],
                    'pending': [] if state['done'] else ['cpi'],
                    'stale': not state['done'], 'spawned': False}
        if on_done is None:
            # 读缓存：第一次 stale，抓完以后新鲜 ✓
            return {'ok': True, 'items': [{'key': 'cpi', 'stale': not state}],
                    'names': ['cpi'],
                    'pending': [] if state['done'] else ['cpi'],
                    'stale': not state['done'], 'spawned': False}
        # 带 on_done = 起后台抓取 → 这里同步模拟「抓完了」✓
        state['done'] = True
        on_done({'result': [{'key': 'cpi'}], 'error': ''})
        return {'ok': True, 'items': [], 'names': ['cpi'],
                'pending': ['cpi'], 'stale': True, 'spawned': True}

    monkeypatch.setattr(info_pkg, 'macro', fake_macro)
    stub = _Stub()
    cmds.InfoCommands._on_info_macro(stub, {'limit': 5})

    patches = _patches(stub)
    assert len(patches) == 2                     # 先推缓存，抓完再推一次 ✓
    assert patches[0]['stale'] is True
    assert patches[1]['stale'] is False
    assert patches[1]['items'] and patches[1]['items'][0]['key'] == 'cpi'
    # 没有 `event.wait(20)` 那一套（源码里也不该再有 20.0 秒死等）
    import inspect
    source = inspect.getsource(cmds.InfoCommands._on_info_macro)
    # 注释里会提到「以前是 event.wait(20.0)」→ 只看**代码行** ✓
    code = '\n'.join(line for line in source.splitlines()
                      if not line.strip().startswith('#'))
    assert 'event.wait(' not in code
    assert 'on_done=' in code
    # 第二次调用是「带 on_done 的抓取」，refresh 跟着调用方（这里是 False）
    assert calls[1]['on_done'] is True and calls[1]['refresh'] is False


def test_macro_command_skips_when_already_running(monkeypatch):
    """后台正在抓（spawned False）→ 不重复推，只写一条日志 ✓"""

    def fake_macro(names=None, limit=12, refresh=False, on_done=None,
                   spawn=True):
        return {'ok': True, 'items': [], 'names': [],
                'pending': ['cpi'], 'stale': True, 'spawned': False}

    monkeypatch.setattr(info_pkg, 'macro', fake_macro)
    stub = _Stub()
    cmds.InfoCommands._on_info_macro(stub, {})
    assert len(_patches(stub)) == 1              # 只有那条缓存推送
    assert any('正在抓取' in text for _level, text in stub.logs)


def test_macro_cold_start_splits_into_two_waves(monkeypatch):
    """冷启动（缺 > 12 条）→ 第一波只要核心那批，补完再补剩下的 ✓"""
    all_names = list(providers.macro_names())
    core = list(providers.CORE_MACRO_KEYS)
    calls: list[dict] = []
    state = {'wave1': False, 'wave2': False}

    def fake_macro(names=None, limit=12, refresh=False, on_done=None,
                   spawn=True):
        calls.append({'names': list(names) if names else names,
                      'refresh': refresh, 'spawn': spawn,
                      'on_done': on_done is not None})
        if not spawn:                            # peek：只读不抓 ✓
            pending = []
            if not state['wave1']:
                pending = list(all_names)
            elif not state['wave2']:
                pending = [name for name in all_names if name not in core]
            return {'ok': True, 'items': [], 'names': all_names,
                    'pending': pending, 'stale': bool(pending),
                    'spawned': False}
        if on_done is None:
            pending = []
            if not state['wave1']:
                pending = list(all_names)
            elif not state['wave2']:
                pending = [name for name in all_names if name not in core]
            return {'ok': True, 'items': [], 'names': all_names,
                    'pending': pending, 'stale': bool(pending),
                    'spawned': False}
        # 起后台：按名字判断是第几波 ✓
        if names and set(names) == set(core):
            state['wave1'] = True
        else:
            state['wave2'] = True
        on_done({'result': [], 'error': ''})
        return {'ok': True, 'items': [], 'names': all_names,
                'pending': [], 'stale': False, 'spawned': True}

    monkeypatch.setattr(info_pkg, 'macro', fake_macro)
    stub = _Stub()
    cmds.InfoCommands._on_info_macro(stub, {'limit': 3})

    # 第一波：核心（refresh=True，只刷这批）✓
    first_spawn = [row for row in calls if row['on_done']][0]
    assert first_spawn['names'] == core and first_spawn['refresh'] is True
    # 第二波：不带 names（剩下的）✓
    second_spawn = [row for row in calls if row['on_done']][1]
    assert second_spawn['names'] is None
    patches = _patches(stub)
    assert len(patches) == 3                     # 缓存 + 第一波 + 第二波 ✓


@pytest.fixture(autouse=True)
def _isolated_cache(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    from minibt.desk.info import cache
    monkeypatch.setattr(cache, 'DB_FILE', str(tmp_path / 'info.db'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    yield
