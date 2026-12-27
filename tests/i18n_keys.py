"""i18n 文案断言辅助：页面里是 `t('中文 key')`，断言时统一匹配。"""
from __future__ import annotations


def t(text: str, form: str = 'auto') -> str:
    """返回用于源码字符串断言的片段（默认匹配 `t('...')` 调用）。"""
    escaped = str(text).replace("\\", "\\\\").replace("'", "\\'")
    if form == 'key':
        return f"t('{escaped}'"
    if form == 'template':
        return f"t('{escaped}',"
    return f"t('{escaped}'"
