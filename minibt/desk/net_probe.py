"""海外 / 券商接口连通性探测（**不装任何券商 SDK 也能跑**）。

用途：在决定「接不接 IB / 海外接口」之前，先量化本机到境外的链路：

* DNS 解析耗时
* TCP 建连耗时（多次采样 → 平均 / P95 / 抖动）
* 丢包率（连接失败次数）
* TLS 握手耗时（仅 443 端口）

判定（`:func:`verdict``）：

=====  ==========================================================
good   丢包 0、P95 ≤ 150ms、抖动 ≤ 50ms → 直连够用
ok     丢包 ≤ 10%、P95 ≤ 350ms        → 可用，需要自动重连
poor   其它                            → 建议代理 / 中转，别直接接
=====  ==========================================================

用法::

    python -m minibt.desk.net_probe                 # 全部目标，各 12 次采样
    python -m minibt.desk.net_probe --target ib
    python -m minibt.desk.net_probe --samples 30 --json

注意：探测的是**本机网络**，不代表券商柜台一定可用（IB 还要求 TWS /
IB Gateway 已登录并允许 127.0.0.1 的 API 连接 ✓）。
"""
from __future__ import annotations

import argparse
import json
import socket
import ssl
import statistics
import sys
import time
from typing import Any

#: 常用目标（IB 的网关域名 + 亚太基准）
TARGETS: dict[str, tuple[str, int]] = {
    # IB 交易服务器（TWS / IB Gateway 自己连的就是这些）
    'ib-cdc1': ('cdc1.ibllc.com', 4001),
    'ib-cdc1-443': ('cdc1.ibllc.com', 443),
    'ib-ndc1': ('ndc1.ibllc.com', 4001),
    'ib-www': ('www.interactivebrokers.com', 443),
    # ★ 外汇 / 贵金属 / 海外历史源（2026-12-25 加；评估 Dukascopy 时量过 ✓）
    'dukascopy': ('datafeed.dukascopy.com', 443),
    'swissquote': ('forex-data-feed.swissquote.com', 443),
    'yahoo': ('query1.finance.yahoo.com', 443),
    # 亚太 / 全球基准（判断「是 IB 的问题还是整体出境问题」）
    'hkex': ('www.hkex.com.hk', 443),
    'google': ('www.google.com', 443),
}

#: 预设分组
GROUPS = {
    'all': tuple(TARGETS),
    'ib': ('ib-cdc1', 'ib-cdc1-443', 'ib-ndc1', 'ib-www'),
    # ★ 全球行情源（Yahoo / Swissquote / Dukascopy）✓
    'global': ('yahoo', 'swissquote', 'dukascopy'),
}


def probe(host: str, port: int, *, samples: int = 12,
          timeout: float = 4.0, interval: float = 0.3) -> dict[str, Any]:
    """对 ``host:port`` 做多轮 DNS + TCP（+ TLS）探测 ✓"""
    samples = max(1, int(samples))
    timeout = max(0.5, float(timeout))
    result: dict[str, Any] = {
        'target': f'{host}:{port}', 'host': host, 'port': int(port),
        'samples': samples, 'ok': 0, 'fail': 0, 'rtt': [],
        'dns_ms': None, 'tls_ms': None, 'error': '',
    }
    address = host
    started = time.perf_counter()
    try:
        info = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        result['dns_ms'] = round((time.perf_counter() - started) * 1000, 1)
        if info:
            address = info[0][4][0]
    except OSError as error:
        result['dns_ms'] = None
        result['error'] = f'DNS 失败：{error}'
        result['fail'] = samples
        return _summarise(result)
    for _ in range(samples):
        begin = time.perf_counter()
        try:
            with socket.create_connection((address, int(port)),
                                          timeout=timeout):
                result['rtt'].append(
                    round((time.perf_counter() - begin) * 1000, 1))
                result['ok'] += 1
        except OSError:
            result['fail'] += 1
        time.sleep(max(0.0, float(interval)))
    if int(port) == 443 and result['ok']:
        begin = time.perf_counter()
        try:
            context = ssl.create_default_context()
            with socket.create_connection((address, int(port)),
                                          timeout=timeout) as raw,                     context.wrap_socket(raw, server_hostname=host):
                result['tls_ms'] = round(
                    (time.perf_counter() - begin) * 1000, 1)
        except (OSError, ssl.SSLError) as error:
            result['error'] = f'TLS 失败：{error}'
    return _summarise(result)


def _summarise(result: dict[str, Any]) -> dict[str, Any]:
    rtt = [float(item) for item in result.get('rtt') or []]
    total = max(1, int(result.get('ok', 0)) + int(result.get('fail', 0)))
    if rtt:
        ordered = sorted(rtt)
        result['avg_ms'] = round(statistics.fmean(rtt), 1)
        result['p95_ms'] = round(
            ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 1)
        result['jitter_ms'] = round(
            statistics.pstdev(rtt), 1) if len(rtt) > 1 else 0.0
    else:
        result['avg_ms'] = result['p95_ms'] = None
        result['jitter_ms'] = None
    result['loss_pct'] = round(result.get('fail', 0) / total * 100, 1)
    level, text = verdict(result)
    result['level'] = level
    result['verdict'] = text
    return result


def verdict(result: dict[str, Any]) -> tuple[str, str]:
    """连通性结论（纯函数，便于单测 ✓）"""
    if not result.get('ok'):
        return 'poor', '完全连不上（DNS / 防火墙 / 网络封锁）→ 必须代理'
    loss = float(result.get('loss_pct') or 0.0)
    p95 = result.get('p95_ms')
    jitter = float(result.get('jitter_ms') or 0.0)
    if loss <= 0 and p95 is not None and p95 <= 150 and jitter <= 50:
        return 'good', '直连稳定（丢包 0、P95 ≤150ms、抖动 ≤50ms）'
    if loss <= 10 and p95 is not None and p95 <= 350:
        return 'ok', (f'可用但会抖（丢包 {loss:g}% / P95 {p95:g}ms / '
                      f'抖动 {jitter:g}ms）→ 必须自动重连')
    return 'poor', (f'不建议直连（丢包 {loss:g}% / P95 {p95 or "-"}ms / '
                    f'抖动 {jitter:g}ms）→ 用代理 / 中转')


def run(targets=None, *, samples: int = 12, timeout: float = 4.0,
        interval: float = 0.3) -> list[dict[str, Any]]:
    """探测一组目标（名字或 ``(host, port)``）✓"""
    if targets is None:
        targets = GROUPS['all']
    out = []
    for item in targets:
        if isinstance(item, tuple):
            name, host, port = '', item[0], item[1]
        else:
            name = str(item)
            if name in GROUPS:
                out.extend(run(GROUPS[name], samples=samples, timeout=timeout,
                               interval=interval))
                continue
            host, port = TARGETS.get(name, ('', 0))
            if not host:
                out.append({'target': name, 'level': 'poor',
                            'verdict': f'未知目标：{name}'})
                continue
        result = probe(host, port, samples=samples, timeout=timeout,
                       interval=interval)
        result['name'] = name or result['target']
        out.append(result)
    return out


def _dash(value, suffix: str = '') -> str:
    return '-' if value is None else f'{value}{suffix}'


def format_report(rows: list[dict[str, Any]]) -> str:
    """人看的报告（终端直接打印 ✓）"""
    lines = []
    for item in rows:
        name = str(item.get('name') or item.get('target') or '')
        target = str(item.get('target') or '')
        lines.append(
            f'{name:<12} {target:<38} '
            f'DNS {_dash(item.get("dns_ms"), "ms"):>8}  '
            f'TCP {_dash(item.get("avg_ms"), "ms"):>8}  '
            f'P95 {_dash(item.get("p95_ms"), "ms"):>8}  '
            f'抖动 {_dash(item.get("jitter_ms"), "ms"):>8}  '
            f'丢包 {_dash(item.get("loss_pct"), "%"):>6}  '
            f'[{item.get("level", "?")}] {item.get("verdict", "")}')
    return chr(10).join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description='探测 IB / 海外接口的连通性（不装券商 SDK 也能跑）')
    parser.add_argument('--target', default='all',
                        help='all / ib / 具体名字（可用逗号分隔）')
    parser.add_argument('--samples', type=int, default=12,
                        help='每个目标采样次数（默认 12）')
    parser.add_argument('--timeout', type=float, default=4.0,
                        help='单次建连超时（秒）')
    parser.add_argument('--interval', type=float, default=0.3,
                        help='采样间隔（秒）')
    parser.add_argument('--json', action='store_true', help='输出 JSON')
    args = parser.parse_args(argv)
    names = [item.strip() for item in str(args.target).split(',')
             if item.strip()] or ['all']
    rows = run(names, samples=args.samples, timeout=args.timeout,
               interval=args.interval)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print(format_report(rows))
        poor = [item for item in rows if item.get('level') == 'poor']
        if poor:
            print(f'\n有 {len(poor)} 个目标不建议直连 → 考虑代理 / 中转')
        else:
            print('\n直连情况良好 ✓')
    return 0 if any(item.get('ok') for item in rows) else 2


if __name__ == '__main__':                       # pragma: no cover
    sys.exit(main())
