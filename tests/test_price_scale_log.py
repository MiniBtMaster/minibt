import math

import numpy as np
import pandas as pd

from minibt.desk.price_scale_log import (
    from_log, lwc_log_transform, to_log,
)


def test_lwc_price_scale_log_matches_default_formula():
    logical = to_log(8000.0)
    assert logical == math.log10(8000.0 + 0.0001) + 4.0
    assert abs(from_log(logical) - 8000.0) < 1e-6


def test_lwc_price_scale_log_preserves_types_and_non_price_columns():
    series = pd.Series([100.0, 200.0, np.nan], index=['a', 'b', 'c'],
                       name='close')
    out = lwc_log_transform(series)
    assert isinstance(out, pd.Series)
    assert out.index.tolist() == ['a', 'b', 'c']
    assert out.name == 'close'
    assert math.isnan(float(out.loc['c']))
    assert out.loc['a'] == math.log10(100.0001) + 4.0

    frame = pd.DataFrame({
        'datetime': [1, 2], 'open': [100.0, 200.0],
        'high': [110.0, 220.0], 'low': [90.0, 180.0],
        'close': [105.0, 210.0], 'volume': [10, 20],
    })
    out_frame = lwc_log_transform(frame)
    assert out_frame['datetime'].tolist() == [1, 2]
    assert out_frame['volume'].tolist() == [10, 20]
    assert out_frame['open'].iloc[0] == math.log10(100.0001) + 4.0

    arr = lwc_log_transform(np.array([100.0, 200.0]))
    assert isinstance(arr, np.ndarray)
    assert np.allclose(arr, [to_log(100.0), to_log(200.0)])
