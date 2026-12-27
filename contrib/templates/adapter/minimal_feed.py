# coding: utf-8
"""Minimal read-only feed adapter template (G13).

Copy this file and `adapter.json`, replace `kind` / `label` / data methods.
Rules:
* `quotes()` / `klines()` / `spec()` / `contracts()` must read cache only;
  network I/O belongs in `warm()` / a background thread (BaseFeed contract);
* no credentials in code; read from environment variables listed in `env`;
* declare capabilities and keep trading disabled unless explicitly implemented.
"""
from __future__ import annotations

from minibt.desk.feeds import BaseFeed


class MinimalFeed(BaseFeed):
    kind = 'template_feed'
    channel = 'template_feed'
    label = 'Template Feed (read-only)'
    supports_trade = False
    read_only_reason = 'Template adapter is read-only'
    __version__ = '0.1.0'

    def __init__(self, api=None, name: str = 'template_feed'):
        super().__init__(api=api, name=name)
        self._quotes: dict[str, dict] = {}
        self._specs: dict[str, dict] = {}

    def available(self) -> bool:
        return self.api is not None

    def valid_symbol(self, symbol: str) -> bool:
        return bool(str(symbol or '').strip())

    def warm(self) -> None:
        """Background warm-up placeholder (no network in template)."""
        return None

    def contracts(self, ins_class: str, exchange: str = '') -> list:
        return []

    def quotes(self, symbols) -> dict:
        wanted = [str(symbol) for symbol in (symbols or [])]
        return {symbol: self._quotes[symbol]
                for symbol in wanted if symbol in self._quotes}

    def spec(self, symbol: str) -> dict:
        return dict(self._specs.get(str(symbol or ''), {}))

    def klines(self, symbol: str, cycle: int, length: int):
        """Return a cached OHLCV frame (or None until warm() fills it)."""
        return None

    def close(self) -> None:
        self.api = None
