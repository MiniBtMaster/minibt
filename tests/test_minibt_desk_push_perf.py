"""Wave 7：行情推送与前端渲染性能（隐藏页延后 / 增量跳过 / 进度节流）✓"""
from __future__ import annotations

import pathlib
import time

from minibt.desk.app import Desk

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK_TS = ROOT / 'jslib' / 'src' / 'desk'


def test_indicator_jobs_push_is_throttled_for_progress():
    desk = Desk.__new__(Desk)
    pushed = []
    desk.push = lambda patch: pushed.append(patch)
    registry = desk.indicator_jobs()
    job_id = registry.begin('catalog', owner='chart:a', symbol='a',
                            keys=['x'], total=1)
    desk._push_indicator_jobs(force=True)
    assert len(pushed) == 1 and pushed[-1]['type'] == 'indicator_jobs'
    registry.progress(job_id, 1, 1, 'x')
    desk._push_indicator_jobs(force=False)
    assert len(pushed) == 1              # 0.2s 内节流 ✓
    desk._indicator_jobs_pushed_at = time.monotonic() - 1.0
    desk._push_indicator_jobs(force=False)
    assert len(pushed) == 2
    desk._push_indicator_jobs(force=True)  # 强制（完成 / 取消）不被节流 ✓
    assert len(pushed) == 3


def test_frontend_defers_hidden_chart_patches_and_skips_unchanged_cells():
    app = (DESK_TS / 'app.ts').read_text(encoding='utf-8')
    assert 'private readonly deferredChartPatches' in app
    assert 'private _deferKlinePatch(' in app
    assert 'private _deferIndicatorPatch(' in app
    assert 'private _flushDeferredChartPatches(' in app
    assert 'this._deferKlinePatch(page, patch)' in app
    assert 'this._deferIndicatorPatch(page, patch)' in app
    assert 'this._flushDeferredChartPatches(id)' in app
    assert 'this.deferredChartPatches.delete(id)' in app
    chart = (DESK_TS / 'chart-page.ts').read_text(encoding='utf-8')
    assert 'private readonly appliedCellArrays' in chart
    assert 'this.appliedCellArrays[index] === cellData' in chart
    assert 'this.appliedCellArrays[index] = data' in chart
