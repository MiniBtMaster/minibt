"""预测量模型（``minibt.lab.models``）

qlib 的 ``Forecast Model`` 在 minibt 里的轻量版：**特征 → 未来收益** 的
监督学习回归器，输出每天每个标的的分数（供组合回测使用）。

```python
from minibt.lab.models import SklearnModel

model = SklearnModel('hist_gradient_boosting', max_iter=200)
model.fit(X_train, y_train)       # X: 长表 (datetime, instrument) × 特征
pred = model.predict(X_test)      # -> np.ndarray
```

默认用 sklearn（minibt 已依赖）；装了 ``lightgbm`` 时可用
``SklearnModel('lightgbm', n_estimators=300)``。

> 注意：这里只做**预测分数**，不做交易决策；仓位 / 执行在
> :mod:`minibt.lab.portfolio` 或 ``elegantrl``。
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

__all__ = ['SklearnModel', 'make_model']


class SklearnModel:
    """sklearn / LightGBM 回归器封装（接口与 qlib Model 简化版一致 ✓）"""

    def __init__(self, kind: str = 'hist_gradient_boosting', **params):
        self.kind = str(kind or 'hist_gradient_boosting').lower()
        self.params = dict(params or {})
        self.model: Any = None

    # ------------------------------------------------------------------
    def _make(self):
        if self.kind in ('lightgbm', 'lgb', 'lgbm'):
            try:
                import lightgbm as lgb
            except Exception as error:                           # noqa: BLE001
                raise ImportError(
                    'LightGBM 模型需要 lightgbm：pip install lightgbm'
                ) from error
            defaults = {'n_estimators': 300, 'learning_rate': 0.05,
                        'num_leaves': 31, 'verbosity': -1}
            defaults.update(self.params)
            return lgb.LGBMRegressor(**defaults)
        if self.kind in ('xgboost', 'xgb'):
            try:
                import xgboost as xgb
            except Exception as error:                           # noqa: BLE001
                raise ImportError(
                    'XGBoost 模型需要 xgboost：pip install xgboost'
                ) from error
            defaults = {'n_estimators': 300, 'learning_rate': 0.05,
                        'max_depth': 5}
            defaults.update(self.params)
            return xgb.XGBRegressor(**defaults)
        from sklearn.ensemble import HistGradientBoostingRegressor
        defaults = {'max_iter': 200, 'learning_rate': 0.05,
                    'max_depth': None, 'random_state': 42}
        defaults.update(self.params)
        return HistGradientBoostingRegressor(**defaults)

    # ------------------------------------------------------------------
    @staticmethod
    def _values(frame):
        if isinstance(frame, (pd.DataFrame, pd.Series)):
            return np.asarray(frame.to_numpy(), dtype=float)
        return np.asarray(frame, dtype=float)

    def fit(self, features, label) -> 'SklearnModel':
        x = self._values(features)
        y = self._values(label).reshape(-1)
        mask = np.isfinite(x).all(axis=1) & np.isfinite(y)
        if mask.sum() < 10:
            raise ValueError(f'训练样本太少（{int(mask.sum())} < 10）')
        self.model = self._make()
        self.model.fit(x[mask], y[mask])
        return self

    def predict(self, features) -> np.ndarray:
        if self.model is None:
            raise RuntimeError('模型还没 fit')
        x = self._values(features)
        return np.asarray(self.model.predict(x), dtype=float)

    def __repr__(self) -> str:
        state = 'fitted' if self.model is not None else 'unfitted'
        return f'SklearnModel({self.kind!r}, {state})'


def make_model(spec: dict | None) -> SklearnModel | None:
    """配置 ``{'kind': 'sklearn', 'params': {...}}`` → 模型 ✓"""
    if not spec:
        return None
    if isinstance(spec, SklearnModel):
        return spec
    params = dict(spec.get('params') or {})
    kind = str(spec.get('kind') or 'hist_gradient_boosting')
    return SklearnModel(kind, **params)
