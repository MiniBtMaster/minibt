# coding: utf-8
"""Onboarding sample strategy: MA crossover on bundled synthetic BTC daily data.

Used by the 3-step onboarding task card ("运行示例回测"). No market-data
account is required; the dataset is 100% synthetic demo data.
"""
from minibt import LocalDatas, Strategy


class OnboardingMaCross(Strategy):
    params = dict(length1=10, length2=20)

    def __init__(self):
        self.kline = self.get_kline(LocalDatas.sample_btc_daily)
        self.ma1 = self.kline.close.sma(self.params.length1)
        self.ma2 = self.kline.close.sma(self.params.length2)
        self.long_signal = self.ma1.cross_up(self.ma2)
        self.short_signal = self.ma1.cross_down(self.ma2)

    def next(self):
        if not self.kline.position and self.long_signal.new:
            self.kline.buy()
        elif self.kline.position > 0 and self.short_signal.new:
            self.kline.sell()
