"""收藏策略 → 带 label / path，能被图表菜单加到图上 ✓"""
from __future__ import annotations

import json

from minibt.desk.app import Desk
from minibt.desk import user_prefs


def _patch(script: str):
    return json.loads(script[len('window.__desk.applyPatch('):-2])


def test_favorites_include_strategy_paths(monkeypatch):
    """收藏策略 → `label` / **完整路径**（前端「加到图表」要用它开文件）✓

    ★ 2026-12-23：`_on_favorites()` 现在只读 `personal.scan_async()` 的缓存
      （`picker_items()` 要 import 全部个人脚本，实测 4.6s → 启动动画停住 ✗）
      → 桩打在 `scan_async` 上（老桩打在 `picker_items()` 上已经失效）。
      同时修了真 bug：以前 `desc` 取的是 `entry['file']`（文件名 `S.py`）→
      前端拿相对路径去 `editor_add_indicator` → 找不到文件 ✗
    """
    from minibt.desk import personal as _pi

    monkeypatch.setattr(user_prefs, 'favorites',
                        lambda kind='indicator': (
                            ['pi:my/S'] if kind == 'strategy' else []))
    entries = {
        'indicator': [],
        'strategy': [{'key': 'pi:my/S', 'name': 'S', 'label': 'S · my',
                      'group': '个人策略 · my', 'path': '/tmp/S.py',
                      'file': 'S.py', 'strategy': True}],
    }
    monkeypatch.setattr(
        _pi, 'scan_async',
        lambda kind='indicator', on_ready=None, **kwargs:
        list(entries.get(kind, [])))
    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk._on_favorites({})
    patch = _patch(desk.sent[-1])
    assert patch['type'] == 'favorites'
    strategy = patch['strategies'][0]
    assert strategy['key'] == 'pi:my/S'
    assert strategy['label'] == 'S · my'
    # ★ 完整路径（不是 `S.py`）✓
    assert strategy['path'] == '/tmp/S.py'
    assert strategy['provider'] == '个人'


def test_frontend_favorite_strategy_uses_editor_add(monkeypatch):
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / 'jslib' / 'src' / 'desk'
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        text = (root / name).read_text(encoding='utf-8')
        assert "editor_add_indicator" in text
        assert "String(row.path || '')" in text
