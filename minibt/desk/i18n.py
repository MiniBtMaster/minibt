"""后端界面消息本地化辅助（Phase 9）✓

桌面端语言由前端设置决定（中文 / 英文），后端不直接翻译，只负责把**中文源模板**
与参数一并下发，供前端统一渲染：

    patch = patch_toast(t('已保存布局：{name}', name=name), 'success')

下发协议字段：
  - ``text``     中文渲染结果（中文界面直接显示，兼容旧客户端）
  - ``i18nKey``  中文源模板（占位符统一为 ``{v1}`` / ``{v2}``，与前端词典一致）
  - ``params``   占位符 → 字符串值的映射（前端翻译后再替换，确保参数里的合约名 /
                 路径等用户数据不会被误翻）

未使用 :func:`t` 的旧调用保持原样（``text`` 为字符串时不附加额外字段），
前端仍可通过 ``translateUiText`` 按模板兜底翻译；关键流程逐步改为结构化消息。
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

_PLACEHOLDER = re.compile(r'\{(\w+)\}')
_POSITIONAL = re.compile(r'^v\d+$')


@dataclass(frozen=True)
class LocalizedText:
    """带结构化模板信息的中文界面消息（``str()`` 得到中文渲染结果）。"""

    template: str
    params: dict[str, str] = field(default_factory=dict)
    text: str = ''

    def __str__(self) -> str:
        return self.text

    def __bool__(self) -> bool:
        return bool(self.text)

    def __len__(self) -> int:
        return len(self.text)


def t(template: str, /, **params: Any) -> LocalizedText:
    """构造结构化界面消息：``t('已保存布局：{name}', name=name)``。

    - 命名占位符按首次出现顺序归一为 ``{v1}`` / ``{v2}`` …（与前端词典一致）；
    - 模板里已写成 ``{v1}`` 的位置占位符原样保留，可直接传 ``v1=...``；
    - ``text`` 用实际参数渲染，中文界面与旧客户端无需任何改动。
    """
    raw = str(template)
    ordered: list[str] = []
    for match in _PLACEHOLDER.finditer(raw):
        name = match.group(1)
        if _POSITIONAL.match(name):
            continue
        if name not in ordered:
            ordered.append(name)

    used = {m.group(1) for m in _PLACEHOLDER.finditer(raw)}
    key = raw
    wire: dict[str, str] = {}
    next_index = 1
    for name in ordered:
        while f'v{next_index}' in used:
            next_index += 1
        slot = f'v{next_index}'
        used.add(slot)
        key = key.replace('{' + name + '}', '{' + slot + '}')
        value = params.get(name, '')
        wire[slot] = '' if value is None else str(value)
        next_index += 1

    # 模板里本来就写 {vN} 的参数直接透传（例如 t('…{v1}', v1=x)）
    for name in sorted(used):
        if name in wire:
            continue
        if _POSITIONAL.match(name) and name in params:
            value = params.get(name)
            wire[name] = '' if value is None else str(value)

    text = raw
    for name in ordered:
        value = params.get(name, '')
        text = text.replace('{' + name + '}', '' if value is None else str(value))
    for name in used:
        if _POSITIONAL.match(name) and name in params:
            value = params.get(name)
            text = text.replace('{' + name + '}', '' if value is None else str(value))

    return LocalizedText(template=key, params=wire, text=text)


def message_fields(
    value: Any,
    i18n_key: str = '',
    params: dict[str, Any] | None = None,
) -> tuple[str, str, dict[str, str]]:
    """把字符串 / LocalizedText / 可选 key+params 拆成 ``(text, i18nKey, params)``。"""
    if isinstance(value, LocalizedText):
        text, key, prm = value.text, value.template, dict(value.params)
    else:
        text = '' if value is None else str(value)
        key = str(i18n_key or '')
        prm = {}
        for name, item in (params or {}).items():
            if item is None:
                continue
            prm[str(name)] = str(item)
        if key and prm:
            # 允许直接传带命名占位符的 key（与 t 同形）
            key = _normalize_key(key, prm)
    return text, key, prm


def _normalize_key(key: str, params: dict[str, str]) -> str:
    ordered: list[str] = []
    for match in _PLACEHOLDER.finditer(key):
        name = match.group(1)
        if not _POSITIONAL.match(name) and name not in ordered:
            ordered.append(name)
    if not ordered:
        return key
    used = {m.group(1) for m in _PLACEHOLDER.finditer(key)}
    out = key
    nxt = 1
    for name in ordered:
        while f'v{nxt}' in used:
            nxt += 1
        slot = f'v{nxt}'
        used.add(slot)
        out = out.replace('{' + name + '}', '{' + slot + '}')
        if name in params:
            params[slot] = str(params[name])
        nxt += 1
    return out


def apply_fields(
    patch: dict[str, Any],
    field_name: str = 'text',
    *,
    value: Any = None,
    i18n_key: str = '',
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """把消息字段写入 patch：提供结构化信息时才附加 ``i18nKey`` / ``params``。"""
    text, key, prm = message_fields(value, i18n_key, params)
    patch[field_name] = text
    if key:
        patch['i18nKey'] = key
    if prm:
        patch['params'] = prm
    return patch