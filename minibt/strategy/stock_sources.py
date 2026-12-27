# -*- coding: utf-8 -*-
"""股票在线数据源 Mixin（PyTDX / baostock / akshare；从 strategy/base.py 拆出）。"""
from __future__ import annotations

import time
from datetime import datetime, timedelta

import pandas as pd

from ..indicators import FILED
from ..utils import FilteredOutputRedirector, cache


class StockDataSourceMixin:
    @staticmethod
    @cache
    def _pytdx_category_dict(category="pytdx_category_dict") -> dict:
        """
        ## 缓存PyTDX的周期-类别编码映射（静态方法，缓存结果避免重复计算）
        - PyTDX通过类别编码区分不同K线周期，该方法提供周期（秒/字符串）到编码的映射

        Args:
            category (str): 映射名称（预留参数，无实际作用）

        Returns:
            dict: 周期到PyTDX类别的映射，键为周期（秒或'D'/'W'等），值为类别编码
        """
        return dict(zip(
            [60, 5*60, 15*60, 30*60, 60*60, 60*60*24, 'W', 'M', 'S', 'Y'],
            [7, 0, 1, 2, 3, 4, 5, 6, 10, 11]
        ))

    def _get_pytdx_data(self, symbol, cycle, lenght=800, **kwargs):
        """
        ## 通过PyTDX获取股票K线数据（内部方法，供get_data调用）
        - 支持分批次获取（PyTDX单次最大获取800根），自动合并数据并格式化

        Args:
            symbol (str): 股票代码（如'600000'，沪市前加'6'，深市前加'0'）
            cycle (int): K线周期（秒，如60=1分钟，300=5分钟）
            lenght (int): 数据长度（默认800，最大支持2400）

        Returns:
            pd.DataFrame: 格式化后的K线数据，包含['datetime', 'open', 'high', 'low', 'close', 'volume', 'symbol', 'duration', 'price_tick', 'volume_multiple']

        Raises:
            AssertionError: 获取数据为空时触发
        """
        if not hasattr(self, "_pytdx"):
            try:
                from pytdx.hq import TdxHq_API
                from pytdx.config.hosts import hq_hosts
                self._pytdx = TdxHq_API()
            except ImportError:
                raise ImportError("请安装pytdx（pip install pytdx）以使用PyTDX数据源")
        assert self._pytdx, "PyTDX API初始化失败"

        # PyTDX服务器配置（默认取第5个服务器）
        ip = kwargs.pop('ip', hq_hosts[4][1])
        port = kwargs.pop('port', hq_hosts[4][2])
        with self._tdxapi.connect(ip, port):
            # 根据周期获取PyTDX类别编码
            category = self._pytdx_category_dict().get(cycle)
            # 判断市场（沪市代码以'6'开头，深市以'0'开头）
            mk = 1 if symbol[0] == '6' else 0
            data = []
            # 计算分批次数量（PyTDX单次最大800根）
            div, mod = divmod(lenght, 800)
            # 处理余数批次（若mod>0，先获取余数部分）
            if mod:
                data += self._tdxapi.get_security_bars(
                    category, mk, symbol, div*800, mod)
            # 处理完整批次（每次800根）
            for i in range(div):
                data += self._tdxapi.get_security_bars(
                    category, mk, symbol, i*800, 800)
            # 转换为DataFrame并格式化
            data = self._tdxapi.to_df(data)
            assert not data.empty, "获取数据失败"
            # 字段映射与格式处理
            data['volume'] = data.vol  # PyTDX的成交量字段为'vol'，统一为'volume'
            data.datetime = pd.to_datetime(data.datetime)  # 转换时间格式
            data = data[FILED.ALL]
        # tdxapi.close()
        return data

    def _get_baostock_data(self, symbol, duration_seconds, data_length=800, **kwargs):
        if not hasattr(self, "_baostock"):
            try:
                with FilteredOutputRedirector():
                    import baostock as bs
                    self._baostock = bs
                    bs.logout()
            except ImportError:
                raise ImportError(
                    "请安装baostock（pip install baostock）以使用Baostock数据源")

        assert self._baostock, "baostock初始化失败"
        # 1. Baostock参数映射
        cycle_map = {
            300: '5',        # 5分钟
            900: '15',       # 15分钟
            1800: '30',      # 30分钟
            3600: '60',      # 60分钟
            86400: 'd',      # 日线
            604800: 'w',     # 周线
            2592000: 'm'     # 月线
        }
        if isinstance(duration_seconds, (float, int)):
            duration_seconds = int(duration_seconds)
            assert duration_seconds in cycle_map, f"Baostock不支持{duration_seconds}秒周期，支持{list(cycle_map.keys())}"
            bs_frequency = cycle_map[duration_seconds]

        # 股票代码映射
        bs_symbol = f"sh.{symbol}" if symbol.startswith(
            '6') else f"sz.{symbol}"

        # 2. 处理日期参数
        end_date = kwargs.get('end_date', None)
        start_date = kwargs.get('start_date', None)

        # 如果没有提供end_date，使用当前日期
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        data_length = data_length if isinstance(
            data_length, int) and data_length > 0 else 800
        # 如果没有提供start_date，根据data_length计算
        if start_date is None:
            # 估算每个周期对应的天数（保守估计）
            if duration_seconds >= 86400:  # 日线及以上
                days_per_period = duration_seconds / 86400
            else:  # 分钟线，假设每天有4小时交易时间
                days_per_period = duration_seconds / (4 * 3600) / 24

            # 计算需要的天数并转换为日期
            required_days = data_length * days_per_period * 1.5  # 增加50%缓冲考虑非交易日
            start_date = (datetime.now() -
                          timedelta(days=required_days)).strftime('%Y-%m-%d')

        # 4. 分段获取数据
        data_list = []
        batch_size = 200  # 每批次获取200天数据，可根据需要调整

        # 将日期字符串转换为datetime对象以便计算
        start_dt = datetime.strptime(start_date, '%Y-%m-%d')
        end_dt = datetime.strptime(end_date, '%Y-%m-%d')
        fields = kwargs.pop("fields", "date,open,high,low,close,volume")
        adjustflag = kwargs.pop("adjustflag", "1")
        # 计算需要分成多少批次
        total_days = (end_dt - start_dt).days
        num_batches = max(1, (total_days + batch_size - 1) // batch_size)

        for i in range(num_batches):
            # 计算当前批次的起始和结束日期
            batch_start_dt = start_dt + timedelta(days=i * batch_size)
            batch_end_dt = min(
                start_dt + timedelta(days=(i + 1) * batch_size), end_dt)

            batch_start_date = batch_start_dt.strftime('%Y-%m-%d')
            batch_end_date = batch_end_dt.strftime('%Y-%m-%d')

            # print(f"正在获取第{i+1}/{num_batches}批次数据: {batch_start_date} 至 {batch_end_date}")

            # 调用Baostock接口获取K线
            rs = self._baostock.query_history_k_data_plus(
                code=bs_symbol,
                fields=fields,
                frequency=bs_frequency,
                adjustflag=adjustflag,
                start_date=batch_start_date,
                end_date=batch_end_date,
            )

            if rs.error_code != '0':
                # print(f"Baostock第{i+1}批次获取失败：{rs.error_msg}，跳过该批次")
                continue

            # 收集当前批次数据
            while rs.next():
                data_list.append(rs.get_row_data())

            # 添加短暂延迟避免请求过于频繁
            # time.sleep(0.1)

        # 5. 数据格式化
        if not data_list:
            raise ValueError("Baostock获取数据为空")

        data = pd.DataFrame(data_list, columns=[
                            'date', 'open', 'high', 'low', 'close', 'volume'])

        # 数据类型转换
        numeric_cols = ['open', 'high', 'low', 'close', 'volume']
        data[numeric_cols] = data[numeric_cols].astype(float)
        data['datetime'] = pd.to_datetime(data['date'])

        # 按时间排序并去重
        data = data.sort_values(
            'datetime').drop_duplicates(subset=['datetime'])

        # 如果指定了data_length，截取指定长度的数据
        if isinstance(data_length, int) and len(data) > data_length:
            data = data.tail(data_length)

        # 保留必要列
        data = data[['datetime', 'open', 'high', 'low', 'close', 'volume']]

        # 6. 登出Baostock
        with FilteredOutputRedirector():
            bs.logout()
        return data.reset_index(drop=True)

    def _get_akshare_data(self, symbol: str, duration_seconds, data_length: int | None = None, **kwargs):
        if not hasattr(self, "_akshare"):
            try:
                import akshare as ak
                self._akshare = ak
            except ImportError:
                raise ImportError(
                    "请安装akshare（pip install akshare）以使用AkShare数据源")
        assert self._akshare, "akshare初始化失败"

        # 1. AkShare参数映射（周期/数据长度）
        # 1.1 周期映射：duration_seconds -> akshare的period参数
        cycle_map = {
            60: '1',
            300: '5',        # 5分钟
            900: '15',       # 15分钟
            1800: '30',      # 30分钟
            3600: '60',      # 60分钟
            86400: 'daily',      # 日线
            604800: 'weekly',     # 周线
            2592000: 'monthly'     # 月线
        }
        period = kwargs.pop("period", None)
        if period not in ["1", "5", "15", "30", "60", "daily", "weekly", "monthly"]:
            if duration_seconds in cycle_map:
                period = cycle_map[duration_seconds]
            else:
                period = '1'
        start_date = kwargs.pop("start_date", "19700101")
        end_date = kwargs.pop("end_date", "20500101")
        adjust = kwargs.pop("adjust", "qfq")
        timeout = kwargs.pop("timeout", 30)  # 默认 30 秒超时
        isreset = True

        # 带重试的 AkShare 数据获取
        max_retries = 3
        last_error = None
        for attempt in range(max_retries):
            try:
                if symbol.isdigit():  # 股票
                    if period not in ["daily", "weekly", "monthly"]:
                        period = "daily"
                    data: pd.DataFrame = self._akshare.stock_zh_a_hist(
                        symbol=symbol,
                        period=period,
                        start_date=start_date,
                        end_date=end_date,
                        adjust=adjust,
                        timeout=timeout
                    )
                else:  # 期货
                    if period in ["1", "5", "15", "30", "60"]:
                        data = self._akshare.futures_zh_minute_sina(
                            symbol, period)
                        isreset = False
                    else:
                        start_date = kwargs.pop("start_date", "19900101")
                        end_date = kwargs.pop("end_date", "20500101")
                        data = self._akshare.futures_hist_em(
                            symbol, period, start_date, end_date)
                break  # 成功则跳出重试循环
            except Exception as e:
                last_error = e
                if attempt < max_retries - 1:
                    wait = 2 ** attempt  # 1s, 2s, 4s 指数退避
                    time.sleep(wait)
                    continue
                # 最后一次重试仍失败，抛出更友好的错误
                raise ConnectionError(
                    f"AkShare 获取股票 {symbol} 数据失败（重试{max_retries}次）: {last_error}\n"
                    f"请检查: 1) 网络连接是否正常 2) 股票代码是否正确 "
                    f"3) akshare 版本是否最新（pip install --upgrade akshare）"
                ) from last_error

        if isreset:
            data.rename(columns={
                "日期": "datetime",
                "开盘": "open",
                "收盘": "close",
                "最高": "high",
                "最低": "low",
                "成交量": "volume",
            }, inplace=True)
        # 3. 数据格式化（AkShare返回的index为date，需转换为datetime列）
        # data.reset_index(drop=True, inplace=True)
        data['datetime'] = pd.to_datetime(data['datetime'])
        # data.rename(columns={'date': 'datetime'}, inplace=True)  # 统一列名为datetime

        # 3.1 保留必要列（AkShare可能返回extra列，如amount，需过滤）
        data = data[FILED.ALL]

        # 3.2 截取指定长度（从最新数据往前取）
        # 1.2 数据长度默认10000，AkShare返回数据已按时间升序排列
        if isinstance(data_length, int) and data_length > 0 and data_length < len(data):
            data = data.tail(data_length).reset_index(drop=True)
        # 4. 数据校验
        assert not data.empty, "AkShare获取数据为空"
        return data

    # ==================================================================
    # 富途 OpenD（股票数据源）
    # ==================================================================
    #: 周期（秒）→ futu KLType 名称（不支持的周期回退 K_1M ✓）
    _FUTU_KLNAME = {
        60: 'K_1M', 180: 'K_3M', 300: 'K_5M', 900: 'K_15M',
        1800: 'K_30M', 3600: 'K_60M', 7200: 'K_120M',
        10800: 'K_180M', 14400: 'K_240M',
        86400: 'K_DAY', 604800: 'K_WEEK', 2419200: 'K_MON',
        7776000: 'K_QUARTER', 31536000: 'K_YEAR',
    }

