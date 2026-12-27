"""`minibt.desk.info` —— 资讯 / 财经日历 / 宏观（P0，v1.3.7-62）。

用法：

    from minibt.desk import info
    info.news('flash')                      # 读缓存（立刻返回）
    info.refresh_news('flash', on_done=cb)  # 后台抓（OK 后回调）
    info.calendar(days=3)
    info.home_calendar()                    # 首页事件日历（全量 + 日期 ✓）
    info.home_events()                      # 兼容旧调用（= home_calendar 的行）
    info.status()

依赖 **AkShare（可选）**：`pip install "minibt[news]"`；没装时
`status()['installed']` 为 False，页面会提示一条安装命令。
"""
from . import cache, providers, service, sources
from .service import (
                      calendar,
                      clear,
                      event_detail,
                      financials,
                      home_calendar,
                      home_events,
                      macro,
                      news,
                      prune_history,
                      refresh_calendar,
                      refresh_news,
                      refresh_symbol,
                      refresh_symbol_event_stream,
                      refresh_symbol_news,
                      sources_status,
                      status,
                      stock_f10,
                      symbol_event_stream,
                      symbol_events,
                      symbol_info,
                      symbol_news,
)

__all__ = ['cache', 'calendar', 'clear', 'event_detail', 'financials',
           'home_calendar',
           'home_events', 'macro', 'news', 'providers', 'prune_history',
           'refresh_calendar', 'refresh_news', 'refresh_symbol',
           'refresh_symbol_event_stream', 'refresh_symbol_news', 'service',
           'sources', 'sources_status', 'status', 'stock_f10',
           'symbol_event_stream', 'symbol_events', 'symbol_info',
           'symbol_news']
