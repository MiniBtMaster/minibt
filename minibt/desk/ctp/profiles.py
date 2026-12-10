"""CTPAPI 兼容柜台的「类型预设」（标准 CTP / 中泰 XTP / openctp TTS …）。

openctp 的「XTP 柜台 CTPAPI」方案：**同一套 CTPAPI 代码**，只替换
``thosttraderapi_se.dll`` / ``thostmduserapi_se.dll`` 两个动态库，就能连到
XTP 柜台（股票 / 债券 / 融资融券 / 股票期权）。

所以 desk 这边不需要另写一套 XTP 客户端，只要：

1. 装 ``openctp-ctp``（版本要和替换的 DLL 一致）；
2. 用 :mod:`minibt.desk.ctp.xtp` 把 XTP 的两个动态库装进包目录（自动备份）；
3. 登录框选「柜台类型 = XTP（openctp 兼容）」，前置地址自动填好 ✓

来源：http://www.openctp.cn/XTP-CTPAPI.html
"""
from __future__ import annotations

from typing import Any

#: 柜台预设
#:
#: * ``md_front`` / ``trade_front``：登录框默认值（用户仍可改）
#: * ``broker_required``：CTP 标准必填；XTP 仿真写「无」
#: * ``auth_required``：是否需要 AppID / 授权码
#: * ``official``：官方入口（账号 / 文档）
PROFILES: dict[str, dict[str, Any]] = {
    'ctp': {
        'key': 'ctp',
        'label': 'CTP（标准期货柜台）',
        'md_front': '',
        'trade_front': '',
        'broker_required': True,
        'auth_required': False,
        'simulated': False,
        'note': 'SimNow / 期货公司柜台；行情 + 交易都走标准 CTP。',
        'official': 'https://www.simnow.com.cn/',
    },
    'xtp': {
        'key': 'xtp',
        'label': 'XTP（中泰证券 · openctp CTPAPI 兼容）',
        # 来源：openctp XTP-CTPAPI 页面「XTP 柜台模拟环境」
        'md_front': 'tcp://122.112.252.150:3002',
        'trade_front': 'tcp://122.112.139.0:6104',
        'broker_required': False,
        'auth_required': False,
        'simulated': True,
        'note': ('需要先替换 openctp 的 XTP 动态库（本仓库 xtp 助手可一键安装）；'
                 '仿真账号到 xtp.zts.com.cn 注册。BrokerID / AppID / AuthCode 留空。'),
        'official': 'https://xtp.zts.com.cn/',
    },
}

#: XTP-CTPAPI 动态库对应的 openctp-ctp 版本（版本号必须一致 ✓）
XTP_DLL_VERSIONS = ('6.3.15', '6.3.19_P1', '6.5.1', '6.6.1_P1', '6.6.7',
                    '6.6.9', '6.7.0', '6.7.1', '6.7.2')

#: 推荐版本（最新一版）
XTP_DEFAULT_VERSION = '6.6.9'  # 6.7.x 的 XTP 包目前下载 404

#: 下载地址前缀
XTP_DOWNLOAD = 'http://www.openctp.cn/download/CTPAPI/XTP/xtp_{version}.zip'


def profile(name: str = '') -> dict[str, Any]:
    """按名字取预设（未知 / 空 → 标准 CTP ✓）"""
    return dict(PROFILES.get(str(name or '').strip().lower())
                or PROFILES['ctp'])


def names() -> list[str]:
    return list(PROFILES)


def apply_defaults(payload: dict[str, Any]) -> dict[str, Any]:
    """把预设里**空着的**前置地址补上（用户填了就不覆盖 ✓）"""
    data = dict(payload or {})
    entry = profile(data.get('profile'))
    data['profile'] = entry['key']
    if not str(data.get('front') or '').strip():
        data['front'] = entry['md_front']
    if not str(data.get('trade_front') or '').strip():
        data['trade_front'] = entry['trade_front']
    return data


def requires_broker(name: str = '') -> bool:
    return bool(profile(name)['broker_required'])
