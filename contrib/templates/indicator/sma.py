# coding: utf-8
"""Minimal indicator template (G13): simple moving average (function + class)."""
from __future__ import annotations

from minibt import BtIndicator


def template_sma(frame, length: int = 20):
    """Functional form: returns a Series named `sma`."""
    return frame['close'].rolling(int(length)).mean().rename('sma')


class TemplateSma(BtIndicator):
    """Class form: shown in the indicator picker with editable params."""

    lines = ('sma',)
    params = dict(length=20)
    overlap = True

    def next(self):
        return self.close.rolling(int(self.params.length)).mean()
