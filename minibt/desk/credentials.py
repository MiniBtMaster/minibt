"""凭据存储：优先用系统钥匙串（keyring），拿不到就退回原行为。

* Windows：凭据管理器（Credential Locker）
* macOS：Keychain
* Linux：SecretService / KWallet（没装后端时 `keyring` 会抛错 → 视为不可用）

开关：``MINIBT_DESK_NO_KEYRING=1`` 强制关闭（测试 / 无桌面环境 ✓）
安装：``pip install "minibt[secure]"``（不装也能用，只是密码仍存本地文件）
"""
from __future__ import annotations

import os

SERVICE = 'minibt-desk'


def _keyring():
    """惰性 import（没装 keyring 不影响 desk 启动 ✓）"""
    import keyring
    return keyring


def available() -> bool:
    if str(os.environ.get('MINIBT_DESK_NO_KEYRING') or '').strip() in (
            '1', 'true', 'yes', 'on'):
        return False
    try:
        module = _keyring()
        backend = module.get_keyring()
    except Exception:                                        # noqa: BLE001
        return False
    if backend is None:
        return False
    # 有些环境装的是 fail.Keyring（无可用后端）→ 名字里带 fail 就跳过 ✓
    return 'fail' not in type(backend).__module__.lower()


def _account(kind: str, account: str = '') -> str:
    text = str(account or '').strip() or 'default'
    kind_text = str(kind or 'login').strip() or 'login'
    return kind_text + ':' + text


def store(kind: str, account: str, password: str) -> bool:
    if not password:
        return False
    try:
        _keyring().set_password(SERVICE, _account(kind, account),
                                str(password))
        return True
    except Exception:                                        # noqa: BLE001
        return False


def load(kind: str, account: str = '') -> str:
    try:
        value = _keyring().get_password(SERVICE, _account(kind, account))
    except Exception:                                        # noqa: BLE001
        return ''
    return str(value or '')


def delete(kind: str, account: str = '') -> bool:
    try:
        _keyring().delete_password(SERVICE, _account(kind, account))
        return True
    except Exception:                                        # noqa: BLE001
        return False
