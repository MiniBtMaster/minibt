# -*- coding: utf-8 -*-
"""富途 OpenD 数据源方法（从 strategy/base.py 拆出的 P2-1 第一块）。"""
from __future__ import annotations

import os

import pandas as pd



class FutuDataSourceMixin:
    @staticmethod
    def _futu_code(symbol: str) -> str:
        """股票代码 → futu 代码：``600000`` → ``SH.600000``、``00700`` → ``HK.00700``

        已带前缀（``SZ.000001`` / ``HK.00700`` / ``US.AAPL``）原样返回 ✓
        """
        text = str(symbol or '').strip().upper()
        if not text:
            return ''
        if '.' in text:
            left, right = text.split('.', 1)
            if left in ('SH', 'SZ', 'HK', 'US'):
                return text
            if right in ('SH', 'SZ', 'HK', 'US'):      # ``600000.SH`` → ``SH.600000``
                return f'{right}.{left}'
            return text
        if text.isdigit():
            if len(text) == 5:                       # 港股（futu 统一 5 位）
                return f'HK.{text}'
            if len(text) != 6:
                raise ValueError(f'无法识别的股票代码：{symbol!r}')
            return f'SH.{text}' if text[0] in '659' else f'SZ.{text}'
        return f'US.{text}'                          # 美股 ticker（AAPL / SPY）

    def _get_futu_data(self, symbol, duration_seconds, data_length=800,
                       **kwargs):
        """从**富途 OpenD**（OpenAPI）取股票 / ETF / 港美股 K 线。

        与 akshare / baostock 的区别：数据来自**本机 FutuOpenD 网关**，
        所以**必须先启动并登录 FutuOpenD**；连不上时按用户要求**直接抛错终止**
        （而不是静默返回空数据）。

        Args:
            symbol: ``600000`` / ``SH.600000`` / ``00700`` / ``HK.00700`` / ``AAPL``
            duration_seconds: 周期（秒），见 ``_FUTU_KLNAME``
            data_length: 需要多少根（默认 800；内部按 1000/页分页拉取 ✓）
            host / port: FutuOpenD 网关（默认 ``127.0.0.1:11111``）
            adjust_type: ``'qfq'``（默认，前复权）/ ``'hfq'`` / ``'none'``
            timeout: 端口探测超时秒数（默认 8）

        Raises:
            ImportError: 没装 ``futu-api``
            RuntimeError: 未启动 / 连不上 FutuOpenD，或 futu 返回错误（额度用尽等）
        """
        # ★ 兼容**旧版 futu**（仓库里附带的 ``futu/`` 是 10.02，``*_pb2.py``
        #   是旧 protoc 生成的）：protobuf 太新时切纯 Python 解析 ✓
        #   （用 importlib.metadata 查版本，**不 import protobuf**，
        #   否则会在设环境变量前就把 cpp 实现锁死 ✗）
        if not os.environ.get('PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION'):
            try:
                import importlib.metadata as _metadata
                _parts = [int(x) for x in
                          _metadata.version('protobuf').split('.')[:2]]
                if _parts and (_parts[0] > 3
                               or (_parts[0] == 3 and _parts[1] >= 21)):
                    os.environ[
                        'PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION'] = 'python'
            except Exception:                                    # noqa: BLE001
                pass
        try:
            from futu import (AuType, KLType, OpenQuoteContext, RET_OK,
                              SysConfig)
        except ImportError as error:                             # noqa: BLE001
            raise ImportError(
                '未安装 futu-api：请先 pip install futu-api，并启动 FutuOpenD'
                '（富途 OpenAPI 网关，默认 127.0.0.1:11111）'
            ) from error

        import socket

        host = str(kwargs.pop('host', None) or '127.0.0.1')
        port = int(kwargs.pop('port', None) or 11111)
        timeout = int(kwargs.pop('timeout', None) or 8)
        adjust = str(kwargs.pop('adjust_type', None) or 'qfq').lower()

        # ① 先探端口：OpenD 没开时给**看得懂**的提示（而不是一长串栈 ✓）
        try:
            with socket.create_connection((host, port), timeout=timeout):
                pass
        except OSError as error:
            raise RuntimeError(
                f'未检测到 FutuOpenD 网关（{host}:{port}）：{error}。\n'
                '请先启动并登录 FutuOpenD（富途 OpenAPI），再重试；\n'
                '或者改用 data_source="akshare" / "baostock" / "pytdx"。'
            ) from error

        code = self._futu_code(symbol)
        ktype = getattr(KLType,
                        self._FUTU_KLNAME.get(int(duration_seconds), 'K_1M'))
        autype = {'none': getattr(AuType, 'NONE', AuType.QFQ),
                  'hfq': AuType.HFQ}.get(adjust, AuType.QFQ)
        wanted = max(1, int(data_length or 800))

        ctx = None
        try:
            try:
                SysConfig.set_all_thread_daemon(True)
            except Exception:                                    # noqa: BLE001
                pass
            ctx = OpenQuoteContext(host=host, port=port)
            frames, page_key, pages = [], None, 0
            # futu 单页最多 1000 根 → 分页直到够数（最多 20 页 = 2 万根 ✓）
            while pages < 20 and sum(len(f) for f in frames) < wanted:
                ret, data, page_key = ctx.request_history_kline(
                    code, ktype=ktype, autype=autype,
                    max_count=1000, page_req_key=page_key)
                if ret != RET_OK:
                    raise RuntimeError(
                        f'富途取 K 线失败（{code} {ktype}）：{data}\n'
                        '常见原因：① 历史 K 线额度用尽（股票 100 只 / 期权 20 只，'
                        '7 天滚动释放）② 该市场无行情权限。'
                    )
                if data is None or data.empty:
                    break
                frames.append(data)
                pages += 1
                if not page_key:
                    break
            if not frames:
                raise RuntimeError(
                    f'富途没有返回 K 线数据（{code} {ktype}）：'
                    '请检查代码是否正确 / 是否在交易时段 / 行情权限。')

            frame = pd.concat(frames, ignore_index=True)
            frame = (frame.drop_duplicates(subset='time_key')
                     .sort_values('time_key')
                     .tail(wanted)
                     .reset_index(drop=True))
            frame['datetime'] = pd.to_datetime(frame['time_key'])
            data = frame[['datetime', 'open', 'high', 'low', 'close',
                          'volume']].copy()

            # ② 最小变动价位：futu 快照的 price_spread（股票默认 0.01 ✓）
            price_tick = 1e-2
            try:
                ret, snap = ctx.get_market_snapshot([code])
                if ret == RET_OK and snap is not None and not snap.empty:
                    spread = float(snap['price_spread'].iloc[0])
                    if spread > 0:
                        price_tick = spread
            except Exception:                                    # noqa: BLE001
                pass
            data.add_info(symbol=code, duration=int(duration_seconds),
                          price_tick=price_tick, volume_multiple=1.0)
            return data
        finally:
            if ctx is not None:
                try:
                    ctx.close()
                except Exception:                                # noqa: BLE001
                    pass


