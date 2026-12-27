"""Generate the synthetic global sample CSVs shipped in minibt/data/test/.

The data is 100% synthetic (deterministic seed), created by this project and
released under the Apache-2.0 license together with the package. It is NOT real
market data and must not be used for trading decisions.

Run from the repository root (the folder containing ``minibt/`` or this
package folder itself)::

    python scripts/gen_global_samples.py
"""
from __future__ import annotations

import datetime as dt
import math
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
OUT = os.path.join(PKG, 'data', 'test')

HEADER = ('datetime,id,open,high,low,close,volume,open_oi,close_oi,'
          'symbol,duration,price_tick,volume_multiple')

SPECS = [
    # name, symbol, start price, daily drift, daily vol, bars, weekdays_only, start date
    ('sample_btc_daily', 'CRYPTO.BTCUSDT', 42000.0, 0.0008, 0.028, 420, False, dt.date(2024, 1, 1)),
    ('sample_eth_daily', 'CRYPTO.ETHUSDT', 2300.0, 0.0006, 0.032, 420, False, dt.date(2024, 1, 1)),
    ('sample_spy_daily', 'US.SPY', 470.0, 0.0004, 0.009, 420, True, dt.date(2024, 1, 2)),
]


def _tick(price: float) -> float:
    return 0.01 if price < 1000 else 0.1


def write_sample(name: str, symbol: str, start: float, drift: float,
                 vol: float, bars: int, weekdays_only: bool,
                 start_date: dt.date) -> str:
    rng = random.Random(f'{name}-seed')
    price = start
    day = start_date
    rows = []
    idx = 0
    while len(rows) < bars:
        if weekdays_only and day.weekday() >= 5:
            day += dt.timedelta(days=1)
            continue
        ret = drift + vol * rng.gauss(0.0, 1.0)
        ret = max(-0.25, min(0.25, ret))
        open_ = price
        close = max(0.01, open_ * math.exp(ret))
        high = max(open_, close) * (1.0 + abs(rng.gauss(0.0, vol / 2.5)))
        low = min(open_, close) * (1.0 - abs(rng.gauss(0.0, vol / 2.5)))
        tick = _tick(close)
        open_ = round(open_, 2)
        high = round(high, 2)
        low = round(low, 2)
        close = round(close, 2)
        # keep OHLC consistent after rounding
        high = max(high, open_, close)
        low = min(low, open_, close)
        if high <= low:
            high = round(low + 2 * tick, 2)
        volume = round(abs(rng.gauss(1_000_000, 400_000)) + 1000.0, 0)
        idx += 1
        rows.append(','.join([
            day.strftime('%Y-%m-%d %H:%M:%S'),
            f'{idx:.1f}', f'{open_:.2f}', f'{high:.2f}', f'{low:.2f}',
            f'{close:.2f}', f'{volume:.1f}', '0.0', '0.0',
            symbol, '86400', f'{tick:.2f}', '1.0',
        ]))
        price = close
        day += dt.timedelta(days=1)
    path = os.path.join(OUT, f'{name}.csv')
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(HEADER + '\n')
        handle.write('\n'.join(rows) + '\n')
    return path


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    for spec in SPECS:
        path = write_sample(*spec)
        print(f'wrote {path}')
    try:
        from minibt.data.tools import reset_index
        reset_index()
        print('LocalDatas index reset (base_only)')
    except Exception as error:  # noqa: BLE001
        print(f'[warn] reset_index failed: {error!r}')


if __name__ == '__main__':
    main()
