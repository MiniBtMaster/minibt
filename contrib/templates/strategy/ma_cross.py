# coding: utf-8
"""Minimal strategy template (G13): dual moving-average crossover."""
from __future__ import annotations

from minibt import Strategy


class TemplateMaCross(Strategy):
    """Copy and rename this class; add code/params/risk controls as needed."""

    params = dict(length1=10, length2=20)

    def __init__(self):
        self.kline = self.get_kline()
        self.ma1 = self.kline.close.sma(self.params.length1)
        self.ma2 = self.kline.close.sma(self.params.length2)
        self.long_signal = self.ma1.cross_up(self.ma2)
        self.short_signal = self.ma1.cross_down(self.ma2)

    def next(self):
        if not self.kline.position and self.long_signal.new:
            self.kline.buy()
        elif self.kline.position > 0 and self.short_signal.new:
            self.kline.sell()
