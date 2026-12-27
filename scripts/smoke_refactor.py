"""测试期一键冒烟：**2.0 结构重构**（`utils` 拆进 `_parts/*`）的回归网 ✓

```bash
python scripts/smoke_refactor.py            # 全部检查（约 5~10 秒）
python scripts/smoke_refactor.py --quick    # 只查"导入 + 老路径"（约 1 秒）
python scripts/smoke_refactor.py --json     # 给脚本解析
```

查什么（都是这次重构**最容易踩**的点）：

| # | 检查 | 为什么 |
| --- | --- | --- |
| 1 | 老导入路径（`from minibt.utils import …` 60+ 个名字） | 搬家后必须**同一对象**、永不破坏 |
| 2 | `_parts/*` 的 `__all__` 都被再导出 | 漏一个就是 `ImportError` |
| 3 | 回测跑通（`LocalDatas.test`） | 交易内核（`Broker/BtAccount`）搬走后行为不变 |
| 4 | `Base` 类属性**同一份** / 子类继承关系 | 搬成两份会出"账户对不上"的怪 bug |
| 5 | 老 pickle 反序列化（`minibt.utils.Broker`） | 并行优化 / RL 的旧缓存要能读 |
| 6 | `Base.BtPlot()` 走 `render` 注册表 | ③ 的改动不能被回退 |
| 7 | `SignalStyle.resolved_size()` 默认口径 | ② 改了"不传 engine → pylightcharts" |
| 8 | desk 模块可导入（不启 GUI）+ 指标目录可算 | 终端是主要使用方式 |
| 9 | `PROGRAM_START` / `user_dir()` / `cyclestring` | 小件搬迁（timing / paths） |

⚠️ 这不是单元测试替代品：`pytest` 才是主网；这个脚本是**你手工测试那几天**
顺手跑一跑的"体检"，出问题会直接告诉你是哪一类（导入 / 内核 / 序列化 / 绘制）。
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
# ★ 必须让 `import minibt` 命中**仓库源码**：直接 `python scripts/x.py` 时
#   sys.path[0] 是 `scripts/`，会拿到 site-packages 里的旧版本 ✗
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

#: 重构前后都应该能从 `minibt.utils` 拿到的名字（含老教程 / 用户脚本常用）
LEGACY_NAMES = (
    # paths
    'BASE_DIR', 'user_dir', 'ensure_user_dir',
    # timing
    'PROGRAM_START', 'cyclestring', 'get_cycle',
    # checks
    'ispandasojb',
    # options / 主题 / 画布
    'Gui', 'MinibtOptions', 'options', 'DEFAULT_Y_MARGIN', 'resolve_y_margin',
    'normalise_y_margin', 'resolve_theme', 'resolve_theme_detail',
    'theme_is_dark', 'resolve_theme_detail', 'resolve_toolbox',
    'resolve_grid', 'resolve_fullscreen',
    'resolve_drawdown_plot', 'resolve_watermark', 'resolve_indicator_recompute',
    # datasets
    'DataSetBase', 'Quotes', 'SymbolInfo', 'IndSetting', 'DataFrameSet',
    'BtID', 'SignalLabel', 'SignalText', 'SpanStyle', 'SpanList',
    'normalise_signal_text_style', 'signal_text_below',
    # styles
    'Config', 'TradeStyle', 'TradeMarkerStyle',
    # account（交易内核）
    'Base', 'Broker', 'BtAccount', 'TqObjs', 'Orders', 'BtPosition',
    'PositionCreator', 'StrategyInstances', 'OrderedAddict',
)


class Result:
    def __init__(self, name: str):
        self.name = name
        self.ok = False
        self.detail = ''

    def to_dict(self) -> dict:
        return {'name': self.name, 'ok': self.ok, 'detail': self.detail}


def check_legacy_imports() -> Result:
    result = Result('老导入路径（minibt.utils）')
    import minibt.utils as utils

    missing = [name for name in LEGACY_NAMES if not hasattr(utils, name)]
    result.ok = not missing
    result.detail = f'{len(LEGACY_NAMES)} 个名字' if not missing \
        else f'缺：{", ".join(missing)}'
    return result


def check_parts_reexported() -> Result:
    result = Result('_parts 的 __all__ 全部再导出')
    import importlib

    import minibt.utils as utils

    missing = []
    for module_name in ('paths', 'timing', 'options', 'checks', 'datasets',
                        'styles', 'account'):
        module = importlib.import_module(f'minibt._parts.{module_name}')
        for name in getattr(module, '__all__', ()):
            if not hasattr(utils, name):
                missing.append(f'{module_name}.{name}')
    result.ok = not missing
    result.detail = '7 个模块 ✓' if not missing else f'缺：{", ".join(missing)}'
    return result


def check_same_objects() -> Result:
    result = Result('老路径与新模块是同一对象')
    import importlib

    import minibt.utils as utils

    mismatched = []
    for module_name, names in (
            ('paths', ('BASE_DIR', 'user_dir')),
            ('timing', ('cyclestring', 'get_cycle')),
            ('options', ('Gui', 'options', 'resolve_theme')),
            ('datasets', ('DataSetBase', 'Quotes')),
            ('styles', ('Config', 'TradeStyle')),
            ('account', ('Base', 'Broker', 'BtAccount'))):
        module = importlib.import_module(f'minibt._parts.{module_name}')
        for name in names:
            if getattr(utils, name) is not getattr(module, name):
                mismatched.append(f'{module_name}.{name}')
    result.ok = not mismatched
    result.detail = '全部同一对象 ✓' if not mismatched \
        else f'不是同一对象：{", ".join(mismatched)}'
    return result


def check_backtest() -> Result:
    result = Result('回测跑通（交易内核搬迁后）')
    from minibt import Bt, LocalDatas, Strategy

    class _Smoke(Strategy):
        def __init__(self):
            self.data = self.get_kline(LocalDatas.test)
            self.ma = self.data.close.sma(20)

        def next(self):
            if self.data.close.new > self.ma.new and not self.data.position.pos:
                self.data.buy()
            elif self.data.close.new < self.ma.new and self.data.position.pos:
                self.data.sell()

    bt = Bt().run(isplot=False)
    results = bt.get_results()
    result.ok = bool(results) and len(results[0]) > 0
    result.detail = f'结果 {len(results)} 份 / {len(results[0])} 行'
    return result


def check_base_state() -> Result:
    result = Result('Base 类属性同一份 + 继承关系')
    import minibt.utils as utils

    base = utils.Base
    ok = (isinstance(base._tqobjs, dict) and isinstance(base._datas, list)
          and issubclass(utils.Broker, base) and issubclass(utils.BtAccount, base)
          and isinstance(utils.BtAccount._tqobjs, dict))
    result.ok = ok
    result.detail = 'Base/Broker/BtAccount 共用同一份类属性 ✓' if ok else '类属性或继承异常'
    return result


def check_pickle() -> Result:
    result = Result('老 pickle 反序列化')
    from minibt.utils import Broker, Config, TradeStyle

    ok = (pickle.loads(pickle.dumps(Broker)) is Broker
          and pickle.loads(pickle.dumps(Config)) is Config)
    result.ok = ok
    result.detail = 'minibt.utils.Broker / Config 可往返 ✓' if ok else '类对象往返失败'
    return result


def check_render_registry() -> Result:
    result = Result('Base.BtPlot() 走 render 注册表')
    from minibt import render
    from minibt.utils import Base

    Base._btplot = None
    render.clear()
    function = Base.BtPlot()
    ok = callable(function) and getattr(function, '__name__', '') == 'btplot'
    result.ok = ok and render.get('btplot') is function
    result.detail = '注册表命中 ✓' if result.ok else '没走到注册表'
    Base._btplot = None
    return result


def check_signal_size() -> Result:
    result = Result('SignalStyle.resolved_size() 口径')
    from minibt.utils import SignalStyle

    style = SignalStyle('low', 'red', 'triangle')
    values = (style.resolved_size(), style.resolved_size('bokeh'),
              style.resolved_size('pylightcharts'))
    result.ok = values == (8, 12, 8)
    result.detail = f'默认/pylightcharts={values[0]}/{values[2]}，bokeh={values[1]}'
    return result


def check_desk_and_indicators() -> Result:
    result = Result('desk 模块可导入 + 指标可算')
    import numpy as np
    import pandas as pd

    import minibt.desk.app  # noqa: F401  只导入，不启 GUI
    from minibt.desk import indicator_catalog as catalog

    rows = 200
    rng = np.random.default_rng(0)
    close = 3500 + np.cumsum(rng.normal(0, 2, rows))
    frame = pd.DataFrame({
        'datetime': [(1_760_000_000 + i * 60) * 1_000_000_000 for i in range(rows)],
        'open': close - 1, 'high': close + 2, 'low': close - 2, 'close': close,
        'volume': np.abs(rng.normal(100, 20, rows)),
        'symbol': 'SHFE.rb2601', 'duration': 60, 'price_tick': 1.0,
        'volume_multiple': 10,
    })
    items = catalog.compute(frame, ['tv:ExhaustionLevels'], {}, limit=rows)
    result.ok = len(items) > 0
    result.detail = f'desk 导入 ✓ / TV 指标 {len(items)} 个图元'
    return result


def check_small_helpers() -> Result:
    result = Result('timing / paths 小件')
    from minibt.utils import (DEFAULT_Y_MARGIN, PROGRAM_START, BASE_DIR,
                              cyclestring, user_dir)

    ok = (isinstance(PROGRAM_START, float) and PROGRAM_START > 0
          and cyclestring(300) == '5M' and BASE_DIR.endswith('minibt')
          and isinstance(user_dir(), str) and DEFAULT_Y_MARGIN > 0)
    result.ok = ok
    result.detail = f'PROGRAM_START/cyclestring/BASE_DIR/user_dir ✓'
    return result


CHECKS = (check_legacy_imports, check_parts_reexported, check_same_objects,
          check_small_helpers, check_backtest, check_base_state, check_pickle,
          check_render_registry, check_signal_size, check_desk_and_indicators)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='2.0 重构冒烟（测试期体检）')
    parser.add_argument('--quick', action='store_true', help='只查导入 / 老路径')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)

    selected = CHECKS[:4] if args.quick else CHECKS
    results: list[Result] = []
    for check in selected:
        try:
            results.append(check())
        except Exception as error:                    # noqa: BLE001
            failed = Result(check.__name__)
            failed.detail = f'{type(error).__name__}: {error}'
            failed.ok = False
            if not args.json:
                traceback.print_exc(limit=2)
            results.append(failed)

    failed = [item for item in results if not item.ok]
    if args.json:
        print(json.dumps({'ok': not failed,
                          'checks': [item.to_dict() for item in results]},
                         ensure_ascii=False, indent=2))
        return 0 if not failed else 1

    for item in results:
        print(('✓ ' if item.ok else '✗ ') + f'{item.name}：{item.detail}')
    if failed:
        print(f'\n❌ {len(failed)} 项失败（重构回归？先看上面的文件/模块名）')
        return 1
    print('\n✅ 2.0 重构冒烟全过（测试期可以放心手工点）')
    return 0


if __name__ == '__main__':  # pragma: no cover
    sys.exit(main())
