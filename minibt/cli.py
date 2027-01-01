"""``minibt`` 命令行入口。

    minibt desk                          # 股票（OpenD 已开）；都没连上 → 离线本地图表
    minibt desk --user 账号 --password 密码   # 期货 + 股票
    minibt desk --user 账号 --password 密码 --no-stocks
    minibt desk --offline                # 离线：直接打开本地图表 ✓
    minibt desk --browser                # 浏览器壳

连接规则（4 种情况）：

| 期货 | 股票 | 结果 |
| --- | --- | --- |
| ✅ | ✅ | 两个都进（报价页可切「股票」） |
| ✅ | ❌ | 只期货（股票 chips 无数据，会有提示） |
| ❌ | ✅ | 只股票（期货页无数据） |
| ❌ | ❌ | **离线模式**：不加载首页 / 行情，直接打开本地图表 |

> 富途网关**不需要账号**（只要打开并登录 FutuOpenD，默认 127.0.0.1:11111）——
> 所以不输天勤账号也能看股票行情。
"""
from __future__ import annotations  # noqa

import argparse
import sys
from pathlib import Path
from typing import Any, Optional


#: 环境变量 → ``(参数名, 对应的命令行开关)``
#:
#: VS Code 扩展 / CI 用：**密码走环境变量**（不出现在命令行 / `ps` 里 ✓）。
#: 命令行给了的参数**永远优先**（这里只补没给的那些 ✓）。
ENV_ARGS = (
    ('MINIBT_TQ_USER', 'user', ('--user', '--天勤账号')),
    ('MINIBT_TQ_ACCOUNT', 'user', ('--user', '--天勤账号')),
    ('MINIBT_TQ_PASSWORD', 'password', ('--password', '--天勤密码')),
    ('MINIBT_FUTU_HOST', 'futu_host', ('--futu-host',)),
    ('MINIBT_FUTU_PORT', 'futu_port', ('--futu-port',)),
    ('MINIBT_DESK_TITLE', 'title', ('--title',)),
    ('MINIBT_DESK_THEME', 'theme', ('--theme',)),
    ('MINIBT_DESK_PORT', 'port', ('--port',)),
    ('MINIBT_DESK_BROWSER', 'browser', ('--browser',)),
    ('MINIBT_DESK_NO_BROWSER', 'no_browser', ('--no-browser',)),
    ('MINIBT_DESK_OFFLINE', 'offline', ('--offline',)),
    ('MINIBT_DESK_NO_STOCKS', 'no_stocks', ('--no-stocks',)),
)

#: 布尔型参数（环境变量里 `1/true/yes/on` 都算真 ✓）
ENV_FLAGS = ('browser', 'offline', 'no_stocks', 'no_browser')

#: 整型参数
ENV_INTS = ('futu_port', 'port')


def _truthy(text) -> bool:
    return str(text or '').strip().lower() in ('1', 'true', 'yes', 'on', 'y')


def apply_env_defaults(args, environ=None, argv=None) -> None:
    """把环境变量填进**命令行没给**的参数（命令行优先级更高 ✓）

    用途：VS Code 扩展把账号放 settings、密码放 SecretStorage，然后**通过
    环境变量**传给子进程 —— 这样密码不会出现在命令行 / `ps` 列表里 ✓

    Args:
        args: :func:`build_parser` 解析出来的命名空间
        environ: 环境变量字典（默认 ``os.environ``，测试可注入）
        argv: 原始命令行（用来判断“用户到底有没有显式给这个开关”）
    """
    import os

    env = os.environ if environ is None else environ
    given = set(argv or ())
    for name, attr, flags in ENV_ARGS:
        value = env.get(name)
        if value is None or value == '':
            continue
        if any(flag in given for flag in flags):
            continue                     # 命令行显式指定 → 不覆盖 ✓
        if attr in ENV_FLAGS:
            if not getattr(args, attr, False) and _truthy(value):
                setattr(args, attr, True)
            continue
        if attr in ENV_INTS:
            try:
                setattr(args, attr, int(value))
            except (TypeError, ValueError):
                pass
            continue
        setattr(args, attr, value)


def build_parser(include_lab: bool = True) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='minibt', description='minibt 命令行')
    try:
        import minibt as _pkg
        _version = getattr(_pkg, '__version__', '?')
    except Exception:                                        # noqa: BLE001
        _version = '?'
    parser.add_argument('--version', action='version',
                        version=f'minibt {_version}')
    sub = parser.add_subparsers(dest='command')
    doctor = sub.add_parser('doctor', help='环境体检（依赖 / 数据目录 / 配置）')
    doctor.add_argument('--json', action='store_true',
                        help='输出纯 JSON（脚本 / CI 用）')
    bench = sub.add_parser('bench', help='运行性能基准（输出 JSON / 基线对比）')
    bench.add_argument('--quick', action='store_true', help='快速基准')
    bench.add_argument('--json', action='store_true', help='stdout 输出纯 JSON')
    bench.add_argument('--out', default=None, help='把报告写入 JSON 文件')
    bench.add_argument('--baseline', default=None,
                       help='与基线 JSON 对比')
    bench.add_argument('--fail-on-regression', action='store_true',
                       help='有回归指标时退出码 1')
    bench.add_argument('--threshold', type=float, default=0.15,
                       help='回归阈值（默认 0.15 = 15%%）')
    repro = sub.add_parser('repro', help='查看 / 校验复现清单（manifest）')
    repro.add_argument('action', choices=('show', 'verify'),
                       help='show 查看摘要 / verify 校验离线结果 JSON')
    repro.add_argument('manifest', help='复现清单 JSON 路径')
    repro.add_argument('result', nargs='?', default=None,
                       help='verify 时必填：BacktestResult JSON 路径')
    repro.add_argument('--json', action='store_true', help='输出纯 JSON')
    plugins = sub.add_parser('plugins', help='查看插件注册表 / 轻量索引')
    plugins.add_argument('--json', action='store_true',
                         help='输出纯 JSON')
    plugins.add_argument('--all', dest='all_plugins', action='store_true',
                         help='包含已禁用插件')
    plugins.add_argument('--type', default=None,
                         help='只显示指定类型（indicator / data / module ...）')
    plugins.add_argument('--discover', action='store_true',
                         help='同时从 Python entry_points 发现插件')
    plugins.add_argument('--id', default=None,
                         help='只查看指定插件 id')
    plugins.add_argument('--export-index', default=None,
                         help='把本地插件索引 JSON 写到指定路径')
    plugins.add_argument('--summary', action='store_true',
                         help='输出插件管理概览统计')
    plugins.add_argument('--markdown', action='store_true',
                         help='输出插件管理 Markdown 摘要')
    plugins.add_argument('--validate-index', default=None,
                         help='校验指定插件索引 JSON')
    plugins.add_argument('--ui-payload', action='store_true',
                         help='输出桌面插件页 UI payload')
    plugins.add_argument('--certify', default=None,
                         help='认证指定插件 id（需配合状态文件持久化）')
    plugins.add_argument('--uncertify', default=None,
                         help='取消认证指定插件 id')
    plugins.add_argument('--note', default='',
                         help='认证备注（配合 --certify/--uncertify）')
    desk = sub.add_parser(
        'desk', help='行情终端（报价 + 看盘），UI 全在 JS/TS')
    desk.add_argument('--user', '--天勤账号', dest='user', default='',
                      help='天勤账号（快期）；不给则只连股票')
    desk.add_argument('--password', '--天勤密码', dest='password', default='',
                      help='天勤密码')
    desk.add_argument('--futu-host', default='127.0.0.1',
                      help='FutuOpenD 地址（默认 127.0.0.1，**不需要账号**）')
    desk.add_argument('--futu-port', type=int, default=11111,
                      help='FutuOpenD 端口（默认 11111）')
    desk.add_argument('--no-stocks', action='store_true',
                      help='不连股票（只期货）')
    desk.add_argument('--offline', action='store_true',
                      help='离线：直接打开本地图表（不连任何网关）')
    desk.add_argument('--browser', action='store_true', help='浏览器壳')
    desk.add_argument('--no-browser', dest='no_browser', action='store_true',
                      help='浏览器壳：**不自动打开系统浏览器**'
                           '（VS Code 扩展等自己托管页面时用）')
    desk.add_argument('--port', type=int, default=0,
                      help='浏览器壳端口（0=随机）')
    desk.add_argument('--theme', choices=(
        'graphite', 'dark', 'light', 'nord', 'solarized-light', 'system',
        'custom'),
        default=None,
        help='启动主题（不指定 → 沿用上次退出时保存的应用主题）')
    desk.add_argument('--check', action='store_true',
                      help='只检查连接与合约数量（不打开窗口，排查数据问题）')
    desk.add_argument('--json', action='store_true',
                      help='输出 JSON（--check 的体检报告 / 就绪信息，'
                           '方便脚本与 VS Code 扩展采集）')
    desk.add_argument('--quiet', action='store_true',
                      help='运行日志不再打印到终端（默认打印，方便排查 ✓）')
    desk.add_argument('--no-ui-log', dest='no_ui_log', action='store_true',
                      help='运行日志不推到界面（只在终端打印；界面卡时用 ✓）')
    desk.add_argument('--title', default='minibt桌面端')
    # ★ 研究端流水线命令（惰性导入：跑 desk / doctor / bench 时不加载 pandas ✓）
    if include_lab:
        from .lab.cli import add_parser as _add_lab_parser
        _add_lab_parser(sub)
    return parser


def build_desk(args, *, log=print) -> tuple[Any, bool, bool]:
    """按参数建好 :class:`~minibt.desk.app.Desk` → ``(desk, 期货?, 股票?)``

    只建连接，**不启动窗口**（方便测试 / 其他程序嵌入 ✓）。
    """
    from .desk.app import Desk

    # `--check --json` 要输出纯 JSON → 构造期就把终端日志关掉 ✓
    quiet_stdout = bool(getattr(args, 'quiet', False)
                        or getattr(args, 'json', False))
    desk = Desk(title=args.title,
                theme=getattr(args, 'theme', None),
                browser=args.browser,
                port=args.port, offline=bool(args.offline),
                allow_trading=True, log_to_stdout=not quiet_stdout)
    # 由 VS Code 扩展 / 自己的外壳托管页面时，别再弹系统浏览器 ✓
    desk.open_browser = not bool(getattr(args, 'no_browser', False))
    # ★ 每次重启把「使用实盘账户」重置为未勾选：自动登录只登录天勤行情 ✓
    try:
        from .desk import user_prefs as _boot_prefs
        _boot_prefs.reset_futures_real()
    except Exception:                                        # noqa: BLE001
        ...

    # ★ 运行日志默认**同时打印到终端**（界面卡住也能复制 ✓）
    desk.log_to_stdout = not bool(getattr(args, 'quiet', False))
    if quiet_stdout:                     # `--check --json` → 纯 JSON ✓
        desk.log_to_stdout = False
    desk.log_to_ui = not bool(getattr(args, 'no_ui_log', False))
    # 启动就打印「实际跑的代码在哪」——排查「改了代码没生效」最快 ✓
    for line in desk.code_info().splitlines():
        log(f'[minibt desk] {line}')
    if args.offline:
        log('[minibt desk] 离线演示模式（不连任何网关）')
        return desk, False, False

    futures_ok = False
    if args.user and args.password:
        try:
            from .utils import tq_auth
            desk.add_futures(tq_auth=tq_auth(args.user, args.password))
            futures_ok = True
            desk.home_on_boot = True      # 命令行带账号 → 启动显示首页 ✓
            log('[minibt desk] 期货已连接（快期模拟）')
        except KeyboardInterrupt:                                 # pragma: no cover
            raise
        except BaseException as error:                            # noqa: BLE001
            # ★ tqsdk 认证失败会 `sys.exit(1)`（SystemExit）——只管 Exception
            #   会让整个 desk 进程**直接退出**（用户实测：VS Code 里打不开 ✗）
            log(f'[minibt desk] 期货连接失败：{error!r}'
                '（密码错误 / 账号在别处登录 / tqsdk 网络 都会这样；'
                '仍会以离线模式打开，可在登录框重试 ✓）')
    else:
        # ★ 登录框里勾了「启动时自动登录」→ 用上次记住的账号自动连快期模拟
        #   （**仅** real=False；实盘必须每次手动登录 ✓）
        try:
            from .desk import user_prefs as _prefs
            _saved = _prefs.login().get('futures') or {}
        except Exception:                                    # noqa: BLE001
            _saved = {}
        # ★ 自动登录只登录天勤行情（快期模拟），永远不自动登录实盘；
        #   实盘勾选已在启动前重置为未勾选 ✓
        if (_saved.get('auto_login')
                and _saved.get('username') and _saved.get('password')):
            try:
                from .utils import tq_auth
                desk.add_futures(tq_auth=tq_auth(
                    str(_saved['username']), str(_saved['password'])))
                futures_ok = True
                desk.home_on_boot = True
                log('[minibt desk] 天勤行情自动登录已连接（快期模拟；实盘需手动登录）')
            except KeyboardInterrupt:                        # pragma: no cover
                raise
            except BaseException as error:                    # noqa: BLE001
                log(f'[minibt desk] 天勤自动登录失败：{error!r}'
                    '（仍可用登录框重试）')
        else:
            log('[minibt desk] 未提供天勤账号 / 未开启自动登录 → 跳过期货')

    stocks_ok = False
    if not args.no_stocks:
        try:
            # ★ 启动自动连**富途模拟交易**：市场/环境沿用上次股票登录选择
            #   （默认 CN；以前写死 HK → 只连上行情、交易账户却要重登 ✗）
            try:
                from .desk import user_prefs as _prefs
                _saved = _prefs.login().get('stocks') or {}
            except Exception:                                # noqa: BLE001
                _saved = {}
            desk.add_stocks(
                host=args.futu_host, port=args.futu_port,
                trd_env=str(_saved.get('trd_env') or 'SIMULATE'),
                trd_market=str(_saved.get('trd_market') or 'CN'))
            stocks_ok = True
            log(f'[minibt desk] 股票已连接（FutuOpenD '
                f'{args.futu_host}:{args.futu_port}）')
        except KeyboardInterrupt:                                 # pragma: no cover
            raise
        except BaseException as error:                            # noqa: BLE001
            log(f'[minibt desk] 股票连接失败（FutuOpenD 没开？）：{error!r}')
    else:
        log('[minibt desk] --no-stocks → 跳过股票')

    if not futures_ok and not stocks_ok:
        # ★ 无服务（天勤没账号 + FutuOpenD 没开）不退出：前端会打开
        #   「本地图表」作为离线首页；不要塞 offline_rows 假数据 ✓
        desk.offline = False
        desk.no_service = True
        log('[minibt desk] 未连接行情源 → 离线模式（本地图表）')
    return desk, futures_ok, stocks_ok


def check(desk, log=print, as_json: bool = False) -> int:
    """打印行情连通性 + 每个类型/交易所的合约数量（`--check` ✓）

    Args:
        as_json: ``True`` → 直接输出 JSON（`--check --json`，给脚本用 ✓）

    Returns:
        0 = 至少有一路有数据；2 = 全都没有
    """
    from .desk import symbols as _symbols

    if as_json:
        # ★ `--check --json` 的 stdout 必须是**纯 JSON**（脚本直接解析 ✓）
        log = lambda *_args, **_kwargs: None                     # noqa: E731
        # ★ 2026-12-26：别处的提示（`[desk] Yahoo 拒绝请求…` 之类）默认 print 到
        #   stdout → 会把 JSON 搅坏（`--check --json` 直接解析失败 ✗）→
        #   收集期间 stdout 全指向 stderr，最后再把 JSON 写到真正的 stdout ✓
        real_stdout = sys.stdout
        sys.stdout = sys.stderr

    report = {'minibt': None, 'futures': None, 'stocks': None,
              'total': 0, 'indicators': None}
    try:
        import minibt as _pkg
        path = getattr(_pkg, '__file__', None) or '?'
        report['minibt'] = {'path': path,
                            'version': str(getattr(_pkg, '__version__', '?'))}
        log(f'[minibt] {path}（v{report["minibt"]["version"]}）')
    except Exception as error:                                   # noqa: BLE001
        log(f'[minibt] 导入失败 {error!r}')
    total = 0
    # 指标模块自检（安装不完整时这里直接告诉用户怎么修 ✓）
    try:
        from .desk import indicator_catalog as _cat
        ind = _cat.diagnose()
        report['indicators'] = ind
        if ind['ok']:
            log(f"[指标] 就绪　{len(ind['files'])} 个模块（{ind['root']}）")
        else:
            log('[指标] [!] 缺少：' + ', '.join(ind['missing']))
            log('[指标] 修复：cd <repo>/minibt && python -m pip install -e .')
    except Exception as error:                                   # noqa: BLE001
        log(f'[指标] 自检失败 {error!r}')
    if getattr(desk, 'futures', None) is not None:
        feed = desk.futures
        log('[期货] 已连接')
        for kind, label in (('FUT', '期货'), ('CONT', '主连')):
            for exchange, name in _symbols.DEFAULT_EXCHANGES.get(kind, []):
                try:
                    rows = feed.contracts(kind, exchange)
                except Exception as error:                       # noqa: BLE001
                    log(f'  {label}/{name}: 失败 {error!r}')
                    continue
                total += len(rows)
                head = rows[0] if rows else '-'
                report['futures'] = report['futures'] or {'markets': []}
                report['futures']['markets'].append(
                    {'kind': kind, 'market': exchange, 'name': name,
                     'count': len(rows), 'example': head if rows else ''})
                log(f'  {label}/{name}: {len(rows)} 个（例：{head}）')
    else:
        log('[期货] 未连接')

    if getattr(desk, 'stocks', None) is not None:
        from .desk import stocks as _stocks
        api = getattr(desk.stocks, 'api', None)
        report['stocks'] = {'info': _stocks.connection_info(api),
                            'markets': []}
        log(f'[股票] 已连接　{_stocks.connection_info(api)}')
        for market in ('SSE', 'SZSE', 'HK', 'US'):
            try:
                info = _stocks.probe(api, market)
            except Exception as error:                           # noqa: BLE001
                log(f'  {market}: 失败 {error!r}')
                continue
            total += info['count']
            report['stocks']['markets'].append(info)
            line = f"  {market}: {info['count']} 个"
            if info['example']:
                line += f"（例：{info['example']}）"
            if info['error']:
                line += f"　[!] {info['error']}"
            log(line)
        if getattr(_stocks, 'last_error', ''):
            log(f'  [!] 最近一次失败原因：{_stocks.last_error}')
            log('  （A 股基础信息需要富途「行情权限/额度」；'
                '打开 FutuOpenD 后用它的行情权限页确认）')
    else:
        log('[股票] 未连接')

    # ★ 全球行情（Yahoo）+ 付费深度源 + 日历 / 币种 自检 ✓
    #   `--check` 时真探一次 Yahoo（离线 / 无服务时只读状态，不联网）
    try:
        from .desk import selfcheck as _selfcheck
        probe = not (getattr(desk, 'offline', False)
                     or getattr(desk, 'no_service', False))
        report['sources'] = _selfcheck.run(desk, probe=probe)
        for line in _selfcheck.text(report['sources']):
            log(line)
    except Exception as error:                                   # noqa: BLE001
        report['sources'] = {'error': repr(error)}
        log(f'[全球] 自检失败 {error!r}')

    # 策略实验室端点（M2）：只列清单，**不跑任何计算** ✓
    try:
        endpoints = desk.lab_endpoints()
        report['lab'] = {'count': len(endpoints), 'endpoints': endpoints}
        log(f"[策略实验室] {len(endpoints)} 个端点："
            + ', '.join(str(item['cmd']) for item in endpoints))
    except Exception as error:                                   # noqa: BLE001
        report['lab'] = {'error': repr(error)}
        log(f'[策略实验室] 自检失败 {error!r}')

    report['total'] = total
    report['ok'] = bool(total)
    if as_json:
        import json as _json
        sys.stdout = real_stdout
        print(_json.dumps(report, ensure_ascii=False, indent=2))
    else:
        log(f'\n[结论] 合约总数 = {total}'
            + ('（有数据 [OK]）' if total else '（没有数据 [X] 检查网关/账号/权限）'))
    return 0 if total else 2


def main(argv: Optional[list[str]] = None) -> int:  # noqa
    # ★ Windows 控制台默认 GBK：帮助文案里有 `✓` → 打印时
    #   `UnicodeEncodeError: 'gbk' codec can't encode` 直接 traceback ✗
    #   这里把标准输出切成 UTF-8（改不动就算了，不影响功能 ✓）
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:                                        # noqa
            pass
    argv = list(sys.argv[1:] if argv is None else argv)
    # ★ 友好兜底：`minibt --check`（漏了 `desk`）也当成 `minibt desk --check` ✓
    if argv and argv[0].startswith('-') and argv[0] not in ('-h', '--help'):  # noqa
        if any(item in ('--check', '--json') or item.startswith('--user')  # noqa
               or item.startswith('--天勤') or item in ('--browser', '--offline')
               for item in argv):
            argv = ['desk'] + argv
    # 轻量命令不导入 `minibt.lab.cli`（它会连带 import pandas 0.6s）✓
    fast_command = bool(argv) and (
        argv[0] in ('desk', 'doctor', 'bench', 'plugins', 'repro')
        or '--version' in argv)
    parser = build_parser(include_lab=not fast_command)
    args = parser.parse_args(argv)
    if args.command == 'doctor':
        from .doctor import run as run_doctor
        return run_doctor(as_json=bool(getattr(args, 'json', False)))
    if args.command == 'bench':
        from .bench import run_cli as run_bench
        return run_bench(argv[1:])
    if args.command == 'repro':
        import json as _json
        from .experiment import (load_repro_manifest,
                                 verify_repro_manifest_payload)
        manifest = load_repro_manifest(args.manifest)
        if args.action == 'show':
            summary = {
                key: manifest.get(key)
                for key in ('strategy', 'bars', 'params',
                            'data_fingerprint', 'result_fingerprint',
                            'lookahead', 'data_meta', 'metrics')
                if key in manifest
            }
            if getattr(args, 'json', False):
                print(_json.dumps(summary, ensure_ascii=False, indent=2))
            else:
                print(f"strategy: {summary.get('strategy', '')}")
                print(f"bars: {summary.get('bars', 0)}")
                print(f"result_fingerprint: "
                      f"{summary.get('result_fingerprint', '')}")
                if summary.get('lookahead'):
                    print(f"lookahead: "
                          f"{summary['lookahead'].get('status', '')}")
                if summary.get('data_meta'):
                    print(f"data_meta: {len(summary['data_meta'])} fields")
            return 0
        if not args.result:
            print('verify 需要提供结果 JSON 路径', file=sys.stderr)
            return 2
        result_payload = _json.loads(
            open(args.result, encoding='utf-8').read())
        check_result = verify_repro_manifest_payload(manifest, result_payload)
        if getattr(args, 'json', False):
            print(_json.dumps(check_result, ensure_ascii=False, indent=2))
        elif check_result['ok']:
            print('repro OK')
        else:
            print('repro mismatch: ' + ', '.join(check_result['mismatches']))
        return 0 if check_result['ok'] else 1
    if args.command == 'plugins':
        import json as _json
        from .plugins import get_default_registry, register_builtin_plugins
        reg = get_default_registry()
        register_builtin_plugins(reg)
        if getattr(args, 'discover', False):
            reg.discover_entry_points()
        certify_id = getattr(args, 'certify', None)
        uncertify_id = getattr(args, 'uncertify', None)
        if certify_id or uncertify_id:
            pid = str(certify_id or uncertify_id)
            ok = reg.set_certified(
                pid, bool(certify_id),
                note=str(getattr(args, 'note', '') or ''))
            payload = {'ok': bool(ok), 'plugin': reg.plugin_info(pid)}
            if getattr(args, 'json', False):
                print(_json.dumps(payload, ensure_ascii=False, indent=2))
            elif ok:
                print(('certified: ' if certify_id else 'uncertified: ') + pid)
            else:
                print(f'plugin not found: {pid}', file=sys.stderr)
            return 0 if ok else 1
        if getattr(args, 'ui_payload', False):
            from .desk.plugin_service import PluginService
            svc = PluginService(reg).ensure_builtin()
            payload = {
                'type': 'plugin_manager',
                'summary': svc.summary(),
                'items': svc.list_plugins(include_disabled=True),
                'index': svc.index(),
                'markdown': svc.markdown(),
            }
            print(_json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
        validate_path = getattr(args, 'validate_index', None)
        if validate_path:
            from .plugins import validate_plugin_index
            payload = _json.loads(Path(validate_path).read_text(
                encoding='utf-8'))
            result = validate_plugin_index(payload)
            if getattr(args, 'json', False):
                print(_json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print('plugin index OK' if result['ok']
                      else 'plugin index INVALID: ' + '; '.join(result['errors']))
            return 0 if result['ok'] else 1
        if getattr(args, 'markdown', False):
            from .desk.plugin_service import PluginService
            print(PluginService(reg).markdown(), end='')
            return 0
        if getattr(args, 'summary', False):
            from .desk.plugin_service import PluginService
            summary = PluginService(reg).summary()
            if getattr(args, 'json', False):
                print(_json.dumps(summary, ensure_ascii=False, indent=2))
            else:
                print(' '.join(f'{key}={value}'
                               for key, value in summary.items()))
            return 0
        plugins_id = getattr(args, 'id', None)
        if plugins_id:
            info = reg.plugin_info(str(plugins_id))
            rows = [info] if info else []
        else:
            rows = reg.available(type=getattr(args, 'type', None))
            if not getattr(args, 'all_plugins', False):
                rows = [row for row in rows if row.get('enabled')]
        export_path = getattr(args, 'export_index', None)
        if export_path:
            written = reg.export_index(export_path)
            if getattr(args, 'json', False):
                print(_json.dumps({'exported': written,
                                   'count': len(rows)},
                                  ensure_ascii=False, indent=2))
            else:
                print(f'plugin index written: {written} ({len(rows)})')
            return 0
        if getattr(args, 'json', False):
            payload = {'plugins': rows, 'count': len(rows),
                       'discovery_errors': reg.discovery_errors}
            print(_json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f'plugins: {len(rows)}')
            for row in rows:
                state = 'on' if row.get('enabled') else 'off'
                print(f"  [{state}] {row.get('id')} ({row.get('type')}) "
                      f"v{row.get('version')} api={row.get('api_version')}")
            for error in reg.discovery_errors:
                print(f"  ! {error.get('name')}: {error.get('error')}")
        return 0
    if args.command == 'lab':
        from .lab.cli import run as run_lab
        return run_lab(args)
    if args.command != 'desk':
        parser.print_help()
        return 0
    apply_env_defaults(args, argv=argv)   # 环境变量兜底（命令行优先 ✓）

    # ★ `--json`（配合 `--check`）时 stdout 必须是纯 JSON：连 build_desk 的
    #   `[minibt desk] ...` 日志也要一起关掉（脚本直接 json.loads ✓）
    quiet = bool(getattr(args, 'json', False))
    log = (lambda *_args, **_kwargs: None) if quiet else print   # noqa: E731
    desk, futures_ok, stocks_ok = build_desk(args, log=log)
    if getattr(args, 'check', False):
        return check(desk, as_json=quiet)
    if not futures_ok and stocks_ok:
        log('[minibt desk] 只有股票行情（期货页无数据）')
    if futures_ok and not stocks_ok:
        log('[minibt desk] 只有期货行情（股票页无数据）')
    try:
        desk.run(as_json=bool(getattr(args, 'json', False)))
    finally:
        close = getattr(desk, 'close', None)
        if callable(close):
            close()               # 再兜一次（幂等）：别留 tqsdk pending 任务 ✓
    return 0


if __name__ == '__main__':                                    # pragma: no cover
    sys.exit(main())
