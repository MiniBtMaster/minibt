"""可 import 的示例插件对象（供 P1 插件契约示例 / 测试使用）。"""


class Indicator:
    name = 'example_ema_cross'
    category = 'indicator'


class Feed:
    kind = 'example'
    label = '示例数据源'
    supports_trade = False
    read_only_reason = '示例插件只读'


class Module:
    name = 'pack.example'
    label = 'Example Module'


class Strategy:
    name = 'example_ma_cross'
    category = 'strategy'


class Adapter:
    name = 'example.broker.adapter'
    category = 'executor'
