# coding: utf-8          # noqa: UP009
"""desk 内置 AI 助手（v1.3.7-4）：**不依赖 Node / npm** 的会话 + 对话。

* desk : Python + Qt WebEngine，**自己实现会话 + 对话**零新增依赖 ✓；
* 走**任意 OpenAI 兼容接口**（官方 / DeepSeek / 通义 / Ollama / LM Studio /
  vLLM…），只要 `POST {base_url}/chat/completions` 能用就行。

能力：

| 能力 | 说明 |
| --- | --- |
| 会话列表 | `~/.minibt/ai/sessions/*.json`，标题 / 时间 / 条数 / 首行摘要 |
| 多开会话 | 前端标签页，一个会话一个标签（可关） |
| 流式输出 | `stream: true` 的 SSE 逐块转成 `ai_delta` 补丁 |
| 工具调用 | `read_file` / `list_dir` / `grep` / `write_file` / `run_command` |
| 沙箱 | 所有文件操作限制在会话的 `cwd`（工作区）内；写文件 ≤ 200 KB |
| 上下文 | 当前文件 / 选中代码 / 运行日志尾 / 回测结果，一键塞进对话 |
"""
from __future__ import annotations

import json
import os
import sys
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

from . import agent_follow as _agent_follow

#: 会话存放目录（`~/.minibt/ai/sessions/`）
#: AI 目录（会话 / 审计等）；`MINIBT_AI_DIR` 可覆盖 ——
#: **测试必须覆盖**，否则 pytest 会把「定时: ai1 1 条」这类假会话写进用户真实目录 ✗
AI_DIR = (os.environ.get('MINIBT_AI_DIR')
          or os.path.join(os.path.expanduser('~'), '.minibt', 'ai'))
SESSIONS_DIR = os.path.join(AI_DIR, 'sessions')


#: 工具执行限制
MAX_FILE_BYTES = 200_000
MAX_READ_BYTES = 60_000
MAX_TOOL_OUTPUT = 8_000
#: 工作区快照要跳过的重型 / 无关目录（对比「命令改了哪些文件」用 ✓）
WS_SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.venv', 'venv',
                'dist', 'build', '.mypy_cache', '.pytest_cache', '.idea',
                '.vscode', '.ruff_cache', '.ipynb_checkpoints', 'site'}
#: 快照只看这些后缀（源码 / 配置 / 文档 ✓）
WS_TEXT_EXTS = {'.py', '.pyi', '.ts', '.tsx', '.js', '.mjs', '.json', '.md',
                '.css', '.html', '.yml', '.yaml', '.txt', '.toml', '.cfg',
                '.ini', '.bat', '.ps1', '.sh', '.sql'}
#: 单个文件多大就不看（二进制 / 数据文件 ✓）
WS_MAX_BYTES = 512 * 1024
#: 本轮「命令改的文件」最多补多少条（多了只按修改时间最近的留 ✓）
WS_MAX_CHANGES = 40

def _ws_skip_abs_dirs() -> set:
    """工作区快照要**整体跳过**的绝对路径（内部状态目录 ✓）

    检查点 / 会话 / PI 用量 / 工具输出 / 压缩检查点这些内部状态目录，
    测试或多实例隔离时可能被放进工作区里 → 不跳过的话「N 个文件已更改」
    卡片里会多出内部 json / txt ✗
    """
    out: set = set()
    try:
        from . import checkpoints as _checkpoints
        folder = str(_checkpoints.checkpoint_dir() or '')
        if folder:
            out.add(os.path.normcase(os.path.abspath(folder)))
    except Exception:                                            # noqa: BLE001
        ...
    for folder in (AI_DIR, SESSIONS_DIR):
        try:
            if folder:
                out.add(os.path.normcase(os.path.abspath(folder)))
        except Exception:                                        # noqa: BLE001
            ...
    try:
        from . import pi_context as _pi_context
        for folder in (_pi_context.outputs_root(),
                       _pi_context.compressions_root()):
            if folder:
                out.add(os.path.normcase(os.path.abspath(folder)))
    except Exception:                                            # noqa: BLE001
        ...
    return out


def _ws_skip_abs_files() -> set:
    """工作区快照要跳过的单个内部状态文件（如 PI 用量账本）✓"""
    out: set = set()
    try:
        from . import pi_usage as _usage
        out.add(os.path.normcase(os.path.abspath(_usage.usage_file())))
    except Exception:                                            # noqa: BLE001
        ...
    return out


#: 工具参数发给前端事件的上限（write_file / edit 可能带整份大文件）✓
TOOL_EVENT_ARGS_LIMIT = 12000
#: 工具结果发给前端显示的字符上限（和界面 fold 显示的 20 万字对齐）✓
TOOL_EVENT_TEXT_LIMIT = 200000


def compact_tool_args(args: Any, limit: int = TOOL_EVENT_ARGS_LIMIT) -> Any:
    """压缩工具参数后再推事件（避免整份文件内容进入前端 DOM / 内存）✓"""
    def shrink(value: Any, depth: int = 0) -> Any:
        if isinstance(value, str):
            return value if len(value) <= 2000 else value[:2000] + '…'
        if isinstance(value, dict):
            if depth > 3:
                return '…'
            return {str(k): shrink(v, depth + 1)
                    for k, v in list(value.items())[:40]}
        if isinstance(value, (list, tuple)):
            if depth > 3:
                return '…'
            return [shrink(item, depth + 1) for item in list(value)[:40]]
        return value

    compact = shrink(args)
    try:
        text = json.dumps(compact, ensure_ascii=False, default=str)
    except Exception:                                        # noqa: BLE001
        return str(compact)[:limit]
    if len(text) <= limit:
        return compact
    return {'preview': text[:limit] + '…'}


#: 工具输出「无限制」的取值（模型对话框「高级 → 工具输出」选它 ✓）
#: `0` / 负数 / None → 不截断（用户 2026-11 要求：8000 字符对长输出不够用）
UNLIMITED_TOOL_OUTPUT = 0


def tool_output_limit(value: Any) -> int:
    """把「工具输出」配置归一成上限（**0 = 无限制，且默认无限制**）✓

    `None` / 空 / 非法 → 0（无限制）；`0` / 负数 → 0；正数 → 该上限。
    """
    if value is None or value == '':
        return UNLIMITED_TOOL_OUTPUT
    try:
        number = int(value)
    except (TypeError, ValueError):
        return UNLIMITED_TOOL_OUTPUT
    return 0 if number <= 0 else number
MAX_TURNS = 12
#: ★ 工具轮数「无限制」的取值（0 = 不限制；用户 2026-11 要求 ✓）
#:   以前默认 12 轮，长任务（读几十个文件 / 改多处代码）跑到一半就被截断 ✗
UNLIMITED_TURNS = 0
#: 「无限制」时的**安全阀**：只在真死循环时兜底，正常任务永远碰不到 ✓
TURN_HARD_CAP = 100000
#: 下拉里能选的最大轮数（再大就按无限制算，别把用户挡在外面 ✓）
MAX_TURNS_LIMIT = 200
COMMAND_TIMEOUT = 25.0

#: `grep` / 扫描时跳过的目录（缓存 / 依赖 / 构建产物 ✓）
SKIP_DIRS = {'.git', '__pycache__', 'node_modules', 'dist', 'build',
             '.venv', 'venv', '.mypy_cache', '.pytest_cache', 'site',
             '.ipynb_checkpoints', '.idea', '.vscode', '_bundle_current'}

#: 默认值（都能在「设置 → AI 助手」里改 ✓）
DEFAULT_BASE = 'https://api.openai.com/v1'
DEFAULT_MODEL = 'gpt-4o-mini'

#: 工具定义（OpenAI function calling schema ✓）
TOOLS: list[dict[str, Any]] = [
    {
        'type': 'function',
        'function': {
            'name': 'list_dir',
            'description': '列出工作区某个目录下的文件（默认根目录）',
            'parameters': {
                'type': 'object',
                'properties': {'path': {'type': 'string',
                                        'description': '相对工作区的目录，空=根'}},
            },
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'read_file',
            'description': ('读取工作区内的文本文件（最多 60KB）；'
                            '读取 PNG/JPG/图片文件时会作为图片附件发给模型'),
            'parameters': {
                'type': 'object',
                'properties': {'path': {'type': 'string'}},
                'required': ['path'],
            },
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'grep',
            'description': '在工作区里按正则搜索（返回 文件:行:内容）',
            'parameters': {
                'type': 'object',
                'properties': {
                    'pattern': {'type': 'string'},
                    'path': {'type': 'string',
                             'description': '相对目录，空=根'},
                },
                'required': ['pattern'],
            },
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'write_file',
            'description': '覆盖写入工作区内的文本文件（新建或整体替换）',
            'parameters': {
                'type': 'object',
                'properties': {
                    'path': {'type': 'string'},
                    'content': {'type': 'string'},
                },
                'required': ['path', 'content'],
            },
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'run_command',
            'description': '在工作区执行 shell 命令（最长 25 秒，返回输出）',
            'parameters': {
                'type': 'object',
                'properties': {
                    'command': {'type': 'string'},
                    'timeout': {'type': 'number'},
                },
                'required': ['command'],
            },
        },
    },
]

# ★ 「操控 desk」工具（v1.3.7-24）：desk_status / desk_switch_symbol /
#   desk_add_indicator / desk_set_layout … 见 `tools.py` ✓
try:
    from . import tools as _desk_tools
    TOOLS = TOOLS + list(_desk_tools.SPECS)
except Exception:                                             # noqa: BLE001
    _desk_tools = None


def external_tools(force: bool = False) -> list[dict[str, Any]]:
    """外部 MCP server 的工具（`mcp__<server>__<tool>`，懒加载 ✓）

    配置在 `~/.minibt/ai/mcp.json`；起不来的 server 自动跳过。
    """
    try:
        from . import mcp_client                              # noqa: I001
        from . import user_prefs
        if user_prefs.settings().get('ai_mcp_tools') is False:
            return []
        return mcp_client.specs(force)
    except Exception:                                         # noqa: BLE001
        return []


def all_tools(force: bool = False) -> list[dict[str, Any]]:
    """内置 + desk + 外部 MCP 的完整工具表 ✓"""
    return list(TOOLS) + external_tools(force)


#: 模型价格（美元 / 1M tokens；只作**估算**，可在设置里覆盖 ✓）
MODEL_PRICES: dict[str, dict[str, float]] = {
    'gpt-4o-mini': {'in': 0.15, 'out': 0.60},
    'gpt-4o': {'in': 2.50, 'out': 10.00},
    'gpt-4.1-mini': {'in': 0.40, 'out': 1.60},
    'deepseek-chat': {'in': 0.27, 'out': 1.10},
    'deepseek-reasoner': {'in': 0.55, 'out': 2.19},
    'qwen2.5-coder:7b': {'in': 0.0, 'out': 0.0},
    'qwen-plus': {'in': 0.40, 'out': 1.20},
}

#: 常见模型的上下文窗口（tokens）；设置里可覆盖 ✓
MODEL_WINDOWS: dict[str, int] = {
    'gpt-4o-mini': 128000,
    'gpt-4o': 128000,
    'gpt-4.1-mini': 1047576,
    # ★ 用户 2026-12-25：deepseek-flash 真实窗口是 **1M**（DeepSeek 自己的
    #   `GET /models` 里 `context_window: 1048576`），表里写 128k → 右上角
    #   一直显示「94%（120k/128k）」，和 pi CLI 的 `30.8%/1.0M (auto)` 对不上 ✗
    'deepseek-flash': 1048576,
    'deepseek-v4-pro': 1048576,
    'deepseek-v4': 1048576,
    'deepseek-chat': 128000,
    'deepseek-reasoner': 128000,
    'qwen2.5-coder:7b': 32768,
    'qwen-plus': 131072,
}
# ★ 这张表只是「没联网时的兜底」→ **以探测到的为准**（`pi.modelWindows` 缓存，
#   `ensure_window()` 会自动探一次，对齐 pi CLI 的 `(auto)` ✓）

DEFAULT_WINDOW = 128000

#: 导出目录（会话 Markdown ✓）
EXPORT_DIR = os.path.join(os.path.expanduser('~'), '.minibt', 'ai', 'exports')

#: 工具分组（「权限」选择器用 ✓）
TOOL_GROUPS: dict[str, list[str]] = {
    # 只读：代码只读 + desk 的**只读**工具（看状态 / 报价 / 数据集 / 画线 ✓）
    'readonly': ['list_dir', 'read_file', 'grep', 'desk_status',
                 'desk_book', 'desk_local_list', 'desk_drawings'],
    'default': ['list_dir', 'read_file', 'grep', 'write_file', 'run_command'],
    # 「操控 desk」：能改界面（切合约 / 加指标 / 布局），但**不动钱** ✓
    'desk': ['list_dir', 'read_file', 'grep', 'write_file', 'run_command']
    + list(_desk_tools.NAMES if _desk_tools else []),
    # 「完全访问（FullAccess）」：对齐 pi-agent-studio 的 permission.mode ——
    # 所有工具放行、**从不询问** → 不需要交互 ✓
    'full': ['list_dir', 'read_file', 'grep', 'write_file', 'run_command']
    + list(_desk_tools.NAMES if _desk_tools else []),
}

#: 推理强度 → (max_tokens, temperature, 提示词后缀)
EFFORT_LEVELS: dict[str, dict[str, Any]] = {
    'low': {'max_tokens': 1200, 'temperature': 0.35,
            'hint': '回答尽量简短，只给结论和必要代码。'},
    'medium': {'max_tokens': 4096, 'temperature': 0.2,
               'hint': '先给结论，再给关键步骤；代码要能直接跑。'},
    'high': {'max_tokens': 8192, 'temperature': 0.15,
             'hint': '仔细分析：先说明思路与取舍，再给完整实现和验证方法。'},
}

#: 压缩触发阈值（占窗口比例；默认 **90%** ✓ 用户 2026-12-25 从 60% 改上来）
COMPRESS_AT = 0.90

#: 老默认（60%）：老会话里存的就是它 → 读取时一次性迁到新默认 ✓
_LEGACY_COMPRESS_AT = 0.60

#: 上下文裁剪阈值（占窗口的比例 ✓）
CONTEXT_WARN = 0.80
CONTEXT_TRIM = 0.95
#: 裁剪后保留的目标比例
CONTEXT_KEEP = 0.55

#: 上下文「自动裁剪 / 压缩」开关（用户 2026-12-20：聊天记录被裁掉 = 严重问题 ✓）
#:   auto = 旧行为：到窗口 60% 压缩、到 95% 硬裁
#:   off  = **不压缩、不裁剪**：对话 / 落盘全部保留；
#:          真超出模型窗口时由模型直接报错（不偷偷丢历史 ✓）
CONTEXT_TRIM_MODES = ('auto', 'off')


def context_trim_mode(value: Any = 'auto') -> str:
    """把「上下文裁剪」开关归一成 `'auto'` / `'off'` ✓

    认 `0` / `False` / `'off'` / `'不裁剪'` → `'off'`；其它（含 None）→ `'auto'`。
    """
    if value is None or value == '':
        return 'auto'
    if isinstance(value, bool):
        return 'auto' if value else 'off'
    if isinstance(value, (int, float)):
        return 'off' if not value else 'auto'
    text = str(value).strip().lower()
    if text in ('off', '0', 'false', 'no', 'none', 'keep', 'keepall', 'full',
                'never', '不裁剪', '关闭'):
        return 'off'
    return 'auto'


def _pref_trim_mode() -> str:
    """设置项里的「上下文裁剪」（没设 / 读不到 → `'auto'` ✓）"""
    try:
        from . import user_prefs
        return context_trim_mode((user_prefs.settings() or {}).get(
            'ai_context_trim'))
    except Exception:                                            # noqa: BLE001
        return 'auto'


def session_trim_mode(session: dict[str, Any] | None = None) -> str:
    """这个会话要不要自动裁剪：会话选项 > 设置项 > `'auto'` ✓"""
    data = session if isinstance(session, dict) else {}
    options = data.get('options') if isinstance(data.get('options'), dict) else {}
    for raw in (data.get('contextTrim'), options.get('contextTrim')):
        if raw not in (None, ''):
            return context_trim_mode(raw)
    return _pref_trim_mode()


#: `@文件` 引用最多几个 / 每个多少字
MAX_REFS = 6
MAX_REF_CHARS = 6000


# ---------------------------------------------------------------- 配置
def parse_turns(value: Any, fallback: int = UNLIMITED_TURNS) -> int:
    """把「工具轮数」解析成 `0`（= 无限制）或一个正整数 ✓

    * `None` / 空串 / `'unlimited'` / `'none'` / `-1` / `0` → **0（无限制）**
    * 其它数字 → 夹在 `[0, MAX_TURNS_LIMIT]`
    以前这里 `max(1, min(24, turns))` —— 用户在「模型」里选了 48 轮，
    实际跑的还是 24 轮 ✗（用户 2026-11 反馈）。
    """
    if value is None or isinstance(value, bool):
        return max(0, min(MAX_TURNS_LIMIT, int(fallback or 0)))
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ('', 'none', 'unlimited', 'infinite', 'off', '无限制',
                    'inf', '-1'):
            return 0
        try:
            number = int(float(text))
        except (TypeError, ValueError):
            return max(0, min(MAX_TURNS_LIMIT, int(fallback or 0)))
    else:
        try:
            number = int(value)
        except (TypeError, ValueError):
            return max(0, min(MAX_TURNS_LIMIT, int(fallback or 0)))
    if number <= 0:
        return 0
    return max(0, min(MAX_TURNS_LIMIT, number))


def turns_of(config: dict[str, Any] | None) -> int:
    """配置里的「工具轮数」——`0` = **不限制** ✓"""
    config = config or {}
    if 'turns' not in config:
        return MAX_TURNS
    return parse_turns(config.get('turns'), UNLIMITED_TURNS)


def settings_of(prefs: dict[str, Any]) -> dict[str, Any]:
    """从 desk 设置里取 AI 配置（环境变量兜底 ✓）"""
    values = prefs or {}
    key = str(values.get('ai_api_key') or '') or os.environ.get(
        'MINIBT_AI_KEY', '') or os.environ.get('OPENAI_API_KEY', '')
    # ★ 0 / 没设 → **不限制**（默认；用户 2026-11 要求 ✓）
    turns = parse_turns(values.get('ai_max_turns'), UNLIMITED_TURNS)
    model = str(values.get('ai_model') or DEFAULT_MODEL)
    default_price = MODEL_PRICES.get(model) or {'in': 0.0, 'out': 0.0}

    def price(name: str) -> float:
        try:
            given = values.get(name)
            if given is None or str(given).strip() == '':
                return float(default_price[name])
            return max(0.0, float(given))
        except (TypeError, ValueError):
            return float(default_price[name])

    try:
        window = int(values.get('ai_context_window')
                     or MODEL_WINDOWS.get(model) or DEFAULT_WINDOW)
    except (TypeError, ValueError):
        window = MODEL_WINDOWS.get(model) or DEFAULT_WINDOW
    return {
        'base': str(values.get('ai_base_url') or DEFAULT_BASE).rstrip('/'),
        'model': model,
        'key': key,
        'tools': values.get('ai_tools') is not False,
        'turns': turns,
        # 成本估算 / 上下文用量（v1.3.7-5 ✓）
        'price_in': price('in'),
        'price_out': price('out'),
        'window': max(1000, window),
        # ★ 上下文自动裁剪 / 压缩：'auto'（默认）/ 'off'（保留全部历史 ✓）
        'trim': context_trim_mode(values.get('ai_context_trim')),
    }


def estimate_tokens(text: str) -> int:
    """粗估 token：中文 ≈ 1 字 1 token，英文 ≈ 4 字符 1 token ✓"""
    value = str(text or '')
    if not value:
        return 0
    cjk = sum(1 for ch in value if '一' <= ch <= '鿿')
    others = len(value) - cjk
    return int(cjk + others / 4) + 1


def messages_tokens(messages: list[dict[str, Any]]) -> int:
    total = 0
    for message in messages or []:
        # 思考过程**不发给模型**（只留在会话里给界面看）→ 不算上下文 ✓
        total += 4 + estimate_tokens(str(message.get('content') or ''))
        for call in message.get('tool_calls') or []:
            function = call.get('function') or {}
            total += estimate_tokens(str(function.get('arguments') or ''))
    return total


def _message_tokens(message: dict[str, Any]) -> int:
    """单条消息的 token（和 `messages_tokens` 完全相同口径 ✓）"""
    total = 4 + estimate_tokens(str(message.get('content') or ''))
    for call in message.get('tool_calls') or []:
        function = call.get('function') or {}
        total += estimate_tokens(str(function.get('arguments') or ''))
    return total


def _context_head(messages: list[dict[str, Any]]) -> str:
    """上下文首条消息指纹：判断「模型报的真值」对应的是不是当前这批消息 ✓

    只存条数不够：会话保存时按 token 预算从**前面**截断，条数可能
    正好相同（400→400，尾巴又新增了一条）但内容已经换了一批 → 首条消息的
    角色 / 长度 / 前缀会变，能可靠识别出真值已过期 ✓
    """
    rows = list(messages or [])
    if not rows:
        return ''
    first = rows[0] if isinstance(rows[0], dict) else {}
    role = str(first.get('role') or '')
    content = str(first.get('content') or '')
    tool_id = str(first.get('tool_call_id') or '')
    return f'{role}|{len(content)}|{tool_id}|{content[:120]}'


def tools_for_permission(permission: str = 'default') -> list[dict[str, Any]]:
    """按「权限」过滤后的工具列表（`filtered_tools` 的模块级版本 ✓）"""
    permission = str(permission or 'default')
    allowed = set(TOOL_GROUPS.get(permission, TOOL_GROUPS['default']))
    candidates = list(TOOLS)
    if permission != 'readonly':
        try:
            extra = external_tools()
        except Exception:                                        # noqa: BLE001
            extra = []
        allowed.update(str((tool.get('function') or {}).get('name'))
                       for tool in extra)
        candidates += extra
    return [tool for tool in candidates
            if str((tool.get('function') or {}).get('name')) in allowed]


_OVERHEAD_CACHE: dict[str, int] = {}


def context_overhead(permission: str = 'default',
                     system_text: str = '') -> int:
    """**每次请求都带**、但不属于 `messages` 的开销：tools 定义（+ system）✓

    用户 2026-11 反馈「上下文一会儿 55% 一会儿 100%」的原因之一：
    `messages_tokens()` 只算消息，不算 tools 定义（PI 有 80+ 个工具，
    JSON 4.3 万字 ≈ 1.4 万 token）和 system 提示 → 估算系统性偏低 ✗
    """
    key = str(permission or 'default')
    total = 0
    if system_text:
        total += estimate_tokens(system_text)
    else:
        cached = _OVERHEAD_CACHE.get(key)
        if cached is not None:
            return cached
    try:
        rows = tools_for_permission(key)
        total += estimate_tokens(json.dumps(rows or [], ensure_ascii=False))
    except Exception:                                            # noqa: BLE001
        ...
    if not system_text:
        _OVERHEAD_CACHE[key] = total
    return total



def _kept_tokens(messages: list[dict[str, Any]], window: int) -> int:
    """**下一轮真会发出去**的 token 数（从后往前收到 `window * CONTEXT_KEEP`）✓

    和 `trim_messages()` 同一套规则，但只算数不建新列表 —— 消息很多时
    `trim_messages` 的 O(n^2) 会卡住补丁推送 ✗
    """
    target = int(window * CONTEXT_KEEP)
    counts = [_message_tokens(message) for message in messages or []]
    if sum(counts) <= target:
        return sum(counts)
    keep = 0
    acc = 0
    for count in reversed(counts):
        if acc + count > target and keep:
            break
        acc += count
        keep += 1
    return acc


def context_window(model: str, config: dict[str, Any] | None = None) -> int:
    """窗口大小：设置 > 模型表 > 默认 ✓"""
    config = dict(config or {})
    given = int(config.get('window') or 0)
    if given >= 1000:
        return given
    table = int(MODEL_WINDOWS.get(str(model or config.get('model') or '')) or 0)
    return max(1000, table or DEFAULT_WINDOW)


def real_context(usage: Any, messages: list[dict[str, Any]] | None = None,
                 rows_estimate: int | None = None) -> int:
    """模型**自己报回来**的上下文大小；拿不到就 0 ✓

    `usage.prompt_tokens` = 这一轮真正发出去的上下文（含 system / tools），
    `completion_tokens` = 它回的那条回复；两者相加 = 那一刻的上下文总量。
    用户 2026-11：本地「按字数估」和模型真值差得远（同一会话一会儿 55%
    一会儿 100% ✗）→ **能用真值就用真值**。

    ★ 真值**会过期**：`context_est` = 记真值时同一口径的估算值。现在的估算
      比它**小一大截**（压缩 / 裁剪 / 换会话）→ 那次的 prompt_tokens 已经
      不代表当前上下文 → 返回 0（退回估算）；老记录（没有 `context_est`）
      且会话很长 → 也用估算更安全 ✓
    """
    data = usage if isinstance(usage, dict) else {}
    prompt = int(data.get('last_prompt') or 0)
    completion = int(data.get('last_completion') or 0)
    if prompt <= 0:
        return 0
    # ★ 明确标记过期（压缩 / 裁剪时 drop_real_context 写 0）→ 别再用旧真值 ✓
    if 'context_real' in data and int(data.get('context_real') or 0) <= 0:
        return 0
    # ★ 用户 2026-12-19：**不再用估算去猜真值过期** ✓
    #   （以前 `context_at` / `context_head` / `rows_estimate < before * 0.6`
    #   三道猜测：磁盘会话一截断就判真值作废 → 顶栏 62% 跳 16% ✗）
    #   真值只有「压缩 / 裁剪」（`drop_real_context()` 写 0）
    #   才算作废 ✓
    return prompt + max(0, completion)




#: 估算校准系数的合理区间（`真值 / 估算`；超出就当作数据坏了 ✓）
TOKEN_FACTOR_RANGE = (0.5, 3.0)


def token_factor(usage: Any) -> float:
    """「真值 / 估算」的校准系数（没量过 → 1.0）✓

    用户 2026-11：同一个会话**一会儿 55% 一会儿 100%** —— 因为本地估算
    （中英文字符数粗算）和模型真实 tokenizer 差 1.4 倍左右。量到一次真值
    就把这个比例记下来，之后**估算也按它换算**，两边就一致了 ✓
    """
    data = usage if isinstance(usage, dict) else {}
    value = 0.0
    try:
        value = float(data.get('token_factor') or 0.0)
    except (TypeError, ValueError):
        value = 0.0
    if value <= 0:
        # ★ 老会话没记 `token_factor` → 用上次的「真值 / 估算」现推一个 ✓
        #   （这是 tokenizer 的性质，和对话内容无关 → 一直有效）
        try:
            prompt = float(data.get('last_prompt') or 0.0)
            est = float(data.get('context_est') or 0.0)
        except (TypeError, ValueError):
            prompt = est = 0.0
        if prompt > 0 and est > 0:
            value = prompt / est
    if value <= 0:
        return 1.0
    low, high = TOKEN_FACTOR_RANGE
    return min(high, max(low, value))


def context_report(messages: list[dict[str, Any]],
                   config: dict[str, Any] | None = None,
                   model: str = '',
                   usage: Any = None,
                   overhead: int | None = None) -> dict[str, Any]:
    """上下文用量 `{context, window, percent, source}` —— **percent 永远 0..100** ✓

    ★ 用户 2026-12-19（第四次反馈）：**直接显示大模型报回来的那个数**,
      不要再算 ✗

      以前这里会：真值 + 估算增量、真值和估算取大、估算 ×
      校准系数 —— 一堆推算 → 用户看到「刚压完又 60%」「还没发几句就 99%」✗

      现在只有两种情况：

      * `source: 'model'` —— `usage.last_prompt + last_completion`（模型自己报的
        prompt_tokens 里已经含 cache 命中部分，就是这一轮真正发出去的
        上下文）→ **原样显示**，不加不乘 ✓
      * `source: 'estimate'` —— 还没有真值（新会话 / 刚压缩裁剪完、下一轮
        还没发）→ 本地估算兜底（界面上只显示「—」，不报一个假数 ✓）

      裁剪 / 压缩的**判断**用 `live_context()`（真值 + 新增消息估算），
      与这里的显示口径分开：判断要预估「下一句发出去会是多少」，
      显示只说「模型上一次报了多少」✓
    """
    config = dict(config or {})
    rows = list(messages or [])
    window = context_window(str(model or config.get('model') or ''), config)
    data = usage if isinstance(usage, dict) else {}

    # ---- ① 模型报回来的真值 → 原样显示 ✓
    real = real_context(data, rows)
    if real > 0:
        context = max(0, min(window, int(real)))
        return {'context': context, 'window': window,
                'percent': round(100.0 * context / max(1, window), 1),
                'source': 'model'}

    # ---- ② 还没有真值（新会话 / 刚压缩裁剪）→ 估算兜底（仅供内部使用）
    if overhead is None:
        try:
            overhead = context_overhead(
                str(config.get('permission') or 'default'))
        except Exception:                                        # noqa: BLE001
            overhead = 0
    now = messages_tokens(rows) + max(0, int(overhead or 0))
    context = max(0, min(window, int(now * token_factor(data))))
    return {'context': context, 'window': window,
            'percent': round(100.0 * context / max(1, window), 1),
            'source': 'estimate'}


def live_context(usage: Any, messages: list[dict[str, Any]],
                 overhead: int = 0) -> tuple[int, str]:
    """**裁剪 / 压缩判断用的**上下文大小 → `(tokens, source)` ✓

    ★ 用户 2026-12-19：真值 67% 的时候估算已经喊 99% → 立刻裁掉 42 条历史 ✗

      原因：以前这里算的是

          tokens = estimate_context(messages) * token_factor      # 乘过系数
          real   += max(0, tokens - context_est)                 # context_est 没乘

      两边口径不一样 → 增量被放大 (factor - 1) 倍 → 估算一路虚高 ✗

      现在：**真值 + 后面新增消息的估算增量**（两边都是没乘系数的
      同一口径）；没真值时才用估算 × 系数 ✓
    """
    data = usage if isinstance(usage, dict) else {}
    body = list(messages or [])
    est = messages_tokens(body) + max(0, int(overhead or 0))
    real = real_context(data, body)
    if real > 0:
        before = int(data.get('context_est') or 0)
        delta = max(0, est - before) if before > 0 else 0
        return int(real) + delta, 'model'
    return int(est * token_factor(data)), 'estimate'


def usage_of(usage: Any, messages: list[dict[str, Any]],
             config: dict[str, Any]) -> dict[str, Any]:
    """单轮用量：`{prompt, completion, cached, total, cost}`（界面每轮显示 ✓）

    `cached` 兼容三种写法：OpenAI `prompt_tokens_details.cached_tokens`、
    DeepSeek `prompt_cache_hit_tokens`、Anthropic `cache_read_input_tokens`。
    """
    data = usage if isinstance(usage, dict) else {}
    prompt = int(data.get('prompt_tokens') or 0)
    completion = int(data.get('completion_tokens') or 0)
    details = data.get('prompt_tokens_details') or {}
    if not isinstance(details, dict):
        details = {}
    cached = int(details.get('cached_tokens')
                 or data.get('prompt_cache_hit_tokens')
                 or data.get('cache_read_input_tokens') or 0)
    if not prompt:
        prompt = messages_tokens(messages)
    if not completion:
        content = ''
        for message in reversed(messages or []):
            if str(message.get('role')) == 'assistant':
                content = str(message.get('content') or '')
                break
        completion = estimate_tokens(content)
    total = int(data.get('total_tokens') or (prompt + completion))
    return {'prompt': prompt, 'completion': completion, 'cached': max(0, cached),
            'total': total,
            'cost': round(cost_of({'prompt_tokens': prompt,
                                   'completion_tokens': completion}, config), 6)}


def sanitize_tool_pairs(messages: list[dict[str, Any]]) \
        -> list[dict[str, Any]]:
    """修掉**孤立的 tool 消息 / 缺结果的 tool_calls** —— 否则 API 直接 400 ✓

    用户 2026-11 截图报错：
        `Messages with role 'tool' must be a response to a preceding message
         with 'tool_calls'`

    根因：压缩 / 裁剪把一轮工具调用从**中间**切断了 —— 保留的「尾巴」第一条
    正好是 `tool` 消息（它的 `assistant.tool_calls` 被压进摘要了）→ 请求被拒。

    规则（只做**保守**改动，绝不编造内容）：

    * `tool` 消息：前面没有对应的 `assistant.tool_calls` → 丢掉；
    * `assistant.tool_calls`：后面的 `tool` 结果不全 → 去掉 `tool_calls`
      （保留文字内容，并注明结果已随压缩丢弃）。
    """
    rows = list(messages or [])
    out: list[dict[str, Any]] = []
    index = 0
    while index < len(rows):
        message = rows[index] or {}
        role = str(message.get('role') or '')
        if role == 'tool':
            # 走到这里 = 前面没有消费它的 tool_calls → 孤立，丢掉 ✓
            index += 1
            continue
        calls = message.get('tool_calls') if role == 'assistant' else None
        if not calls:
            out.append(message)
            index += 1
            continue
        # 紧跟其后的 tool 结果（连续的一段）
        follow: list[dict[str, Any]] = []
        cursor = index + 1
        while cursor < len(rows) \
                and str((rows[cursor] or {}).get('role') or '') == 'tool':
            follow.append(rows[cursor])
            cursor += 1
        wanted = [str((call or {}).get('id') or '') for call in calls]
        got = {str(item.get('tool_call_id') or '') for item in follow}
        if all(cid in got for cid in wanted):
            out.append(message)
            out.extend(item for item in follow
                       if str(item.get('tool_call_id') or '') in wanted)
        else:
            # 结果不全 → 只留文字（去掉 tool_calls，后面那些 tool 也一起丢）
            keep = {key: value for key, value in message.items()
                    if key != 'tool_calls'}
            text_body = str(keep.get('content') or '').strip()
            note = '（这里原来的工具调用已失效，已忽略）'
            keep['content'] = f'{text_body}\n{note}'.strip() if text_body \
                else note
            out.append(keep)
        index = cursor
    return out


#: `reasoning_content` 回传策略（thinking 模式的模型要求 ✓）
#:   off      = 一条都不回传（历史行为 / deepseek-reasoner 这类不能回传的 ✓）
#:   current  = 只回传「最后一条 user 之后」的 assistant（上一版行为）
#:   tools    = 所有**带 tool_calls** 的 assistant 都回传（默认；跨轮工具链也能过 ✓）
#:   all      = 所有 assistant 都回传
REASONING_MODES = ('off', 'current', 'tools', 'all')


def reasoning_mode_of(value: Any) -> str:
    """把开关 / 字符串归一成 4 档之一（认 True / 'on' / 'tools' / …）✓"""
    if value is True or value == 1:
        return 'tools'
    text = str(value or '').strip().lower()
    if text in ('1', 'true', 'on', 'yes', 'tools', 'tool', 'tool_calls'):
        return 'tools'
    if text in ('current', 'turn', 'last', 'round'):
        return 'current'
    if text in ('all', 'every', 'always'):
        return 'all'
    return 'off'


def default_reasoning_mode(messages: list[dict[str, Any]]) -> str:
    """没显式选过 → 按上下文自动挑一档（省掉一次 400 试错 ✓）

    只要历史里有「**带 tool_calls 且有 thinking**」的 assistant，就说明
    这个模型是 thinking 模式 + 工具调用 → 直接 `tools` ✓
    """
    for item in messages or []:
        if (str(item.get('role') or '') == 'assistant'
                and item.get('tool_calls')
                and str(item.get('thinking') or '').strip()):
            return 'tools'
    return 'off'


def api_messages(messages: list[dict[str, Any]],
                 reasoning: Any = False) -> list[dict[str, Any]]:
    """只保留 API 认的字段（`thinking` / `usage` / `model` 是给界面看的 ✓）

    ★ 带附件的用户消息 → 转成 OpenAI 兼容的 **content parts**：
      `[{type:'text'}, {type:'image_url', image_url:{url:'data:…'}}]`；
      文本附件直接拼进 `text`（fenced code block，带文件名）。
      其它消息仍是普通字符串 content（旧行为不变 ✓）。

    ★ `reasoning`（用户 2026-12-19，**第二轮修**）：thinking 模式的模型要求把
      思考原样回传成 `reasoning_content`，不然 `HTTP 400 The reasoning_content
      in the thinking mode must be passed back to the API`。
      **跨轮的工具链也要回传** —— 上一版只补「最后一条 user 之后」的
      assistant，第 2 轮再问就漏了（这跟上下文满不满**无关** ✗）✓
      取值见 `REASONING_MODES`（True → `tools`）✓
    """
    # ★ 先修 tool 配对（压缩 / 裁剪切断了工具调用 → 否则 API 直接 400 ✗）
    rows: list[dict[str, Any]] = []
    source = sanitize_tool_pairs(messages)
    mode = reasoning_mode_of(reasoning)
    last_user = -1
    for index, message in enumerate(source):
        if str(message.get('role') or '') == 'user':
            last_user = index
    for index, message in enumerate(source):
        row = dict(message)
        thinking = str(row.get('thinking') or '')
        for extra in ('thinking', 'usage', 'model', 'seconds', 'elapsed',
                      'args', 'finish'):
            row.pop(extra, None)
        # ★ thinking 模式：思考要回传（不然 400 ✓）
        if mode != 'off' and str(row.get('role') or '') == 'assistant':
            has_calls = bool(row.get('tool_calls'))
            want = (mode == 'all'
                    or (mode == 'tools' and has_calls)
                    or (mode == 'current' and index > last_user))
            # 没 thinking（模型这一轮没给思考）时：
            #   tools / all → 也补空串（字段缺了服务端就 400 ✓）
            #   current      → 保持旧行为（不补）
            if want and (thinking or mode != 'current'):
                row['reasoning_content'] = thinking
        attachments = row.pop('attachments', None) or []
        if not attachments:
            rows.append(row)
            continue
        text = str(row.get('content') or '')
        parts: list[dict[str, Any]] = []
        texts: list[str] = []
        images: list[dict[str, Any]] = []
        for item in attachments:
            if not isinstance(item, dict):
                continue
            if item.get('kind') == 'image' and item.get('data'):
                images.append({
                    'type': 'image_url',
                    'image_url': {
                        'url': f"data:{item.get('mime') or 'image/png'};"
                               f"base64,{item.get('data')}",
                    },
                })
            elif item.get('text'):
                texts.append(f"--- {item.get('name')} ---\n{item['text']}")
        if texts:
            text = (text + '\n\n' + '\n\n'.join(texts)).strip()
        if text:
            parts.append({'type': 'text', 'text': text})
        parts.extend(images)
        row['content'] = parts if parts else ''
        rows.append(row)
    return rows


def needs_reasoning_passback(error: Any) -> bool:
    """这个 400 是不是「thinking 模式要把 reasoning_content 传回去」？

    用户 2026-12-19：`HTTP 400 — The reasoning_content in the thinking mode
    must be passed back to the API`（DeepSeek thinking 模式 + 工具调用 ✓）
    """
    text = str(error or '').lower()
    if not text:
        return False
    if needs_reasoning_drop(error):
        return False
    return ('reasoning_content' in text
            and ('must be passed back' in text or 'thinking mode' in text
                 or 'invalid_request_error' in text))


#: 服务端说「不许回传 reasoning_content」的说法（R1 / deepseek-reasoner 等 ✓）
_REASONING_DROP_HINTS = (
    'not allowed', 'must not', 'must not be', 'unexpected field',
    'unrecognized', 'unknown field', 'extra inputs', 'not permitted',
    'do not provide', 'unsupported', 'should not be', 'superfluous',
)


def needs_reasoning_drop(error: Any) -> bool:
    """这个 400 是不是「**不认** reasoning_content（多传了）」？✓

    R1 / deepseek-reasoner 这类模型把 reasoning_content 传回去反而报 400 ✓
    """
    text = str(error or '').lower()
    if not text or 'reasoning_content' not in text:
        return False
    return any(hint in text for hint in _REASONING_DROP_HINTS)


def next_reasoning_mode(mode: Any, error: Any) -> str:
    """撞到 reasoning 相关的 400 → 下一档怎么走（返回原值 = 没辙，别再试）✓

    `off → tools → all`（缺字段 / 不够）↔ 往回退 `tools → current → off`
    （多传了）—— 最多试 3 次，避免死循环 ✓
    """
    current = reasoning_mode_of(mode)
    if needs_reasoning_passback(error):
        return {'off': 'tools', 'current': 'tools',
                'tools': 'all'}.get(current, current)
    if needs_reasoning_drop(error):
        return {'tools': 'current', 'all': 'current',
                'current': 'off'}.get(current, current)
    return current


#: 自愈重试时给用户看的提示（key = 换到的那一档 ✓）
REASONING_NOTES = {
    'tools': '已开启思考回传（reasoning_content），重试中…',
    'all': '已把思考回传扩到全部 assistant 消息，重试中…',
    'current': '已把思考回传收窄到本轮（旧轮不传），重试中…',
    'off': '已关闭思考回传（reasoning_content），重试中…',
}


def cost_of(usage: dict[str, Any], config: dict[str, Any]) -> float:
    """按 1M tokens 单价估算花费（美元 ✓）"""
    prompt = float(usage.get('prompt_tokens') or 0.0)
    completion = float(usage.get('completion_tokens') or 0.0)
    price_in = float(config.get('price_in') or 0.0)
    price_out = float(config.get('price_out') or 0.0)
    return (prompt * price_in + completion * price_out) / 1_000_000.0


# ---------------------------------------------------------------- 会话存储
def _ensure_dir() -> str:
    try:
        os.makedirs(SESSIONS_DIR, exist_ok=True)
    except OSError:
        pass
    return SESSIONS_DIR


def _session_path(session_id: str) -> str:
    safe = re.sub(r'[^0-9A-Za-z_-]', '', str(session_id or ''))
    return os.path.join(_ensure_dir(), f'{safe or "unknown"}.json')


def _migrate_compress_default(session: dict[str, Any]) -> bool:
    """一次性迁移：老默认 60% → 新默认 90%（用户 2026-12-25）✓

    以前前端存选项时会把 `compress_at` 一起写进会话（值 = 老默认 0.6，用户没选过）
    → 默认值改成 90% 后，这些会话也跟着走 90%；**自己在菜单里选过别的值的不动** ✓
    """
    if not isinstance(session, dict):
        return False
    if session.get('compress_at_migrated') is True:
        return False
    options = session.get('options')
    if not isinstance(options, dict) or options.get('compress_at') is None:
        return False
    try:
        value = float(options.get('compress_at'))
    except (TypeError, ValueError):
        return False
    if value > 1.0:
        value = value / 100.0
    if abs(value - _LEGACY_COMPRESS_AT) > 1e-6:
        return False
    options['compress_at'] = COMPRESS_AT
    session['compress_at_migrated'] = True
    return True


def load_session(session_id: str) -> dict[str, Any] | None:
    try:
        with open(_session_path(session_id), encoding='utf-8') as handle:
            data = json.load(handle)
    except Exception:                                            # noqa: BLE001
        return None
    if not isinstance(data, dict):
        return None
    if _migrate_compress_default(data):
        save_session(data)               # 落盘，下次别再迁 ✓
    return data


#: 会话文件写锁：命令线程和 agent 线程会同时写同一个会话 ✓
_SAVE_LOCK = threading.Lock()


def _session_window(session: dict[str, Any]) -> int:
    """这个会话使用的模型上下文窗口（用于按 token 预算保留消息）✓"""
    session = session if isinstance(session, dict) else {}
    usage = session.get('usage') if isinstance(session.get('usage'), dict) else {}
    stored = 0
    for raw in (session.get('contextWindow'), session.get('window'),
                usage.get('context_window')):
        try:
            value = int(raw or 0)
        except (TypeError, ValueError):
            value = 0
        if value >= 1000:
            stored = value
            break
    options = session.get('options') if isinstance(
        session.get('options'), dict) else {}
    model = str(session.get('model') or options.get('model') or '')
    fresh = 0
    # ★ 读「模型对话框 → 高级 → 上下文窗口 / 探测窗口 / 模型表」同一套值 ✓
    try:
        from . import pi as _pi
        models = _pi.load_models()
        limits = _pi.limits_of(models) or {}
        try:
            given = int(limits.get('window') or 0)
        except (TypeError, ValueError):
            given = 0
        if given >= 1000:
            return given                    # 用户手填的 → 永远优先 ✓
        # ★ 会话自己没写 model → 别拿「当前激活模型」的窗口来套（那是两个模型 ✗）
        if model:
            fresh = int(_pi.model_window(models, model) or 0)
    except Exception:                                            # noqa: BLE001
        ...
    if fresh < 1000 and model:
        try:
            fresh = int(MODEL_WINDOWS.get(model) or 0)
        except (TypeError, ValueError):
            fresh = 0
    # ★ 用户 2026-12-25：会话里存着**旧的** `contextWindow`（表里以前写 128k）
    #   模型窗口更新到 1M 之后仍按 128k 裁历史 → 白裁 ✗
    #   → 取「存的」和「探测 / 模型表」里**更大的那个** ✓
    return max(1000, max(stored, fresh) or DEFAULT_WINDOW)


def session_message_budget(session: dict[str, Any],
                           window: int | None = None) -> int:
    """会话消息的 token 预算（**按模型最大上下文**，扣掉 tools/system 开销）✓

    估算值乘过 `token_factor` 才等于模型口径 → 这里返回的是**原始估算**
    预算，保留消息直到 `(messages_tokens + overhead) * factor <= window`。
    这样上下文进度会自然涨到接近 100%，用户能明确看到什么时候该压缩 ✓
    """
    session = session if isinstance(session, dict) else {}
    try:
        win = int(window or 0)
    except (TypeError, ValueError):
        win = 0
    if win < 1000:
        win = _session_window(session)
    usage = session.get('usage') if isinstance(session.get('usage'), dict) else {}
    try:
        overhead = int(usage.get('context_overhead') or 0)
    except (TypeError, ValueError):
        overhead = 0
    if overhead <= 0:
        try:
            permission = str(
                (session.get('options') or {}).get('permission') or 'default')
            overhead = context_overhead(permission)
        except Exception:                                        # noqa: BLE001
            overhead = 0
    factor = token_factor(usage)
    room = max(1000.0, win - max(0, overhead))
    return max(1000, int(room / max(0.1, factor)))


def clip_messages_to_budget(messages: list[dict[str, Any]],
                            budget: int) -> list[dict[str, Any]]:
    """从**最旧**开始丢，只按 **token 预算**保留最近消息 ✓

    不再按消息条数截断：界面显示多少条（`pi_max_ui_messages`）与大模型
    上下文完全无关 —— 只要 token 在模型窗口预算内，历史全部保留 ✓
    优先保留完整尾巴；开头若剩下孤立 `tool` 消息，用 `sanitize_tool_pairs`
    清掉（避免下次请求 400）。永远至少保留最后 1 条消息。
    """
    rows = list(messages or [])
    if not rows:
        return rows
    budget = max(1000, int(budget or 1000))
    counts = [_message_tokens(message) for message in rows]
    if sum(counts) <= budget:
        return rows
    # ★ 头部「压缩摘要 / 裁剪提示」不丢（跟 `trim_messages` 一个规矩）✓
    pin = len(pinned_head(rows))
    room = max(0, budget - sum(counts[:pin]))
    acc = 0
    start = len(rows)
    for index in range(len(rows) - 1, pin - 1, -1):
        if acc + counts[index] > room and start < len(rows):
            break
        acc += counts[index]
        start = index
    kept = list(rows[:pin]) + rows[start:]
    return sanitize_tool_pairs(kept)


def keep_disk_title(session: dict[str, Any]) -> None:
    """★ 磁盘上的标题被**别人**改过（用户在会话列表里重命名）→ 以磁盘为准 ✓

    用户 2026-12-19：会话正在跑（或正在压缩）时把会话改名 →
    手上那份**内存快照**下一轮 ``save_session()`` 会把**旧标题**整份写回磁盘，
    重启 desk 后又变回改名前的标题 ✗（``name`` 字段也一起没了）。

    规则：磁盘标题非空、不是占位「新会话」、且和内存快照不一样 → 用磁盘的
    （自动起标题那条路只在标题为空 / 占位时才写，所以不会被这里挡住 ✓）。
    """
    if not isinstance(session, dict):
        return
    try:
        disk = load_session(str(session.get('id') or ''))
    except Exception:                                            # noqa: BLE001
        return
    if not isinstance(disk, dict):
        return
    disk_title = str(disk.get('title') or '').strip()
    if not disk_title or disk_title == '新会话':
        return
    if disk_title != str(session.get('title') or '').strip():
        session['title'] = disk_title
    disk_name = str(disk.get('name') or '').strip()
    if disk_name and disk_name != str(session.get('name') or '').strip():
        session['name'] = disk_name


def save_session(session: dict[str, Any], window: int | None = None) -> None:
    session['updated'] = time.time()
    # ★ 记住该会话的上下文窗口（模型配置变更 / 下次保存都能按同一预算）✓
    try:
        given_window = int(window or 0)
    except (TypeError, ValueError):
        given_window = 0
    if given_window >= 1000:
        session['contextWindow'] = given_window
    messages = session.get('messages') or []
    # ★ 「上下文裁剪 = 不裁剪」→ 落盘也**一条都不丢**（用户 2026-12-20：
    #   聊天记录被裁 = 严重问题）。以前窗口小的时候存盘就把历史截了，
    #   对话里看不出来、重开会话才发现丢了 ✗
    if messages and session_trim_mode(session) != 'off':
        budget = session_message_budget(session, given_window or None)
        clipped = clip_messages_to_budget(messages, budget)
        if len(clipped) != len(messages):
            session['messages'] = clipped
    path = _session_path(str(session.get('id') or ''))
    with _SAVE_LOCK:
        for attempt in range(5):
            tmp = f'{path}.{os.getpid()}.{attempt}.tmp'
            try:
                with open(tmp, 'w', encoding='utf-8') as handle:
                    json.dump(session, handle, ensure_ascii=False, indent=1)
                os.replace(tmp, path)
                return
            except PermissionError:
                # Windows：另一个线程正在读 / 写 → 等一下再试 ✓
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                time.sleep(0.05 * (attempt + 1))
            except Exception:                                    # noqa: BLE001
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                return


def list_sessions() -> list[dict[str, Any]]:
    """会话摘要列表（新的在前 ✓）"""
    items: list[dict[str, Any]] = []
    folder = _ensure_dir()
    try:
        names = os.listdir(folder)
    except OSError:
        return items
    for name in names:
        if not name.endswith('.json'):
            continue
        try:
            with open(os.path.join(folder, name), encoding='utf-8') as handle:
                data = json.load(handle)
        except Exception:                                        # noqa: BLE001 S112
            continue
        if not isinstance(data, dict):
            continue
        messages = data.get('messages') or []
        preview = ''
        for message in messages:
            if str(message.get('role')) == 'user':
                preview = ' '.join(str(message.get('content') or '').split())
                break
        items.append({
            'id': str(data.get('id') or name[:-5]),
            'title': str(data.get('title') or '新会话'),
            'name': str(data.get('name') or data.get('title') or ''),
            'cwd': str(data.get('cwd') or ''),
            'created': float(data.get('created') or 0),
            'updated': float(data.get('updated') or 0),
            'count': len(messages),
            'preview': preview[:120],
            'usage': data.get('usage') or {},
            # ★ 保留来源（pi 导入的会话）和原始路径，PiPanel 才能按
            #   「全部会话 / pi 默认路径」筛选 ✓
            'source': str(data.get('source') or 'minibt'),
            'piPath': str(data.get('piPath') or ''),
        })
    items.sort(key=lambda item: item['updated'], reverse=True)
    return items


def _session_signature(data: dict[str, Any]) -> tuple:
    """内容指纹：标题 + 对话条数 + 首条用户消息（判断「重复会话」✓）"""
    messages = [item for item in (data.get('messages') or [])
                if str(item.get('role')) in ('user', 'assistant')]
    first_user = ''
    for item in messages:
        if str(item.get('role')) == 'user':
            first_user = ' '.join(str(item.get('content') or '').split())
            break
    return (str(data.get('title') or ''), len(messages), first_user[:200])


def cleanup_sessions(empty: bool = True,
                     duplicates: bool = True) -> dict[str, Any]:
    """清理会话：**空会话** + **内容完全重复**的（每组保留最新一条）✓

    用户 2026-11-08：PI 会话列表里出现了重复记录 —— 同一句话反复发送时每次
    都会新建一个会话（早期 bug 的副作用）。这里给一个可控的清理动作。
    """
    items: list[dict[str, Any]] = []
    folder = _ensure_dir()
    try:
        names = os.listdir(folder)
    except OSError:
        return {'ok': False, 'error': '会话目录读不到', 'removed': 0}
    for name in names:
        if not name.endswith('.json'):
            continue
        path = os.path.join(folder, name)
        try:
            with open(path, encoding='utf-8') as handle:
                data = json.load(handle)
        except Exception:                                    # noqa: BLE001 S112
            continue
        if not isinstance(data, dict):
            continue
        items.append({'name': name, 'path': path, 'data': data})
    removed = 0
    cleared = 0
    if empty:
        for item in list(items):
            messages = [row for row in (item['data'].get('messages') or [])
                        if str(row.get('role')) in ('user', 'assistant')]
            if messages:
                continue
            try:
                os.remove(item['path'])
                removed += 1
                cleared += 1
            except OSError:
                pass
            items.remove(item)
    if duplicates:
        groups: dict[tuple, list[dict[str, Any]]] = {}
        for item in items:
            groups.setdefault(_session_signature(
                item['data']), []).append(item)
        for rows in groups.values():
            if len(rows) < 2:
                continue
            rows.sort(key=lambda row: float(
                (row['data'].get('updated') or 0)), reverse=True)  # noqa: UP034
            for item in rows[1:]:            # 保留最新一条 ✓
                try:
                    os.remove(item['path'])
                    removed += 1
                except OSError:
                    pass
    return {'ok': True, 'removed': removed, 'empty': cleared,
            'duplicates': removed - cleared}


def create_session(cwd: str = '', title: str = '') -> dict[str, Any]:
    session = {
        'id': str(uuid.uuid4())[:8],
        'title': str(title or ''),
        'cwd': os.path.abspath(str(cwd or os.getcwd())),
        'created': time.time(),
        'updated': time.time(),
        'messages': [],
        # ★ v1.3.8-6：默认 **full**（和 desk 的 PI 页一致）——
        #   否则 `TOOL_GROUPS['default']` 里没有 desk_* 工具，模型会说
        #   「desk_* 没暴露」，也就操作不了看盘窗口 ✗（用户实测）
        'options': {'permission': 'full'},
    }
    if not session['title']:
        session['title'] = '新会话'
    save_session(session)
    return session


def trim_budget(window: int, overhead: int = 0,
                factor: float = 1.0) -> int:
    """裁剪后**消息**该留多少 token（扣掉 tools 开销、按校准系数换算 ✓）

    `window * CONTEXT_KEEP` 是「整轮发出去」的预算；tools / system 是固定开销，
    真实 tokenizer 又比估算大 1.4 倍 → 都得先扣掉，不然裁剪后照样顶满 ✗
    """
    factor = factor if factor and factor > 0 else 1.0
    room = max(0.0, window * CONTEXT_KEEP - max(0, overhead))
    return max(2000, int(room / factor))


#: 压缩摘要的固定开头（`compress_messages()` 写的那条 ✓）
SUMMARY_PREFIX = '（更早的对话已压缩）'
#: 头部这些消息 = 旧对话的**唯一凭据** → 裁剪 / 落盘都不许丢 ✓
PINNED_PREFIXES = (SUMMARY_PREFIX, '（更早的 ')


def pinned_head(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """头部连续的「压缩摘要 / 裁剪提示」消息（裁剪时钉住，不许丢 ✓）

    用户 2026-12-19：压缩后再聊到 95% 触发裁剪 → 摘要是**最旧**那条 →
    第一个被丢 ✗（之前定的方案 / 改过的文件就全没了）
    """
    pinned: list[dict[str, Any]] = []
    for message in list(messages or []):
        content = str((message or {}).get('content') or '')
        if not content.startswith(PINNED_PREFIXES):
            break
        pinned.append(message)
    return pinned


def trim_messages(messages: list[dict[str, Any]],
                  config: dict[str, Any],
                  overhead: int = 0,
                  factor: float = 1.0) -> list[dict[str, Any]]:
    """上下文太长 → 丢掉**最旧**的消息（保留最近一轮完整对话 ✓）

    规则（尽量不破坏 OpenAI 的 tool 协议）：

    * 只从**最前面**成对丢（user + 它后面的 assistant / tool）；
    * 永远保留最后一条 user 及其之后的消息；
    * ★ 头部的「压缩摘要 / 裁剪提示」**钉住不丢**（先扣它们的预算 ✓）；
    * 丢完再补一条「（更早的对话已裁剪）」提示，让模型知道上下文不完整 ✓
    """
    window = int(config.get('window') or DEFAULT_WINDOW)
    budget = trim_budget(window, overhead, factor)
    if messages_tokens(messages) <= budget:
        return messages
    pinned_all = pinned_head(messages)
    # ★ 只钉**压缩摘要**；以前的「裁剪提示」合并进这一次那一条
    #   （不然每裁一次就多一条提示，越堆越多 ✗）
    pinned = [item for item in pinned_all
              if str(item.get('content') or '').startswith(SUMMARY_PREFIX)]
    body = list(messages[len(pinned_all):])
    room = max(0, budget - messages_tokens(pinned)) if pinned else budget
    keep: list[dict[str, Any]] = []
    # 从后往前收集，直到达到目标 token（先扣掉 pinned 占的那一份 ✓）
    for message in reversed(body):
        candidate = [message] + keep
        if messages_tokens(candidate) > room and keep:
            break
        keep = candidate
    # ★ 保证 tool 配对完整（第一条不能是 tool，也不能缺结果 ✓）
    keep = sanitize_tool_pairs(keep)
    dropped = len(messages) - (len(pinned) + len(keep))
    if dropped <= 0:
        return messages
    notice = {'role': 'assistant',
              'content': f'（更早的 {dropped} 条消息已因上下文过长被裁剪）'}
    # 摘要讲的是最旧那段 → 放最前；裁剪提示跟在摘要后面 ✓
    return pinned + [notice] + keep


#: 压缩时保留多少条最新消息（不动：最近这一来一回 + 工具结果 ✓）
COMPRESS_KEEP_TAIL = 6
#: 送去摘要的最多字符数（以前 400 条 × 2000 字 = 70 万字 → 摘要请求自己就爆 ✗）
COMPRESS_BUDGET_CHARS = 24000


#: 上一次摘要失败的**真实原因**（`compress_session()` 的错误文案用它 ✓）
LAST_SUMMARY_ERROR = ''

#: 摘要用的 system 提示 ✓
_SUMMARY_PROMPT = ('把下面这段对话压缩成 300 字以内的中文摘要，'
                   '保留结论、已改的文件 / 参数、未完成的事项。')


def _summary_rows(messages: list[dict[str, Any]],
                  budget_chars: int) -> list[str]:
    """取**最近** `budget_chars` 字符的对话行（给摘要用 ✓）"""
    rows: list[str] = []
    total = 0
    for item in reversed(list(messages or [])):
        text = ' '.join(str(item.get('content') or '').split())[:1200]
        if not text:
            continue
        line = f"{item.get('role')}: {text}"
        if total + len(line) > budget_chars and rows:
            break
        rows.append(line)
        total += len(line)
    rows.reverse()
    return rows


def summarize_messages_ex(config: dict[str, Any],
                          messages: list[dict[str, Any]],
                          budget_chars: int = COMPRESS_BUDGET_CHARS
                          ) -> tuple[str, str]:
    """把一段对话压成摘要 → `(摘要, 错误文案)` ✓（用户 2026-12-25）

    * 失败把**真实原因**带出来（超时 / 模型报错 / 思考模式把 max_tokens 用光）
    * 第一次没拿到内容 → 自动再试一次（max_tokens 800 → 2000，输入预算减半）
    """
    global LAST_SUMMARY_ERROR
    rows = _summary_rows(messages, budget_chars)
    if not rows:
        LAST_SUMMARY_ERROR = '前面没有可摘要的文字内容'
        return '', LAST_SUMMARY_ERROR
    prompt_rows = rows
    last_error = ''
    attempts = (
        (budget_chars, 800),
        (max(8000, budget_chars // 2), 2000),
    )
    for index, (budget, max_tokens) in enumerate(attempts):
        if index > 0:
            prompt_rows = _summary_rows(messages, budget)
        try:
            reply = chat_once(config, [
                {'role': 'system', 'content': _SUMMARY_PROMPT},
                {'role': 'user', 'content': chr(10).join(prompt_rows)},
            ], None, None, timeout=90, max_tokens=max_tokens,
                temperature=0.1)
        except Exception as error:                           # noqa: BLE001
            reply = {'ok': False,
                     'error': f'{type(error).__name__}: {error}'}
        if reply.get('ok'):
            text = str(reply.get('content') or '').strip()
            if text:
                LAST_SUMMARY_ERROR = ''
                return text, ''
            last_error = ('模型没有返回摘要内容'
                          '（可能被 max_tokens 用光 / 思考模式）')
        else:
            last_error = str(reply.get('error') or '调用模型失败')[:200]
    LAST_SUMMARY_ERROR = last_error or '摘要失败'
    return '', LAST_SUMMARY_ERROR


def summarize_messages(config: dict[str, Any],
                       messages: list[dict[str, Any]],
                       budget_chars: int = COMPRESS_BUDGET_CHARS) -> str:
    """让模型把一段对话压成摘要（**只取最近**的 `budget_chars` 字符 ✓）"""
    text, _error = summarize_messages_ex(config, messages, budget_chars)
    return text


def compress_messages(config: dict[str, Any],
                      messages: list[dict[str, Any]],
                      keep_tail: int = COMPRESS_KEEP_TAIL
                      ) -> list[dict[str, Any]] | None:
    """把 `messages` 的旧部分压成一条摘要（失败返回 None，调用方自己兜底 ✓）"""
    global LAST_SUMMARY_ERROR
    LAST_SUMMARY_ERROR = ''
    rows = list(messages or [])
    keep_tail = max(2, int(keep_tail or COMPRESS_KEEP_TAIL))
    head, tail = rows[:-keep_tail], rows[-keep_tail:]
    if len(head) <= 1:
        # ★ 把「到底哪一步失败」说清（以前一律「消息太少或摘要失败」✗）
        LAST_SUMMARY_ERROR = (
            f'更早的对话太少（只保留最近 {keep_tail} 条后，前面只有 '
            f'{max(0, len(head))} 条可压）')
        return None
    text = summarize_messages(config, head)
    if not text:
        LAST_SUMMARY_ERROR = LAST_SUMMARY_ERROR or '摘要失败（没有拿到摘要内容）'
        return None
    # ★ 尾巴要清洗：留下的第一条如果正好是 `tool` 消息（它对应的
    #   assistant.tool_calls 被压进摘要了）→ 请求会 400 ✗（用户 2026-11 实测）
    keep = sanitize_tool_pairs(tail)
    return [{'role': 'assistant',
             'content': '（更早的对话已压缩）' + chr(10) + text}] + keep


def compress_session(session: dict[str, Any],
                     config: dict[str, Any]) -> dict[str, Any]:
    """主动压缩一个会话（界面「压缩」按钮 / `/compress` 命令 ✓）"""
    messages = list(session.get('messages') or [])
    before = messages_tokens(messages)
    result = compress_messages(config, messages)
    if result is None:
        detail = LAST_SUMMARY_ERROR or '没有可压缩的更早对话'
        return {'ok': False, 'error': f'压缩失败：{detail}',
                'before': before, 'after': before, 'retry': True}
    session['messages'] = result
    # ★ 压缩期间可能被改名过 → 别用压缩开始时的旧标题盖回去 ✓
    keep_disk_title(session)
    # ★ 压缩后旧上下文真值立即作废（否则进度条可能还显示压缩前的真值）✓
    usage = session.get('usage')
    if isinstance(usage, dict):
        usage['context_real'] = 0
        usage['context_est'] = 0
        usage['context_at'] = 0
        usage['context_head'] = ''
    save_session(session)
    after = messages_tokens(result)
    summary = ''
    checkpoint = None
    try:
        from . import pi_context as _pi_context
        summary = _pi_context.compress_summary(result)
        checkpoint = _pi_context.save_compression(
            str(session.get('id') or ''), summary=summary,
            before=messages, after=result,
            before_messages=len(messages), after_messages=len(result),
            before_tokens=before, after_tokens=after,
            dropped=len(messages) - len(result))
    except Exception:                                        # noqa: BLE001
        checkpoint = None
    return {'ok': True, 'before': before, 'after': after,
            'dropped': len(messages) - len(result),
            'compression_id': str((checkpoint or {}).get('id') or ''),
            'summary': summary,
            'checkpoint': checkpoint or {},
            'session': session}


def transcript_markdown(session: dict[str, Any]) -> str:
    """把一个会话转成 Markdown（导出 / 复制全文都用它 ✓）"""
    usage = session.get('usage') or {}
    lines = [f"# {session.get('title') or '会话'}", '']
    lines.append(f"- 会话 ID：`{session.get('id')}`")
    lines.append(f"- 工作目录：`{session.get('cwd') or ''}`")
    created = float(session.get('created') or 0)
    updated = float(session.get('updated') or 0)
    if created:
        lines.append('- 创建：' + time.strftime('%Y-%m-%d %H:%M',
                                             time.localtime(created)))
    if updated:
        lines.append('- 更新：' + time.strftime('%Y-%m-%d %H:%M',
                                             time.localtime(updated)))
    if session.get('branchOf'):
        lines.append(f"- 分支自：`{session.get('branchOf')}`")
    if usage:
        lines.append(f"- 用量：{int(usage.get('total') or 0)} tokens · "
                     f"{int(usage.get('calls') or 0)} 次调用 · "
                     f"≈${float(usage.get('cost') or 0):.4f}")
    lines.append('')
    for message in session.get('messages') or []:
        role = str(message.get('role') or '')
        content = str(message.get('content') or '')
        if role == 'user':
            lines += ['## 👤 我', '', content, '']
        elif role == 'assistant':
            calls = message.get('tool_calls') or []
            if content:
                lines += ['## 🤖 AI', '', content, '']
            for call in calls:
                function = call.get('function') or {}
                lines += [f"> 🔧 `{function.get('name')}`"            # noqa
                          f" `{function.get('arguments')}`", '']
        elif role == 'tool':
            body = content[:2000]
            lines += ['```text', body, '```', '']
    return chr(10).join(lines).rstrip() + chr(10)


def export_markdown(session: dict[str, Any]) -> dict[str, Any]:
    """写 `~/.minibt/ai/exports/<title>_<id>.md`，返回路径 + 文本 ✓"""
    try:
        os.makedirs(EXPORT_DIR, exist_ok=True)
    except OSError as error:
        return {'ok': False, 'error': f'创建目录失败：{error!r}'}
    title = re.sub(r'[\\/:*?"<>|\s]+', '_',
                   str(session.get('title') or '会话'))[:40] or 'session'
    name = f"{title}_{session.get('id')}.md"
    path = os.path.join(EXPORT_DIR, name)
    text = transcript_markdown(session)
    try:
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(text)
    except OSError as error:
        return {'ok': False, 'error': f'写入失败：{error!r}'}
    return {'ok': True, 'path': path, 'bytes': len(text.encode('utf-8')),
            'text': text}


#: 递归搜时整棵跳过的重型目录（用户**显式打了目录名**时不跳 ✓）
FILE_SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.venv', 'venv',
                  'dist', 'build', '.mypy_cache', '.pytest_cache', '.idea',
                  '.vscode', 'site', '.ipynb_checkpoints'}


def _file_row(path: str, name: str, size: int = 0, is_dir: bool = False
              ) -> dict[str, str]:
    """一行候选（`dir: '1'` = 目录 → 前端插入 `@目录/` 继续往下钻 ✓）"""
    row = {'path': path, 'name': name, 'size': str(max(0, int(size)))}
    if is_dir:
        row['dir'] = '1'
    return row


def _dir_of_query(base: str, query: str) -> tuple[str, str]:
    """`build/` → `(基准目录, 目录内要匹配的文字)` ✓

    带 `/` 的 query 视为**路径**：最后一段以前是目录（相对工作区），
    最后一段是目录里还剩下的关键字。目录不存在 / 跑出工作区 → 返回 `('', '')`
    （调用方退回老的「整条路径子串」搜索 ✓）
    """
    text = str(query or '').strip().replace('\\', '/')
    if '/' not in text:
        return '', text
    folder, _, rest = text.rpartition('/')
    folder = folder.strip('/')
    if folder in ('', '.'):
        target = base
    else:
        target = os.path.abspath(os.path.join(base, folder))
    try:
        if os.path.commonpath([base, target]) != base:
            return '', ''
    except ValueError:                                  # 不同盘符等 → 越界 ✗
        return '', ''
    if not os.path.isdir(target):
        return '', ''
    return target, rest


#: 列子目录时跳过的噪声目录（用户**显式打了名字**的目录本身不放这里 ✓）
DIR_NOISE = {'__pycache__', '.git', '.ipynb_checkpoints', 'node_modules',
             '.mypy_cache', '.pytest_cache', '.ruff_cache'}


def _list_under_dir(base: str, target: str, needle: str,
                    limit: int = 60) -> list[dict[str, str]]:
    """在 `target` 目录里找文件（含子目录；**不再跳 build/dist** ✓）

    目录本身也列出来（`dir: '1'`）→ 可以一路 `@minibt/` → `@minibt/desk/` 往下钻 ✓
    """
    needle = str(needle or '').strip().lower()
    rows: list[dict[str, str]] = []
    try:
        for entry in sorted(os.listdir(target)):
            if entry.startswith('.'):
                continue
            full = os.path.join(target, entry)
            rel = os.path.relpath(full, base).replace(os.sep, '/')
            if needle and needle not in rel.lower() and (
                    needle not in entry.lower()):
                continue
            if os.path.isdir(full):
                if entry in DIR_NOISE:
                    continue
                rows.append(_file_row(rel + '/', entry + '/', 0, True))
            else:
                try:
                    size = os.path.getsize(full)
                except OSError:
                    size = 0
                rows.append(_file_row(rel, entry, size))
    except OSError:
        return []
    rows.sort(key=lambda item: (0 if item.get('dir') else 1,
                                len(item['path']), item['path']))
    if len(rows) >= max(1, int(limit)):
        return rows[:max(1, int(limit))]
    # 目录里的文件不够 → 再往子目录递归补（`@minibt/desk/` 也能直接搜到深层文件 ✓）
    for folder, dirs, files in os.walk(target):
        dirs[:] = [item for item in dirs if not item.startswith('.')]
        for entry in files:
            full = os.path.join(folder, entry)
            rel = os.path.relpath(full, base).replace(os.sep, '/')
            if needle and needle not in rel.lower():
                continue
            try:
                size = os.path.getsize(full)
            except OSError:
                size = 0
            if any(item['path'] == rel for item in rows):
                continue
            rows.append(_file_row(rel, entry, size))
            if len(rows) >= max(1, int(limit)):
                break
        if len(rows) >= max(1, int(limit)):
            break
    rows.sort(key=lambda item: (0 if item.get('dir') else 1,
                                len(item['path']), item['path']))
    return rows[:max(1, int(limit))]


def list_project_files(root: str, query: str = '',
                       limit: int = 60) -> list[dict[str, str]]:
    """`@文件` 补全 ✓

    * 不带 `/`：在工作区里按**路径子串**搜文件（跳过重型目录）；
    * 带 `/`（`@build/`、`@minibt/desk/`）：进那个**目录**里找（用户 2026-12-17
      要求：支持当前目录下的路径查找）→ 还支持一路往下钻（目录行 `dir: '1'`）✓
    """
    base = os.path.abspath(str(root or '.'))
    needle = str(query or '').strip().lower().replace('\\', '/')
    top = max(1, int(limit))
    target, rest = _dir_of_query(base, needle)
    if target:
        return _list_under_dir(base, target, rest, top)
    rows: list[dict[str, str]] = []
    for folder, dirs, files in os.walk(base):
        dirs[:] = [item for item in dirs
                   if item not in FILE_SKIP_DIRS and not item.startswith('.')]
        for entry in files:
            full = os.path.join(folder, entry)
            rel = os.path.relpath(full, base).replace(os.sep, '/')
            if needle and needle not in rel.lower():
                continue
            try:
                size = os.path.getsize(full)
            except OSError:
                size = 0
            rows.append(_file_row(rel, entry, size))
            if len(rows) >= 400:
                break
        if len(rows) >= 400:
            break
    rows.sort(key=lambda item: (len(item['path']), item['path']))
    return rows[:top]


#: 附件限制（图片走 OpenAI 兼容的 `image_url`，文本直接内联 ✓）
MAX_ATTACHMENTS = 12
MAX_IMAGE_BYTES = 12 * 1024 * 1024       # 单张 ≤ 12MB（前端会先压缩/分片）
MAX_ATTACH_BYTES = 24 * 1024 * 1024      # 合计 ≤ 24MB（多张压缩后的照片）
MAX_ATTACH_TEXT = 20_000                 # 文本附件最多带 2 万字
IMAGE_MIMES = {'image/png', 'image/jpeg', 'image/jpg', 'image/webp',
               'image/gif', 'image/bmp'}
TEXT_MIMES = {'text/plain', 'text/markdown', 'text/x-python', 'text/csv',
              'application/json', 'application/x-yaml', 'text/yaml',
              'application/javascript', 'text/html', 'text/x-sh'}
#: 文本附件的扩展名（mime 不可靠时按名字判 ✓）
TEXT_EXTS = ('.txt', '.md', '.markdown', '.py', '.json', '.csv', '.log',
             '.yml', '.yaml', '.toml', '.ini', '.cfg', '.ts', '.js', '.html',
             '.css', '.sql', '.sh', '.bat', '.ps1', '.mql', '.pine')


def sanitize_attachments(items: Any) -> list[dict[str, Any]]:
    """把前端传来的附件**统一成后端格式**（超限 / 类型不对 → 丢弃 ✓）

    前端给的是 ``[{name, mime, data}]``：

    * 图片：`data` 是 dataURL 或裸 base64 → 保留 base64（请求时拼 `image_url`）；
    * 文本（.py / .md / .txt / .json / .csv…）：前端发 `text`（或 dataURL 文本）
      → 解码成字符串（便于直接塞进 prompt），最多 `MAX_ATTACH_TEXT` 字；
    * 其它一律跳过，并回一条 `skipped` 说明（模型 / 用户都知道没带上 ✓）。
    """
    out: list[dict[str, Any]] = []
    total = 0
    for raw in list(items or [])[:MAX_ATTACHMENTS]:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get('name') or 'attachment').strip()[:120]
        mime = str(raw.get('mime') or '').strip().lower()
        data = str(raw.get('data') or '')
        text = raw.get('text')
        # dataURL → 拆出 mime + base64
        if data.startswith('data:'):
            head, _, body = data.partition(',')
            meta = head[5:]
            if not mime:
                mime = meta.split(';')[0].strip().lower()
            data = body
        lower_name = name.lower()
        image_ext = lower_name.endswith(('.png', '.jpg', '.jpeg', '.webp',
                                         '.gif', '.bmp'))
        if not mime:
            mime = 'image/png' if image_ext else 'text/plain'
        # ★ 先按**文件内容魔数**识别图片（DeepSeek Flash 等模型也是按内容判断
        #   格式；即便文件名 / MIME 不标准，只要像素数据是图片就收下 ✓）
        raw_bytes = None
        magic_mime = ''
        if data:
            try:
                import base64 as _b64
                raw_bytes = _b64.b64decode(data, validate=False)
                magic_mime = _image_mime(raw_bytes, '', '')
            except Exception:                                # noqa: BLE001
                raw_bytes = None
        is_image = (bool(magic_mime) or mime in IMAGE_MIMES
                    or mime.startswith('image/') or image_ext
                    or str(raw.get('kind') or '') == 'image')
        if is_image:
            try:
                import base64
                body_bytes = (raw_bytes if raw_bytes is not None
                              else base64.b64decode(data, validate=False))
                size = len(body_bytes)
                sniffed = magic_mime or _image_mime(body_bytes, name, mime)
            except Exception:                                # noqa: BLE001 S112
                continue
            if not sniffed or size <= 0 or size > MAX_IMAGE_BYTES:
                continue
            if total + size > MAX_ATTACH_BYTES:
                continue
            total += size
            out.append({
                'name': name, 'mime': sniffed, 'kind': 'image',
                'data': base64.b64encode(body_bytes).decode('ascii'),
                'size': size,
            })
            continue
        # ★ 非图片、也不是文本类型 → **跳过**（别把二进制当文本塞进 prompt ✗）
        if mime not in TEXT_MIMES and not name.lower().endswith(TEXT_EXTS):
            continue
        body = text
        if body is None:
            try:
                import base64
                body = base64.b64decode(data, validate=False).decode(
                    'utf-8', 'replace')
            except Exception:                                # noqa: BLE001
                body = data
        body = str(body or '')
        if not body.strip():
            continue
        body = body[:MAX_ATTACH_TEXT]
        if total + len(body.encode('utf-8', 'replace')) > MAX_ATTACH_BYTES:
            continue
        total += len(body.encode('utf-8', 'replace'))
        out.append({'name': name, 'mime': mime or 'text/plain',
                    'kind': 'text', 'text': body,
                    'size': len(body.encode('utf-8', 'replace'))})
    return out


def describe_attachments(items: list[dict[str, Any]]) -> str:
    """附件清单（拼在文本附件前后，让模型知道有哪些文件 ✓）"""
    rows = [item for item in (items or []) if item]
    if not rows:
        return ''
    lines = ['【附件】']
    for item in rows:
        kind = '图片' if item.get('kind') == 'image' else '文本'
        size = int(item.get('size') or 0)
        lines.append(f'- {item.get("name")}（{kind} · {size // 1024 or 1}KB）')
    return chr(10).join(lines)


#: 看用户消息里明确写出的本地图片路径 / 图片 URL，把图片真的读进来 ✓
_IMAGE_EXT_RE = r'(?:png|jpe?g|webp|gif|bmp)'
_IMAGE_URL_RE = re.compile(
    r"""https?://[^\s<>"'`，,；;：:）)】\]]+?\.(?:png|jpe?g|webp|gif|bmp)"""
    r"""(?:\?[^\s<>"'`，,；;：:）)】\]]*)?""", re.I)
_IMAGE_QUOTED_RE = re.compile(
    r"""["'`]([^"'`\r\n]{1,500}?\.(?:png|jpe?g|webp|gif|bmp))["'`]""",
    re.I)
_IMAGE_PATH_RE = re.compile(
    r"""(?:(?:[A-Za-z]:[\\/])?(?:[^\s<>"'`，,；;：:）)】\]]+[\\/])*)"""
    r"""[^\s<>"'`，,；;：:）)】\]]+?\.(?:png|jpe?g|webp|gif|bmp)""", re.I)

def _image_mime(data: bytes, name: str = '',
                declared: str = '') -> str:
    """按文件头 / 扩展名识别图片 MIME（不信任服务端随便回的 Content-Type）✓"""
    head = data[:16]
    if head.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if head.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if head.startswith((b'GIF87a', b'GIF89a')):
        return 'image/gif'
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'image/webp'
    if head[:2] == b'BM':
        return 'image/bmp'
    ext = os.path.splitext(str(name or ''))[1].lower()
    by_ext = {'.png': 'image/png', '.jpg': 'image/jpeg',
              '.jpeg': 'image/jpeg', '.webp': 'image/webp',
              '.gif': 'image/gif', '.bmp': 'image/bmp'}
    if ext in by_ext:
        return by_ext[ext]
    value = str(declared or '').split(';')[0].strip().lower()
    if value.startswith('image/'):
        return value
    return ''


def _image_attachment_from_bytes(data: bytes, name: str,
                                 declared_mime: str = '') -> dict[str, Any]:
    """字节 → 附件对象（超限 / 不是图片 → 抛 ValueError）✓"""
    if not data:
        raise ValueError('图片为空')
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError(
            f'图片超过 {MAX_IMAGE_BYTES // (1024 * 1024)}MB 上限')
    mime = _image_mime(data, name, declared_mime)
    if not mime:
        raise ValueError('不是支持的图片格式（PNG/JPG/WEBP/GIF/BMP）')
    import base64
    return {'name': os.path.basename(str(name or '')) or 'image.png',
            'mime': mime, 'kind': 'image',
            'data': base64.b64encode(data).decode('ascii'),
            'size': len(data)}


def _fetch_image_url(url: str, timeout: float = 8.0) -> dict[str, Any]:
    """下载图片 URL（限制 MAX_IMAGE_BYTES / 8 秒；只接受 http/https）✓"""
    if not re.match(r'^https?://', url, re.I):
        raise ValueError('只支持 http / https 图片地址')
    request = urllib.request.Request(
        url, headers={'User-Agent': 'Mozilla/5.0 (minibt desk)'})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        declared = ''
        try:
            declared = str(response.headers.get_content_type() or '')
        except Exception:                                        # noqa: BLE001
            declared = ''
        raw = response.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError(
            f'图片超过 {MAX_IMAGE_BYTES // (1024 * 1024)}MB 上限')
    from urllib.parse import urlparse, unquote
    tail = os.path.basename(unquote(urlparse(url).path)) or 'image.png'
    return _image_attachment_from_bytes(raw, tail, declared)


def collect_image_refs(text: str, root: str,
                       existing: list[dict[str, Any]] | None = None,
                       limit: int | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """把用户文字里写出的本地图片路径 / 图片 URL **真正读成图片附件** ✓

    用户 2026-12 反馈：
    * 以前粘贴图片给 `deepseek-flash` 读不到（被误判为纯文本模型限制；
      实际 DeepSeek Flash 支持 JPEG/PNG/GIF/WebP 图片输入）；
    * 在输入框写 `tradingview\2.png` / 图片地址 → 以前只是普通文字，
      模型只能 `dir` 看文件名，看不到像素。

    这里返回 `(items, errors)`：本地路径相对工作区解析（也支持绝对路径 /
    file://），http(s) 图片 URL 下载后转 base64。已有附件会去重，最多补到
    `MAX_ATTACHMENTS` 个。
    """
    source = str(text or '')
    if not source.strip():
        return [], []
    existing = list(existing or [])
    allowed = MAX_ATTACHMENTS - len(existing)
    if limit is not None:
        allowed = min(allowed, max(0, int(limit)))
    if allowed <= 0:
        return [], []
    refs: list[tuple[int, str, bool]] = []
    spans: list[tuple[int, int]] = []
    for match in _IMAGE_URL_RE.finditer(source):
        refs.append((match.start(), match.group(0).strip(), True))
        spans.append(match.span())
    for match in _IMAGE_QUOTED_RE.finditer(source):
        if any(start <= match.start() < end for start, end in spans):
            continue
        refs.append((match.start(), match.group(1).strip(), False))
        spans.append(match.span())
    for match in _IMAGE_PATH_RE.finditer(source):
        if any(start <= match.start() < end for start, end in spans):
            continue
        value = match.group(0).strip().strip('()[]{}<>')
        if not re.search(r'\.' + _IMAGE_EXT_RE + r'$', value, re.I):
            continue
        if re.search(r'https?://$', source[:match.start()], re.I):
            continue
        refs.append((match.start(), value, False))
        spans.append(match.span())
    refs.sort(key=lambda item: item[0])
    seen_names = {str(item.get('name') or '') for item in existing}
    seen_data = {str(item.get('data') or '') for item in existing
                 if item.get('kind') == 'image'}
    items: list[dict[str, Any]] = []
    errors: list[str] = []
    handled: set[str] = set()
    for _pos, ref, is_url in refs:
        if len(items) >= allowed:
            break
        cleaned = ref.strip().strip("\"'`")
        if not cleaned or cleaned in handled:
            continue
        handled.add(cleaned)
        try:
            if is_url or re.match(r'^https?://', cleaned, re.I):
                item = _fetch_image_url(cleaned)
            else:
                path_ref = cleaned
                if re.match(r'^file://', path_ref, re.I):
                    from urllib.parse import urlparse, unquote
                    from urllib.request import url2pathname
                    parsed = urlparse(path_ref)
                    path_ref = url2pathname(unquote(parsed.path))
                    if re.match(r'^/[A-Za-z]:', path_ref):
                        path_ref = path_ref[1:]
                path_ref = os.path.expanduser(path_ref)
                candidates = [path_ref]
                if not os.path.isabs(path_ref):
                    joined = os.path.join(str(root or '.'), path_ref)
                    candidates = [joined, path_ref,
                                  os.path.join(str(root or '.'),
                                               path_ref.replace('\\', '/'))]
                found = next((candidate for candidate in candidates
                              if os.path.isfile(candidate)), '')
                if not found:
                    raise ValueError('文件不存在')
                if os.path.getsize(found) > MAX_IMAGE_BYTES:
                    raise ValueError(
                        f'图片超过 {MAX_IMAGE_BYTES // (1024 * 1024)}MB 上限')
                with open(found, 'rb') as handle:
                    raw = handle.read(MAX_IMAGE_BYTES + 1)
                item = _image_attachment_from_bytes(raw, found)
            if item['data'] in seen_data:
                continue
            base_name = item['name']
            if base_name in seen_names:
                stem, ext = os.path.splitext(base_name)
                index = 2
                while f'{stem} {index}{ext}' in seen_names:
                    index += 1
                item['name'] = f'{stem} {index}{ext}'
            seen_names.add(item['name'])
            seen_data.add(item['data'])
            items.append(item)
        except Exception as error:                               # noqa: BLE001
            errors.append(f'{cleaned}：{error}')
    return items, errors


def read_refs(root: str, refs: list[str]) -> str:
    """把 `@文件` 引用的内容拼成一段（给模型看 ✓）"""
    base = os.path.abspath(str(root or '.'))
    blocks: list[str] = []
    for ref in (refs or [])[:MAX_REFS]:
        try:
            path = _inside(base, ref)
        except ValueError:
            continue
        if not os.path.isfile(path):
            continue
        try:
            body = read_text_smart(path, MAX_REF_CHARS)
        except OSError:
            continue
        blocks.append(f'--- 文件：{ref} ---' + chr(10) + '```'
                      + chr(10) + body + chr(10) + '```')
    return (chr(10) + chr(10)).join(blocks)


def branch_session(session_id: str, upto: int,
                   title: str = '') -> dict[str, Any] | None:
    """从某条消息**分叉**出一个新会话（`upto` = 消息下标，含该条 ✓）

    * 复制 `messages[:upto+1]`；
    * 末尾的 `tool` 消息如果找不到对应的 `assistant.tool_calls`，一起丢掉
      （否则再发消息时服务会报「tool 消息没有前置调用」✗）；
    * usage **不继承**（新会话从 0 开始算，避免花费看起来翻倍 ✓）。
    """
    session = load_session(session_id)
    if session is None:
        return None
    messages = list(session.get('messages') or [])
    try:
        index = int(upto)
    except (TypeError, ValueError):
        index = len(messages) - 1
    index = max(0, min(len(messages) - 1, index))
    cut = messages[:index + 1]
    while cut and str(cut[-1].get('role')) == 'tool':
        cut.pop()
    # assistant 带 tool_calls 但后面没有 tool 结果 → 也去掉（同上）
    if cut and str(cut[-1].get('role')) == 'assistant' and cut[-1].get('tool_calls'):
        cut.pop()
    base_title = str(title or '').strip() or (
        f"{session.get('title') or '会话'} · 分支"
    )
    branch = {
        'id': str(uuid.uuid4())[:8],
        'title': base_title[:60],
        'cwd': session.get('cwd') or os.getcwd(),
        'created': time.time(),
        'updated': time.time(),
        'messages': cut,
        'usage': {},
        'branchOf': session_id,
    }
    save_session(branch)
    return branch


def rewrite_session(session_id: str, upto: Any = None,
                    text: str = '') -> dict[str, Any] | None:
    """从某条用户消息处改写并重新发送（截掉该条及之后的对话）✓

    `upto` 可传消息下标（找不到 user 时向前找最近的 user）；
    保留该条之前的历史，追加新的用户消息。
    """
    session = load_session(session_id)
    if session is None:
        return None
    value = str(text or '').strip()
    if not value:
        return None
    messages = list(session.get('messages') or [])
    try:
        index = int(upto) if upto is not None else len(messages) - 1
    except (TypeError, ValueError):
        index = len(messages) - 1
    if not messages:
        index = -1
    else:
        index = max(0, min(len(messages) - 1, index))
        while index >= 0 and str(messages[index].get('role')) != 'user':
            index -= 1
    cut = messages[:index] if index >= 0 else []
    cut.append({'role': 'user', 'content': value})
    session['messages'] = cut
    session['updated'] = time.time()
    save_session(session)
    return session


def _collect_turn_checkpoints(messages: list[dict[str, Any]],
                              start: int = 0,
                              end: int | None = None) -> list[str]:
    """收集某一轮消息里记录的检查点 id（工具消息 / 文件变更卡片）✓"""
    ids: list[str] = []
    stop = len(messages) if end is None else min(len(messages), end)
    for message in messages[max(0, start):max(0, stop)]:
        cid = str(message.get('checkpoint') or '')
        if cid and cid not in ids:
            ids.append(cid)
        for item in message.get('file_changes') or []:
            cid = str((item or {}).get('checkpoint') or '')
            if cid and cid not in ids:
                ids.append(cid)
    return ids


def undo_turn(session_id: str, index: Any = None,
              since_index: Any = None) -> dict[str, Any] | None:
    """按轮撤销工具副作用（检查点逆序回退）；返回可重做的检查点 ids ✓

    * `since_index`：撤销该消息之后所有工具修改（rewrite 时用）
    * `index`：撤销包含该消息的那一轮（上一个 user 到下一个 user 之间）
    * 都不传：撤销整个会话的检查点
    """
    session = load_session(session_id)
    if session is None:
        return None
    messages = list(session.get('messages') or [])
    start, end = 0, len(messages)
    if since_index is not None:
        try:
            start = max(0, min(len(messages), int(since_index) + 1))
        except (TypeError, ValueError):
            start = 0
    elif index is not None and messages:
        try:
            idx = max(0, min(len(messages) - 1, int(index)))
        except (TypeError, ValueError):
            idx = len(messages) - 1
        start = idx
        while start > 0 and str(messages[start].get('role')) != 'user':
            start -= 1
        if str(messages[start].get('role')) != 'user':
            start = 0
        end = len(messages)
        for pos in range(start + 1, len(messages)):
            if str(messages[pos].get('role')) == 'user':
                end = pos
                break
    ids = _collect_turn_checkpoints(messages, start, end)
    if not ids:
        return {'ok': True, 'session_id': session_id, 'undone': 0,
                'restored': [], 'redo': [], 'ids': []}
    from . import checkpoints as _checkpoints
    root = str(session.get('cwd') or '')
    restored: list[dict[str, Any]] = []
    redo: list[str] = []
    for cid in reversed(ids):
        result = _checkpoints.restore_checkpoint(cid, root=root)
        if not result:
            continue
        restored.append(result)
        new_id = str((result.get('checkpoint') or {}).get('id') or '')
        if new_id:
            redo.append(new_id)
    return {'ok': True, 'session_id': session_id, 'undone': len(restored),
            'restored': restored, 'redo': redo, 'ids': ids}


def redo_turn(session_id: str, checkpoint_ids: list[str],
              root: str = '') -> dict[str, Any]:
    """重做由 `undo_turn` 产生的回退（把 undo 时新建的检查点再回退一次）✓"""
    from . import checkpoints as _checkpoints
    restored: list[dict[str, Any]] = []
    redo: list[str] = []
    for cid in checkpoint_ids or []:
        result = _checkpoints.restore_checkpoint(str(cid), root=root)
        if not result:
            continue
        restored.append(result)
        new_id = str((result.get('checkpoint') or {}).get('id') or '')
        if new_id:
            redo.append(new_id)
    return {'ok': bool(restored), 'session_id': session_id,
            'restored_count': len(restored), 'restored': restored,
            'redo': redo, 'undone': len(restored)}


def delete_session(session_id: str) -> bool:
    try:
        os.remove(_session_path(session_id))
        return True
    except OSError:
        return False


def rename_session(session_id: str, title: str) -> dict[str, Any] | None:
    session = load_session(session_id)
    if session is None:
        return None
    name = str(title or '').strip() or str(session.get('title') or '') or '新会话'
    session['title'] = name[:80]
    session['name'] = session['title']
    save_session(session)
    # ★ 正在跑的 run 手里握着**同一份会话的内存快照** —— 不同步的话
    #   它下一轮 save() 会把旧标题写回磁盘（用户 2026-12-19 ✗）✓
    live = RUNS.get(str(session_id)) if isinstance(RUNS, dict) else None
    snapshot = getattr(live, 'session', None)
    if isinstance(snapshot, dict):
        snapshot['title'] = session['title']
        snapshot['name'] = session['title']
    return session


# ------------------------------------------------------- 会话导入 / 导出
#: 会话文件名里还允许的字符（其余一律剔掉 ✓）
_SAFE_NAME = re.compile(r'[\\/:*?"<>|\r\n\t]+')


def _safe_file_stem(text: str, limit: int = 40) -> str:
    """标题 → 能当文件名的串（Windows 保留字符 / 空白都处理 ✓）"""
    value = _SAFE_NAME.sub(' ', str(text or ''))
    value = ' '.join(value.split())[:limit].strip(' .')
    return value or 'session'


def export_file_name(session: Any) -> str:
    """导出文件名：`标题_id.json`（导入时按内容里的 id 认，名字不影响回导 ✓）"""
    data = session if isinstance(session, dict) else {}
    sid = str(data.get('id') or '')
    title = _safe_file_stem(data.get('title') or data.get('name') or '')
    return f'{title}_{sid}.json' if sid else f'{title}.json'


def _write_session_raw(session: dict[str, Any]) -> str:
    """原子写会话文件（**不**走 `save_session`：不动 updated、不裁剪历史 ✓）"""
    data = dict(session)
    sid = re.sub(r'[^0-9A-Za-z_-]', '', str(data.get('id') or ''))
    if not sid:
        return ''
    data['id'] = sid
    path = _session_path(sid)
    with _SAVE_LOCK:
        for attempt in range(5):
            tmp = f'{path}.{os.getpid()}.{attempt}.tmp'
            try:
                with open(tmp, 'w', encoding='utf-8') as handle:
                    json.dump(data, handle, ensure_ascii=False, indent=1)
                os.replace(tmp, path)
                return path
            except PermissionError:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                time.sleep(0.05 * (attempt + 1))
            except Exception:                                    # noqa: BLE001
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                return ''
    return ''


def export_session_to_file(session_id: str, path: str = '') -> dict[str, Any]:
    """**单个会话 → 单个文件**（跨电脑 / 备份 / 发给同事 ✓）

    `path` 可以是
      * 具体文件（`.../我的会话.json`）→ 就写这个文件；
      * 已有文件夹 → 写 `<文件夹>/标题_id.json`。
    """
    session = load_session(session_id)
    if session is None:
        return {'ok': False, 'error': f'会话不存在：{session_id}'}
    target = os.path.abspath(os.path.expanduser(str(path or '').strip()))
    if not str(path or '').strip():
        return {'ok': False, 'error': '没有指定保存路径'}
    if os.path.isdir(target) or not target.lower().endswith('.json'):
        try:
            os.makedirs(target, exist_ok=True)
        except OSError as error:
            return {'ok': False, 'error': f'建不了目录：{error}'}
        target = os.path.join(target, export_file_name(session))
    else:
        folder = os.path.dirname(target)
        if folder:
            try:
                os.makedirs(folder, exist_ok=True)
            except OSError as error:
                return {'ok': False, 'error': f'建不了目录：{error}'}
    try:
        with open(target, 'w', encoding='utf-8') as handle:
            json.dump(session, handle, ensure_ascii=False, indent=1)
    except OSError as error:
        return {'ok': False, 'error': f'写不了文件：{error}'}
    return {'ok': True, 'id': str(session.get('id') or ''),
            'title': str(session.get('title') or session.get('name') or ''),
            'path': target, 'count': len(session.get('messages') or []),
            'bytes': os.path.getsize(target)}


def export_sessions_to_dir(path: str = '',
                           ids: Any = None) -> dict[str, Any]:
    """**所有会话 → 一个目录**（每个会话一个 `.json`，可直接整目录拷走 ✓）

    `ids` 给了就只导这些（前端按「当前目录 / 全部会话」两种口径传 ✓）。
    """
    folder = os.path.abspath(os.path.expanduser(str(path or '').strip()))
    if not str(path or '').strip():
        return {'ok': False, 'error': '没有指定导出目录'}
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as error:
        return {'ok': False, 'error': f'建不了目录：{error}'}
    # ★ ids=[] 是「一个都不要」；None 才是「全部」（以前空列表会被当全部 ✗）
    wanted = None if ids is None else {str(item) for item in ids if str(item)}
    files: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        names = os.listdir(_ensure_dir())
    except OSError as error:
        return {'ok': False, 'error': f'会话目录读不到：{error}'}
    for name in sorted(names):
        if not name.endswith('.json'):
            continue
        try:
            with open(os.path.join(_ensure_dir(), name),
                      encoding='utf-8') as handle:
                data = json.load(handle)
        except Exception:                                        # noqa: BLE001
            errors.append(name)
            continue
        if not isinstance(data, dict):
            continue
        sid = str(data.get('id') or name[:-5])
        if wanted is not None and sid not in wanted:
            continue
        target = os.path.join(folder, export_file_name(data))
        try:
            with open(target, 'w', encoding='utf-8') as handle:
                json.dump(data, handle, ensure_ascii=False, indent=1)
        except OSError as error:
            errors.append(f'{name}: {error}')
            continue
        files.append({'id': sid,
                      'title': str(data.get('title')
                                   or data.get('name') or ''),
                      'path': target,
                      'count': len(data.get('messages') or [])})
    return {'ok': True, 'path': folder, 'count': len(files),
            'files': files[:200], 'errors': errors[:20]}


def _session_from_pi_jsonl(path: str) -> Optional[dict[str, Any]]:
    """pi 的 `.jsonl` → 我们的会话结构（复用 `pi.parse_pi_session` ✓）"""
    try:
        from . import pi as _pi
    except Exception:                                            # noqa: BLE001
        return None
    parsed = None
    try:
        parsed = _pi.parse_pi_session(path)
    except Exception:                                            # noqa: BLE001
        parsed = None
    if not isinstance(parsed, dict) or not parsed.get('messages'):
        return None
    return {
        'id': str(parsed.get('id') or '')[:12],
        'title': str(parsed.get('name') or 'pi 会话'),
        'name': str(parsed.get('name') or ''),
        'cwd': str(parsed.get('cwd') or ''),
        'created': float(parsed.get('created') or 0),
        'updated': float(parsed.get('modified') or parsed.get('created') or 0),
        'messages': list(parsed.get('messages') or []),
        'usage': {},
        'piPath': str(parsed.get('piPath') or ''),
        'source': 'pi',
        'parentSessionId': str(parsed.get('parentSessionId') or ''),
    }


def import_session_file(path: str, overwrite: Any = None) -> dict[str, Any]:
    """**单个文件 → 会话库**（`.json` 我们的会话 / `.jsonl` pi 的会话都认 ✓）

    `overwrite`：`None`（默认）= 本地没有才导；同 id 且**导入的更旧** → 跳过，
    导入的**更新** → 覆盖（换电脑同步就是这么用 ✓）；`True` = 一律覆盖；
    `False` = 一律跳过。
    """
    source = os.path.abspath(os.path.expanduser(str(path or '').strip()))
    if not os.path.isfile(source):
        return {'ok': False, 'error': f'文件不存在：{path}'}
    try:
        with open(source, encoding='utf-8', errors='replace') as handle:
            text = handle.read()
    except OSError as error:
        return {'ok': False, 'error': f'读不到文件：{error}'}
    data: Any = None
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, dict) and isinstance(data.get('session'), dict):
        data = data['session']
    if not isinstance(data, dict):
        data = _session_from_pi_jsonl(source)
    if not isinstance(data, dict):
        return {'ok': False, 'error': f'不是会话文件：{os.path.basename(source)}'}
    messages = data.get('messages')
    if messages is None:
        messages = []
    if not isinstance(messages, list):
        return {'ok': False, 'error': '会话文件损坏（messages 不是数组）'}
    sid = re.sub(r'[^0-9A-Za-z_-]', '', str(data.get('id') or ''))
    title = str(data.get('title') or data.get('name') or '导入的会话')[:80]
    incoming: dict[str, Any] = dict(data)
    incoming['messages'] = messages
    incoming['title'] = title
    incoming['name'] = str(data.get('name') or title)
    existing = load_session(sid) if sid else None
    status = 'imported'
    if existing is not None:
        force = True if overwrite is None or overwrite is True else False
        if overwrite is None:
            try:
                newer = float(incoming.get('updated') or 0) \
                    > float(existing.get('updated') or 0)
            except (TypeError, ValueError):
                newer = False
            force = bool(newer)
        elif overwrite is False:
            force = False
        if not force:
            return {'ok': True, 'status': 'skipped', 'id': sid,
                    'title': title, 'path': source,
                    'reason': '本地已有同 id 的会话（更新的那份才覆盖）'}
        status = 'overwritten'
    if not sid:
        sid = str(uuid.uuid4())[:8]
    incoming['id'] = sid
    written = _write_session_raw(incoming)
    if not written:
        return {'ok': False, 'error': '写会话文件失败（权限 / 磁盘）'}
    return {'ok': True, 'status': status, 'id': sid, 'title': title,
            'path': source, 'count': len(messages),
            'cwd': str(incoming.get('cwd') or '')}


def import_sessions_from_dir(path: str,
                             overwrite: Any = None) -> dict[str, Any]:
    """**一个目录 → 会话库**（扫目录里的 `*.json` / `*.jsonl` ✓）"""
    folder = os.path.abspath(os.path.expanduser(str(path or '').strip()))
    if not os.path.isdir(folder):
        return {'ok': False, 'error': f'目录不存在：{path}', 'count': 0}
    try:
        names = sorted(os.listdir(folder))
    except OSError as error:
        return {'ok': False, 'error': f'目录读不到：{error}', 'count': 0}
    imported: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    errors: list[str] = []
    for name in names:
        if name.startswith('_') or name.startswith('.'):
            continue
        if not name.lower().endswith(('.json', '.jsonl')):
            continue
        result = import_session_file(os.path.join(folder, name),
                                     overwrite=overwrite)
        if not result.get('ok'):
            errors.append(f"{name}: {result.get('error')}")
            continue
        row = {'id': result.get('id'), 'title': result.get('title'),
               'status': result.get('status')}
        if result.get('status') == 'skipped':
            skipped.append(row)
        else:
            imported.append(row)
    return {'ok': True, 'path': folder, 'count': len(imported),
            'imported': imported[:200], 'skipped': skipped[:200],
            'errors': errors[:20]}


#: 典型「UTF-8 被当 GBK 解」的乱码字（出现越多说明选错了编码 ✓）
MOJIBAKE_CHARS = '锛銆涓鏄鈥馃鏂鍜鎴璇鍦鍑鍏鍗鍙鍛'


def _decode_one(chunk: bytes) -> str:
    """解一行：候选编码 + 二次解码修复，挑「最不像乱码」的那个 ✓"""
    if not chunk:
        return ''
    best: tuple | None = None
    for codec in ('utf-8', 'gbk', 'gb18030', 'big5'):
        try:
            text = chunk.decode(codec)
        except (UnicodeDecodeError, LookupError):
            continue
        candidates = [text]
        # 「UTF-8 字节被当 GBK 解」→ 编回 GBK 再按 UTF-8 解一次就复原了 ✓
        try:
            repaired = text.encode('gbk', 'ignore').decode('utf-8', 'ignore')
            if repaired and repaired != text:
                candidates.append(repaired)
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        for candidate in candidates:
            score = candidate.count('\ufffd') * 5 + sum(
                candidate.count(char) for char in MOJIBAKE_CHARS)
            if best is None or score < best[0]:
                best = (score, candidate)
        if best is not None and best[0] == 0:
            break
    if best is None:
        return chunk.decode('utf-8', 'replace')
    return best[1]


def decode_bytes(data: bytes) -> str:
    """把子进程 / 文件字节解码成文字（**按行**，混合编码也能各解各的 ✓）

    Windows 的 `cmd` / `dir` / 老脚本是 **CP936(GBK)**，而设了
    `PYTHONIOENCODING=utf-8` 的 python 输出又是 UTF-8 —— 同一条命令里混着两种，
    整块解码必然坏一半（用户 2026-11-08 实测 ✗）。
    """
    if not data:
        return ''
    raw = data.replace(b'\r\n', b'\n')
    if b'\n' not in raw:
        return _decode_one(raw)
    return '\n'.join(_decode_one(line) for line in raw.split(b'\n'))


def read_text_smart(path: str, limit: int = MAX_READ_BYTES) -> str:
    """读文本文件：自动 UTF-8 / GBK（中文源码常见）→ 前 `limit` 字节 ✓"""
    with open(path, 'rb') as handle:
        return decode_bytes(handle.read(limit))


# ---------------------------------------------------------------- 工具执行
def _kill_process_tree(proc: subprocess.Popen) -> None:
    """超时：杀**整棵进程树**（Windows 用 taskkill /T；POSIX 杀进程组）✓

    以前 `subprocess.run(..., capture_output=True, timeout=15)` 只杀外层 cmd，
    后台 `start /b` / 子进程还持有 stdout 管道 → communicate() 继续等 EOF，
    PI 工具就永远停在「执行中…」（用户实测挂了 40+ 分钟 ✗）。
    """
    if proc is None:
        return
    try:
        if os.name == 'nt':
            killer = subprocess.Popen(
                ['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            try:
                killer.wait(timeout=5)
            except Exception:                                    # noqa: BLE001
                try:
                    killer.kill()
                except Exception:                                # noqa: BLE001
                    ...
            return
        import signal as _signal
        try:
            os.killpg(os.getpgid(proc.pid), _signal.SIGKILL)
        except Exception:                                        # noqa: BLE001
            proc.kill()
    except Exception:                                            # noqa: BLE001
        try:
            proc.kill()
        except Exception:                                        # noqa: BLE001
            ...


def _run_command_capture(command: str, cwd: str, env: dict[str, str],
                         limit: float) -> tuple[bytes, int, bool]:
    """执行 shell 命令 → `(原始输出, 退出码, 是否超时)` ✓

    ★ 输出重定向到**临时文件**而不是 `subprocess.PIPE`：
      即使命令用 `start /b` 起了后台子进程并继承了 stdout，管道也不会
      被它们一直占着导致父进程读不到 EOF / 卡死 ✓；
      超时则杀整棵进程树（`taskkill /T` / `killpg`）。
    """
    import tempfile
    fd, out_path = tempfile.mkstemp(prefix='minibt-cmd-', suffix='.log')
    os.close(fd)
    raw = b''
    code = 0
    timed_out = False
    try:
        with open(out_path, 'wb') as out_handle:
            kwargs: dict[str, Any] = {
                'shell': True,
                'cwd': cwd,
                'stdin': subprocess.DEVNULL,
                'stdout': out_handle,
                'stderr': subprocess.STDOUT,
                'env': env,
            }
            if os.name == 'nt':
                kwargs['creationflags'] = getattr(
                    subprocess, 'CREATE_NO_WINDOW', 0)
            else:
                kwargs['start_new_session'] = True
            proc = subprocess.Popen(command, **kwargs)
            try:
                code = int(proc.wait(timeout=limit))
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_process_tree(proc)
                try:
                    code = int(proc.wait(timeout=5))
                except Exception:                                # noqa: BLE001
                    code = proc.poll() if proc.poll() is not None else -1
        try:
            with open(out_path, 'rb') as handle:
                raw = handle.read()
        except OSError:
            raw = b''
    finally:
        try:
            os.remove(out_path)
        except OSError:
            # Windows 下后台子进程可能还持有临时文件句柄 → 留给系统清理 ✓
            ...
    return raw, code, timed_out


def _inside(root: str, path: str) -> str:
    """把相对路径解析成绝对路径，并确保在 `root` 内（防 `../..` ✗）"""
    base = os.path.abspath(root)
    target = os.path.abspath(os.path.join(base, str(path or '.')))
    if target != base and not target.startswith(base + os.sep):
        raise ValueError(f'路径超出工作区：{path}')
    return target


def run_tool(name: str, args: dict[str, Any], root: str,
             limits: dict[str, Any] | None = None,
             desk=None, session: str = '') -> str:
    """执行一个工具，返回给模型的文本结果（出错也返回文本 ✓）

    `limits`（模型对话框 → 高级）可以覆盖：`timeout` 命令超时、
    `output` 工具输出上限、`read` 单文件读取上限 ✓
    """
    limits = limits or {}
    # ★ `desk_*` 工具直接交给工具桥（同进程调 desk 的既有方法 ✓）
    if name.startswith('desk_') and _desk_tools is not None:
        return _desk_tools.call(name, args if isinstance(args, dict) else {},
                                desk, session)
    # ★ 外部 MCP server 的工具（`mcp__<server>__<tool>`）✓
    if name.startswith('mcp__'):
        try:
            from . import mcp_client
            return mcp_client.call_tool(
                name, args if isinstance(args, dict) else {})
        except Exception as error:                            # noqa: BLE001
            return f'外部 MCP 调用失败：{type(error).__name__}: {error}'
    try:
        timeout = float(limits.get('timeout') or COMMAND_TIMEOUT)
    except (TypeError, ValueError):
        timeout = COMMAND_TIMEOUT
    # ★ 0 = 无限制（用户 2026-11：8000 字符对长输出不够用）
    output_limit = tool_output_limit(limits.get('output'))
    try:
        read_limit = int(limits.get('read') or MAX_READ_BYTES)
    except (TypeError, ValueError):
        read_limit = MAX_READ_BYTES
    try:
        if name == 'list_dir':
            folder = _inside(root, args.get('path') or '.')
            rows = []
            for entry in sorted(os.listdir(folder))[:200]:
                full = os.path.join(folder, entry)
                rows.append(f'{entry}/' if os.path.isdir(full) else entry)
            return '\n'.join(rows) or '（空目录）'
        if name == 'read_file':
            path = _inside(root, args.get('path') or '')
            try:
                with open(path, 'rb') as handle:
                    head = handle.read(32)
                if _image_mime(head, path):
                    size = os.path.getsize(path)
                    if size <= 0 or size > MAX_IMAGE_BYTES:
                        return (f'图片太大（{size} 字节，上限 '
                                f'{MAX_IMAGE_BYTES // (1024 * 1024)}MB）')
                    return json.dumps({
                        'ok': True, 'image_path': path,
                        'name': os.path.basename(path), 'size': size,
                        'note': '这是一个图片文件，已作为图片附件发送给模型',
                    }, ensure_ascii=False)
            except OSError:
                pass
            return read_text_smart(path, read_limit)
        if name == 'grep':
            pattern = str(args.get('pattern') or '')
            if not pattern:
                return '（pattern 为空）'
            regex = re.compile(pattern)
            folder = _inside(root, args.get('path') or '.')
            rows: list[str] = []
            for base, dirs, files in os.walk(folder):
                # ★ 跳过缓存 / 依赖目录（`.pyc` 读出来全是乱码 ✗）
                dirs[:] = [item for item in dirs
                           if item not in SKIP_DIRS
                           and not item.startswith('.')]
                for entry in files:
                    full = os.path.join(base, entry)
                    try:
                        with open(full, 'rb') as handle:
                            raw = handle.read(read_limit)
                    except OSError:
                        continue
                    if b'\x00' in raw[:2048]:        # 二进制文件 → 跳过 ✓
                        continue
                    text = decode_bytes(raw)
                    for number, line in enumerate(text.splitlines(), 1):
                        if regex.search(line):
                            rows.append(
                                f'{os.path.relpath(full, root)}:'
                                f'{number}: {line.strip()[:160]}')
                            if len(rows) >= 80:
                                return '\n'.join(rows)
            return '\n'.join(rows) or '（没有匹配）'
        if name == 'write_file':
            path = _inside(root, args.get('path') or '')
            content = str(args.get('content') or '')
            if len(content.encode('utf-8')) > MAX_FILE_BYTES:
                return '文件太大（>200KB），拒绝写入'
            os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write(content)
            return f'已写入 {os.path.relpath(path, root)}（{len(content)} 字）'
        if name == 'run_command':
            command = str(args.get('command') or '')
            limit = float(args.get('timeout') or timeout)
            limit = max(1.0, min(timeout, limit))
            env = dict(os.environ)
            env.setdefault('PYTHONIOENCODING', 'utf-8')
            raw_out, code, timed_out = _run_command_capture(
                command, os.path.abspath(root), env, limit)
            out = decode_bytes(raw_out or b'')
            if timed_out:
                stamp = f'{limit:g}'
                body = f'命令超时（>{stamp} 秒）'
                if out.strip():
                    body += chr(10) + out.rstrip()
            else:
                body = out or f'（无输出，退出码 {code}）'
            # ★ 0 = 不截断（`[:0]` 会变空字符串 ✗ → 必须判一下）
            return body[:output_limit] if output_limit > 0 else body
        return f'未知工具：{name}'
    except subprocess.TimeoutExpired:
        return '命令超时（>25 秒）'
    except Exception as error:                                   # noqa: BLE001
        return f'工具执行失败：{type(error).__name__}: {error}'


# ---------------------------------------------------------------- 模型调用
#: 发 PI 请求前的「可用内存」下限（MB）：低于它就**不发了**，直接给提示 ✓
#: ★ 2026-12-26：内存/页面文件吃紧时 native 崩溃（access violation）更容易发生
#:   → 宁可让用户关掉些程序再点重试。设为 0 / 负数 = 关掉这道闸。
MIN_FREE_MEMORY_MB = 800


def _min_free_memory_mb() -> int:
    raw = os.environ.get('MINIBT_DESK_PI_MIN_FREE_MB')
    if raw is not None and str(raw).strip() != '':
        try:
            return int(float(raw))
        except (TypeError, ValueError):
            ...
    return int(MIN_FREE_MEMORY_MB)


#: 流式请求的**子进程**脚本（`agent_stream.py`；测试可替换成「会崩的假脚本」✓）
STREAM_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'agent_stream.py')
#: 子进程「硬超时」= urllib 超时 + 这段宽限（到点强杀，父进程绝不死等 ✓）
STREAM_GRACE = 45.0


def _post_stream(url: str, payload: dict[str, Any], key: str,
                 on_delta, timeout: float = 180.0,
                 on_thinking=None, should_stop=None,
                 check_memory: bool = True) -> dict[str, Any]:
    """POST `/chat/completions`（stream: true）→ 通过 `on_delta` 逐片段回调 ✓

    ★ 2026-12-26：**HTTPS 请求挪进子进程**（`agent_stream.py`）——
      `fatal.log` 里 3 次 `Windows fatal exception: access violation` 全在
      PI 发请求的 `ssl.send`（native OpenSSL）→ Python 抓不到、desk 直接消失 ✗。
      现在子进程崩了父进程还在：这里拿不到结果文件就返回 `ok: False`
      （错误文案：`PI 请求进程异常退出（退出码 N）`）→ 上层照常提示 / 重试 ✓
    """
    import subprocess as _subprocess
    import time as _time

    # ★ 内存闸：可用内存不足 → 不发请求（内存紧张时最容易 native 崩溃 ✓）
    if check_memory:
        limit = _min_free_memory_mb()
        if limit > 0:
            try:
                from . import diagnostics as _diag
                free = _diag.free_memory_mb()
            except Exception:                                    # noqa: BLE001
                free = None
            if free is not None and free < limit:
                return {
                    'ok': False,
                    'error': f'可用内存只有 {free} MB（低于 {limit} MB）'
                             '→ 已暂停 PI 请求（内存紧张时发请求容易闪退）'
                             '—— 关掉其它程序后点「重试」即可',
                    'low_memory': True,
                }

    body = json.dumps(payload, ensure_ascii=False)
    headers = {'Content-Type': 'application/json',
               'Accept': 'text/event-stream'}
    if key:
        headers['Authorization'] = f'Bearer {key}'
    config = {'url': url, 'headers': headers, 'body': body,
              'timeout': float(timeout)}
    content: list[str] = []
    thinking: list[str] = []
    kwargs: dict[str, Any] = {
        'stdin': _subprocess.PIPE, 'stdout': _subprocess.PIPE,
        'stderr': _subprocess.DEVNULL,
    }
    if os.name == 'nt':
        kwargs['creationflags'] = getattr(_subprocess, 'CREATE_NO_WINDOW', 0)
    script = STREAM_SCRIPT
    try:
        proc = _subprocess.Popen(
            [sys.executable, '-u', script], **kwargs)
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'请求失败：起不来子进程（{error!r}）'}
    deadline = _time.monotonic() + float(timeout) + STREAM_GRACE
    result: dict[str, Any] | None = None
    failure = ''
    try:
        try:
            assert proc.stdin is not None
            proc.stdin.write(json.dumps(config, ensure_ascii=False).encode(
                'utf-8') + b'\n')
            proc.stdin.flush()
            proc.stdin.close()
        except Exception:                                        # noqa: BLE001
            ...
        assert proc.stdout is not None
        while True:
            if should_stop is not None:
                try:
                    stop = bool(should_stop())
                except Exception:                                # noqa: BLE001
                    stop = False
                if stop:
                    break                       # 用户点了停止 → 强杀子进程 ✓
            if _time.monotonic() > deadline:
                failure = f'请求超时（>{round(float(timeout))}s）'
                break
            raw = proc.stdout.readline()
            if not raw:
                break                           # 子进程结束（正常 / 崩溃）
            line = raw.decode('utf-8', 'replace').strip()
            if not line or not line.startswith('{'):
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = str(event.get('t') or '')
            if kind == 'c':
                piece = str(event.get('v') or '')
                if piece:
                    content.append(piece)
                    on_delta(piece)
            elif kind == 'k':
                thought = str(event.get('v') or '')
                if thought:
                    thinking.append(thought)
                    if on_thinking:
                        on_thinking(thought)
            elif kind == 'e':
                failure = str(event.get('error') or '请求失败')
            elif kind == 'd' and isinstance(event.get('r'), dict):
                result = dict(event['r'])
    finally:
        try:
            if proc.poll() is None:
                if should_stop is not None and should_stop():
                    ...                          # 用户停止 → 下面 kill
                proc.kill()
        except Exception:                                        # noqa: BLE001
            ...
        try:
            proc.wait(timeout=3)
        except Exception:                                        # noqa: BLE001
            ...
    if result is not None and result.get('ok'):
        return result
    if failure:
        return {'ok': False, 'error': failure}
    code = proc.returncode
    if content or thinking:
        # 已经拿到部分内容（用户点停止 / 连接中途断）→ 当成功返回已收到的 ✓
        return {'ok': True, 'content': ''.join(content),
                'finish': 'stopped', 'thinking': ''.join(thinking),
                'usage': {}, 'tool_calls': []}
    # ★ 子进程**非 0 退出**（native 崩溃就是这种）→ 父进程活着，报一条清楚的话 ✓
    return {'ok': False,
            'error': f'PI 请求进程异常退出（退出码 {code}）'
                     f'{"：native 崩溃（access violation 之类）" if code not in (0, None) else ""}'
                     f' —— 日志见 ~/.minibt/crash/fatal.log'}


def ping(config: dict[str, Any], timeout: float = 20.0) -> dict[str, Any]:
    """「测试连接」：最小请求（1 token），把错误原样带回来 ✓

    只验证 **地址 + Key + 模型名** 能不能用，不产生真实对话 ✓
    """
    import time as _time

    base = str(config.get('base') or DEFAULT_BASE).rstrip('/')
    key = str(config.get('key') or '')
    if not key and not re.search(r'(127\.0\.0\.1|localhost)', base):
        return {'ok': False, 'base': base, 'model': config.get('model'),
                'error': '还没填 API Key'}
    started = _time.time()
    reply = _post_stream(
        base + '/chat/completions',
        {'model': config.get('model') or DEFAULT_MODEL,
         'messages': [{'role': 'user', 'content': 'ping'}],
         'stream': True, 'max_tokens': 1, 'temperature': 0},
        key, lambda _piece: None, timeout, check_memory=False)
    elapsed = int((_time.time() - started) * 1000)
    if not reply.get('ok'):
        return {'ok': False, 'base': base, 'model': config.get('model'),
                'error': str(reply.get('error') or '连接失败'), 'ms': elapsed}
    return {'ok': True, 'base': base, 'model': config.get('model'),
            'ms': elapsed, 'tokens': (reply.get('usage') or {}).get(
                'total_tokens') or 0}


#: 可重试的「网络抖动」特征（DNS / 连接被重置 / 超时 / 限流 / 5xx）✓
TRANSIENT_NET_HINTS = (
    'getaddrinfo failed', 'errno 11001', 'errno -2', 'errno -3', 'errno 11004',
    'name or service not known', 'temporary failure in name resolution',
    'nodename nor servname', 'no address associated',
    'connection reset', 'connectionreset', 'connection aborted',
    'connection refused', 'connectionrefused',
    'connectionerror', 'remotedisconnected', 'broken pipe',
    'timed out', 'timeouterror', 'unexpected eof', 'incompleteread',
    'ssleoferror', 'temporarily unavailable', 'network is unreachable',
    'http 429', 'http 500', 'http 502', 'http 503', 'http 504',
)
#: 网络抖动时最多重试几次、每次等多久（秒）✓
NET_RETRY_DELAYS = (1.5, 3.0, 6.0)


def is_transient_net_error(message: Any) -> bool:
    """这次失败是不是「网络抖了一下」（值得自动重试 ✓）

    用户 2026-12-26：PI 会话中途报
    `连不上接口：[Errno 11001] getaddrinfo failed`（DNS 解析抖了一下）→
    以前整轮直接断掉（上下文还没满 ✗）→ 这类错误应该重试而不是把会话打断 ✓
    """
    text = str(message or '')
    if not text:
        return False
    lower = text.lower()
    for hint in TRANSIENT_NET_HINTS:
        if hint in lower:
            return True
    return False


def short_net_error(message: Any, limit: int = 60) -> str:
    """错误短文案（给界面提示用；去掉 `连不上接口：` 前缀 + 截断）✓"""
    text = str(message or '').strip()
    for prefix in ('连不上接口：', '连不上接口:', '请求失败：', '请求失败:'):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    text = ' '.join(text.split())
    if len(text) > limit:
        text = text[:limit - 1] + '…'
    return text


def chat_once(config: dict[str, Any], messages: list[dict[str, Any]],
              on_delta=None, tools: list[dict[str, Any]] | None = None,
              timeout: float = 180.0,
              max_tokens: int | None = None,
              temperature: float = 0.2,
              on_thinking=None, should_stop=None) -> dict[str, Any]:
    """单次调用（流式）；`tools` 非空时带函数定义 ✓"""
    if not config.get('key') and 'localhost' not in config.get('base', '') \
            and '127.0.0.1' not in config.get('base', ''):
        return {'ok': False,
                'error': '还没配置 API Key：设置 → AI 助手 → API Key'
                         '（或环境变量 MINIBT_AI_KEY）'}
    payload: dict[str, Any] = {
        'model': config.get('model') or DEFAULT_MODEL,
        'messages': messages,
        'stream': True,
        'temperature': float(temperature),
        # 让服务在最后一块回 usage（拿不到就本地粗估 ✓）
        'stream_options': {'include_usage': True},
    }
    if max_tokens:
        payload['max_tokens'] = int(max_tokens)
    if tools:
        payload['tools'] = tools
        payload['tool_choice'] = 'auto'
    url = str(config.get('base') or DEFAULT_BASE).rstrip(
        '/') + '/chat/completions'
    reply = _post_stream(url, payload, str(config.get('key') or ''),
                         on_delta or (lambda _piece: None), timeout,
                         on_thinking=on_thinking, should_stop=should_stop)
    if not reply.get('ok'):
        error = str(reply.get('error') or '')
        # ★ reasoning_content 相关的 400 不是 stream_options 引起的 →
        #   别白白多打一次（由 AgentRun 的阶梯自愈去处理 ✓）
        reasoning_error = (needs_reasoning_passback(error)
                           or needs_reasoning_drop(error))
        # 老 / 精简版服务可能不认 `stream_options` → 去掉再试一次 ✓
        if not reasoning_error and ('stream_options' in error
                                    or 'HTTP 400' in error):
            payload.pop('stream_options', None)
            reply = _post_stream(url, payload, str(config.get('key') or ''),
                                 on_delta or (lambda _piece: None), timeout,
                                 on_thinking=on_thinking,
                                 should_stop=should_stop)
    return reply


class AgentRun:
    """一次「发送」的完整流程（后台线程跑，支持中断 ✓）"""

    def __init__(self, desk, session: dict[str, Any], config: dict[str, Any],
                 text: str, reuse_last_user: bool = False,
                 refs: list[str] | None = None,
                 attachments: list[dict[str, Any]] | None = None,
                 event_type: str = 'ai_event') -> None:
        self.desk = desk
        self.session = session
        self.config = config
        self.text = text
        self.cancelled = False
        self.reuse_last_user = bool(reuse_last_user)
        #: 补丁类型（PI 页用 `pi_event`，内置 AI 页用 `ai_event` ✓）
        self.event_type = str(event_type or 'ai_event')
        #: 事件传给前端的长度上限（设置 → PI 助手）✓
        try:
            args_limit = int(config.get('eventArgsLimit')
                             or TOOL_EVENT_ARGS_LIMIT)
        except (TypeError, ValueError):
            args_limit = TOOL_EVENT_ARGS_LIMIT
        try:
            text_limit = int(config.get('eventTextLimit')
                             or TOOL_EVENT_TEXT_LIMIT)
        except (TypeError, ValueError):
            text_limit = TOOL_EVENT_TEXT_LIMIT
        self.event_args_limit = max(1000, min(200000, args_limit))
        self.event_text_limit = max(5000, min(1000000, text_limit))
        #: 这一趟 `_ask_model` 是不是已经吐出过 delta（吐过就不能重试，
        #: 否则重试会把同一段文字再推一遍 → 界面上翻倍 ✗）
        self._ask_streamed = False
        #: 工具限制（模型对话框「高级」→ `models.json.limits`）✓
        self.limits = {
            'timeout': config.get('timeout') or COMMAND_TIMEOUT,
            # ★ 0 = 无限制（不能用 `or` —— 0 会被当成没设 ✗）
            'output': tool_output_limit(config.get('maxOutput')),
            'read': config.get('maxRead') or MAX_READ_BYTES,
        }
        self.refs = list(refs or [])
        # ★ 附件（图片 / 文本）：界面显示 + 请求时转 content parts ✓
        self.attachments = sanitize_attachments(attachments or [])
        self.session_id = str(session.get('id') or '')
        self.root = str(session.get('cwd') or os.getcwd())
        #: 本次运行 id（D2 用量统计按 run 分组 ✓）
        self.run_id = f'run_{uuid.uuid4().hex[:12]}'
        self.usage_turn = 0
        # ★ 会话级选项（模型 / 强度 / 权限 / 压缩 / 技能）✓
        self.options = dict(session.get('options') or {})
        # ★ thinking 模式的模型（DeepSeek v3.2 thinking 等）要求把思考原样回传成
        #   `reasoning_content`，不然直接 HTTP 400（用户 2026-12-19 实测）→
        #   命中过一次就记住（session.options）✓
        #   **第二轮修**：`reasoning_mode` 4 档 + 没显式定过就按上下文自动挑 ✓
        stored_mode = self.options.get('reasoning_mode')
        if stored_mode is None:
            stored_mode = ('tools' if self.options.get('send_reasoning') is True
                           else '')
        self.reasoning_mode = (reasoning_mode_of(stored_mode)
                               if stored_mode else '')
        #: 会话里**显式**定过哪一档（'' = 自动挑 ✓）
        self.reasoning_locked = bool(stored_mode)
        self.send_reasoning = self.reasoning_mode not in ('', 'off')
        # ★ 执行中用户又发了消息 → 追加到**这一轮**（不重启 ✓）
        self.pending: list[str] = []
        self._pending_lock = threading.Lock()
        #: 这一轮是否已经彻底结束（结束后再插话就要排队 ✓）
        self.finished = False
        #: 本轮回答期间成功写入的文件（回答完成后渲染 Trae 风格「N 个文件已更改」卡片）✓
        self.file_changes: list[dict[str, Any]] = []

    def append_user(self, text: str) -> bool:
        """执行中追加一句用户消息（下一轮工具调用后就会带上 ✓）"""
        value = str(text or '').strip()
        if not value or getattr(self, 'finished', False):
            return False
        with self._pending_lock:
            self.pending.append(value)
        return True

    def reasoning_for(self, messages: list[dict[str, Any]]) -> str:
        """这一趟用哪一档 reasoning 策略（没显式定过就按上下文自动挑 ✓）"""
        if self.reasoning_mode:
            return self.reasoning_mode
        return default_reasoning_mode(messages)

    def set_reasoning_mode(self, mode: Any) -> str:
        """换一档 reasoning_content 策略（并记住到会话，下次直接用 ✓）"""
        value = reasoning_mode_of(mode)
        self.reasoning_mode = value
        self.reasoning_locked = True
        self.send_reasoning = value != 'off'
        self.options['reasoning_mode'] = value
        self.options['send_reasoning'] = self.send_reasoning
        block = self.session.setdefault('options', {})
        block['reasoning_mode'] = value
        block['send_reasoning'] = self.send_reasoning
        return value

    def _ask_model(self, messages: list[dict[str, Any]], tools,
                   effort: dict[str, Any], reasoning: Any) -> dict[str, Any]:
        """调一次模型；`reasoning` 见 `REASONING_MODES`
        （thinking 模式不回传 → 400 ✓）"""
        self._ask_streamed = False

        def _delta(piece: str) -> None:
            # ★ 只要吐过一个字，这一趟就算「已开始回答」→ 不许重试（会重复 ✗）
            self._ask_streamed = True
            self.push({'event': 'delta', 'text': piece})

        return chat_once(self.config, api_messages(messages, reasoning),
                         on_delta=_delta,
                         on_thinking=lambda piece:
                         self.push({'event': 'thinking', 'text': piece}),
                         tools=tools,
                         max_tokens=int(effort['max_tokens']),
                         temperature=float(effort['temperature']),
                         should_stop=lambda: bool(self.cancelled))

    def _retry_transient_net(self, messages: list[dict[str, Any]], tools,
                             effort: dict[str, Any],
                             reasoning: Any, error: Any) -> dict[str, Any]:
        """模型调用遇到**网络抖动** → 退避重试（默认 3 次）✓

        用户 2026-12-26：`连不上接口：[Errno 11001] getaddrinfo failed`
        直接把整轮打断 ✗。这里只在**这一趟还没吐出任何内容**时重试
        （已经流式输出过 → 重试会把那段文字再推一遍，界面上翻倍 ✗）。
        """
        reply = {'ok': False, 'error': str(error or '请求失败')}
        if not is_transient_net_error(reply['error']):
            return reply
        if getattr(self, '_ask_streamed', False):
            # ★ 这一趟已经吐过内容 → 不重试（重试会把那段文字再推一遍 ✗）
            return reply
        delays = NET_RETRY_DELAYS
        total = len(delays)
        for index, delay in enumerate(delays):
            if self.cancelled:
                return reply
            self.push({'event': 'appended',
                       'text': f"网络抖动（{short_net_error(reply['error'])}）"
                               f"，{delay:g} 秒后自动重试 {index + 1}/{total}…"})
            # 小步 sleep：用户按「停止」要能立刻收手 ✓
            waited = 0.0
            while waited < delay and not self.cancelled:
                time.sleep(0.2)
                waited += 0.2
            if self.cancelled:
                return reply
            reply = self._ask_model(messages, tools, effort, reasoning)
            if reply.get('ok'):
                self.push({'event': 'appended',
                           'text': '已重新连上，继续这一轮 ✓'})
                return reply
            if self._ask_streamed:
                return reply                     # 已经吐出内容 → 不重试 ✓
            reply['error'] = str(reply.get('error') or '')
            if not is_transient_net_error(reply['error']):
                return reply
        # 重试都用完了 → 给一句说人话的解释（还是走 error 事件 ✓）
        reply['error'] = (f"{reply.get('error') or '请求失败'}"
                          f"（已自动重试 {total} 次仍未连上：检查网络 / DNS / 代理）")
        return reply

    def _drain_pending(self, messages: list[dict[str, Any]]) -> None:
        """把排队中的用户消息并入上下文（进循环前 / 每轮工具后 ✓）"""
        with self._pending_lock:
            rows, self.pending = self.pending, []
        for text in rows:
            messages.append({'role': 'user', 'content': text})
            self.push({'event': 'user', 'text': text})
            self.save(messages)

    # ------------------------------------------------------------ 补丁
    def push(self, payload: dict[str, Any]) -> None:
        try:
            self.desk.push({'type': self.event_type,
                            'id': self.session_id, **payload})
        except Exception:                                        # noqa: BLE001
            ...

    # -------------------------------------------------- 文件变更摘要（聊天卡片）
    def _workspace_relative(self, path: str) -> str:
        try:
            rel = os.path.relpath(path, self.root)
            if rel and not rel.startswith('..'):
                if os.name == 'nt':
                    return '.\\' + rel.replace('/', '\\')
                return './' + rel.replace(os.sep, '/')
        except (OSError, ValueError):
            ...
        return path

    def _record_file_change(self, path: str,
                            checkpoint: dict[str, Any] | None = None,
                            before_text: str = '',
                            after_text: str = '',
                            added: int | None = None,
                            removed: int | None = None) -> None:
        target = str(path or '')
        if not target:
            return
        meta = checkpoint or {}
        added = int(added if added is not None
                    else (meta.get('added') or 0))
        removed = int(removed if removed is not None
                      else (meta.get('removed') or 0))
        if not meta and after_text and added is None and removed is None:
            try:
                from . import checkpoints as _checkpoints
                stats = _checkpoints.preview_stats(
                    before_text or None, after_text)
                added = int(stats.get('added') or 0)
                removed = int(stats.get('removed') or 0)
            except Exception:                                # noqa: BLE001
                ...
        try:
            line = _agent_follow.first_changed_line(
                str(before_text or ''), str(after_text or ''))
        except Exception:                                    # noqa: BLE001
            line = 0
        entry = {
            'path': target,
            'name': os.path.basename(target),
            'relative': self._workspace_relative(target),
            'added': added,
            'removed': removed,
            'line': max(0, line),
            'checkpoint': str(meta.get('id') or ''),
        }
        key = os.path.normcase(os.path.abspath(target))
        for existing in self.file_changes:
            if os.path.normcase(os.path.abspath(
                    str(existing.get('path') or ''))) != key:
                continue
            existing['added'] = int(existing.get('added') or 0) + added
            existing['removed'] = int(existing.get('removed') or 0) + removed
            existing['line'] = entry['line']
            existing['relative'] = entry['relative']
            existing['name'] = entry['name']
            if entry['checkpoint']:
                existing['checkpoint'] = entry['checkpoint']
            return
        self.file_changes.append(entry)

    # -------------------------------------------------- 命令改了哪些文件
    def workspace_snapshot(self) -> dict:
        """工作区快照：`{normpath: (mtime_ns, size, lines, 原路径)}` ✓

        回合开始时拍一次，结束时再拍一次对比 → 「`run_command` 里跑脚本改的
        文件」也能进「N 个文件已更改」卡片 ✓
        """
        rows: dict[str, tuple] = {}
        root = str(self.root or '')
        if not root or not os.path.isdir(root):
            return rows
        skip_abs = _ws_skip_abs_dirs()
        skip_files = _ws_skip_abs_files()
        for folder, dirs, files in os.walk(root):
            kept = []
            for item in dirs:
                if item in WS_SKIP_DIRS or item.startswith('.'):
                    continue
                if skip_abs and os.path.normcase(os.path.abspath(
                        os.path.join(folder, item))) in skip_abs:
                    continue          # 检查点 / 会话这类内部状态目录 ✓
                kept.append(item)
            dirs[:] = kept
            for entry in files:
                if os.path.splitext(entry)[1].lower() not in WS_TEXT_EXTS:
                    continue
                full = os.path.join(folder, entry)
                if os.path.normcase(os.path.abspath(full)) in skip_files:
                    continue
                try:
                    stat = os.stat(full)
                    if stat.st_size > WS_MAX_BYTES:
                        continue
                    with open(full, 'rb') as handle:
                        data = handle.read()
                except OSError:
                    continue
                # 行数：末尾有换行就不 +1（不然每个文件都多算一行 ✓）
                lines = data.count(b'\n')
                if data and not data.endswith(b'\n'):
                    lines += 1
                key = os.path.normcase(os.path.abspath(full))
                rows[key] = (stat.st_mtime_ns, stat.st_size, lines, full)
        return rows

    def _collect_command_changes(self) -> int:
        """回合结束对比快照：命令改过的文件补进 `file_changes` ✓

        返回补了几条（新文件 / 内容变了的）；`write_file` 已经记过的跳过。
        """
        before = getattr(self, '_ws_snapshot', None)
        if not isinstance(before, dict):
            return 0
        try:
            after = self.workspace_snapshot()
        except Exception:                                        # noqa: BLE001
            return 0
        known = set()
        for item in self.file_changes or []:
            try:
                known.add(os.path.normcase(os.path.abspath(
                    str(item.get('path') or ''))))
            except Exception:                                    # noqa: BLE001
                continue
        found: list[tuple] = []
        for key, row in after.items():
            mtime, size, lines, full = row
            old = before.get(key)
            if old is not None and old[0] == mtime and old[1] == size:
                continue                    # 没动过 ✓
            if key in known:
                continue                    # write_file 已经记过 ✓
            found.append((mtime, full, lines, (old[2] if old else 0)))
        found.sort(reverse=True)            # 最近改的优先
        added_count = 0
        for _mtime, full, lines, old_lines in found[:WS_MAX_CHANGES]:
            added = max(0, int(lines) - int(old_lines))
            removed = max(0, int(old_lines) - int(lines))
            self._record_file_change(full, None, '', '', added=added,
                                     removed=removed)
            added_count += 1
        return added_count

    def _run_desk_confirm(self, name: str, args: dict[str, Any],
                          info: dict[str, Any]) -> str:
        """PI 调用危险 desk 工具前弹用户确认（复用 pi_proposal pending）✓"""
        import json as _json
        from . import pi_proposal
        from . import tools as _desk_tools
        try:
            timeout = float(os.environ.get('MINIBT_PI_CONFIRM_TIMEOUT')
                            or 120.0)
        except (TypeError, ValueError):
            timeout = 120.0
        timeout = max(0.2, min(timeout, 900.0))
        proposal = pi_proposal.create_action(
            session_id=self.session_id, tool=name,
            args=_desk_tools._redact(args if isinstance(args, dict) else {}),
            summary=str(info.get('summary') or ''),
            detail=str(info.get('detail') or ''),
            risk=str(info.get('category') or 'dangerous'),
            root=self.root,
        )
        pid = str(proposal.get('confirm_id')
                  or proposal.get('proposal_id') or '')
        try:
            self.desk.push({
                'type': 'pi_confirm', 'id': self.session_id,
                **proposal, 'timeout': timeout,
            })
        except Exception:                                    # noqa: BLE001
            ...
        decision = pi_proposal.wait(
            pid, is_cancelled=lambda: bool(self.cancelled), timeout=timeout)
        accept = bool((decision or {}).get('accept'))
        reason = str((decision or {}).get('reason') or '')
        try:
            self.desk.push({
                'type': 'pi_confirm_closed', 'id': self.session_id,
                'confirm_id': pid, 'tool': name,
                'accept': accept, 'reason': reason,
            })
        except Exception:                                    # noqa: BLE001
            ...
        if accept:
            _desk_tools.audit(name, args, 'confirm_accepted',
                              self.session_id)
            confirmed = dict(args if isinstance(args, dict) else {})
            confirmed['confirm'] = True
            return _desk_tools.call(name, confirmed, self.desk,
                                    self.session_id)
        _desk_tools.audit(
            name, args, f'confirm_rejected:{reason or "rejected"}',
            self.session_id)
        if reason == 'timeout':
            detail = '等待用户确认超时（危险操作未执行）'
        elif reason == 'cancelled' or self.cancelled:
            detail = '用户停止了任务（危险操作未执行）'
        else:
            detail = '用户拒绝了本次危险操作（未执行）'
        return _json.dumps({
            'ok': False, 'rejected': True,
            'reason': reason or 'rejected', 'detail': detail,
        }, ensure_ascii=False)

    # -------------------------------------------------- Cline 式修改前预览
    def _run_proposal_write(self, name: str, args: dict[str, Any],
                            target: str, before_exists: bool
                            ) -> tuple[str, dict[str, Any] | None] | None:
        """开启 `pi_preapply_diff` 后：生成 diff 预览并等待用户确认 ✓

        返回 ``None`` 表示条件不满足（文件太大等），调用方回退为直接写盘。
        """
        from . import checkpoints as _checkpoints
        from . import pi_proposal
        before_value = (_checkpoints.read_exact(target)
                        if before_exists else None)
        if before_exists and before_value is None:
            return None
        content = str(args.get('content') or '')
        if len(content.encode('utf-8', 'replace')) > MAX_FILE_BYTES:
            return None
        action = 'edit' if before_exists else 'create'
        stats = _checkpoints.preview_stats(
            before_value if before_exists else None, content, action)
        proposal = pi_proposal.create(
            session_id=self.session_id, path=target,
            before=before_value if before_exists else '',
            after=content, exists=before_exists, root=self.root,
            tool=name, summary=str(stats.get('summary') or ''),
            added=int(stats.get('added') or 0),
            removed=int(stats.get('removed') or 0))
        pid = str(proposal.get('proposal_id') or '')
        try:
            self.desk.push({'type': 'pi_proposal', 'id': self.session_id,
                            **proposal})
        except Exception:                                    # noqa: BLE001
            ...
        decision = pi_proposal.wait(
            pid, is_cancelled=lambda: bool(self.cancelled))
        reason = str((decision or {}).get('reason') or '')
        if not (decision or {}).get('accept'):
            try:
                self.desk.push({
                    'type': 'pi_proposal_closed', 'id': self.session_id,
                    'proposal_id': pid, 'accept': False, 'ok': False,
                    'path': target, 'reason': reason,
                })
            except Exception:                                # noqa: BLE001
                ...
            if reason == 'cancelled' or self.cancelled:
                return '已取消修改（用户停止）', None
            return '用户拒绝了本次文件修改（文件未改动）', None
        final_text = (decision or {}).get('text')
        if final_text is None:
            final_text = content
        final_text = str(final_text)
        if len(final_text.encode('utf-8', 'replace')) > MAX_FILE_BYTES:
            error = '确认后的内容超过 200KB，未写入'
            try:
                self.desk.push({
                    'type': 'pi_proposal_closed', 'id': self.session_id,
                    'proposal_id': pid, 'accept': False, 'ok': False,
                    'path': target, 'error': error,
                })
            except Exception:                                # noqa: BLE001
                ...
            return error, None
        try:
            os.makedirs(os.path.dirname(target) or '.', exist_ok=True)
            with open(target, 'w', encoding='utf-8') as handle:
                handle.write(final_text)
        except OSError as error:
            text = f'写入失败：{error}'
            try:
                self.desk.push({
                    'type': 'pi_proposal_closed', 'id': self.session_id,
                    'proposal_id': pid, 'accept': False, 'ok': False,
                    'path': target, 'error': text,
                })
            except Exception:                                # noqa: BLE001
                ...
            return text, None
        checkpoint = None
        try:
            checkpoint = _checkpoints.record_change(
                target, before_value if before_exists else None,
                final_text, source='pi', tool=name,
                session_id=self.session_id, root=self.root)
        except Exception:                                    # noqa: BLE001
            checkpoint = None
        self._record_file_change(
            target, checkpoint, before_value if before_exists else '',
            final_text)
        try:
            self.desk.push({
                'type': 'pi_proposal_closed', 'id': self.session_id,
                'proposal_id': pid, 'accept': True, 'ok': True,
                'path': target, 'text': final_text,
                'checkpoint': checkpoint or {},
                'summary': str((checkpoint or {}).get('summary')
                               or stats.get('summary') or ''),
                'added': int((checkpoint or {}).get('added')
                             or stats.get('added') or 0),
                'removed': int((checkpoint or {}).get('removed')
                               or stats.get('removed') or 0),
            })
        except Exception:                                    # noqa: BLE001
            ...
        rel = os.path.relpath(target, self.root)
        return f'已写入 {rel}（{len(final_text)} 字，已按用户确认应用）', checkpoint

    # ------------------------------------------------------------ 主流程
    def run(self) -> None:
        try:
            self._run()
        except Exception as error:                               # noqa: BLE001
            import traceback
            traceback.print_exc()
            self.push({'event': 'error',
                       'error': f'{type(error).__name__}: {error}'})
        finally:
            self.finished = True
            # ★ 先注销「正在跑」：最终 usage / pi_history 重读时 running 必须
            #   已是 false，否则前端 final usage 兜底重载会话又会被置回交互中 ✗
            try:
                unregister(self.session_id)
            except Exception:                                 # noqa: BLE001
                ...
            # ★ 结束时按**实际落盘的会话消息**重新上报一次
            #   上下文进度：避免运行中 25%、重开会话显示 14% 的不一致 ✓
            try:
                self._publish_final_context()
            except Exception:                                 # noqa: BLE001
                ...
            flush = getattr(self.desk, 'flush_pi_queue', None)
            if callable(flush):
                try:
                    flush(self.session_id)
                except Exception:                             # noqa: BLE001
                    ...

    def _inject_tool_image(self, messages: list[dict[str, Any]],
                           name: str, result: str) -> None:
        """`desk_screenshot` / `read_file(图片)` → 自动附给模型看 ✓"""
        if str(name or '') not in ('desk_screenshot', 'read_file'):
            return
        try:
            payload = json.loads(result)
        except Exception:                                        # noqa: BLE001
            return
        if not isinstance(payload, dict) or not payload.get('ok'):
            return
        path = str(payload.get('path') or payload.get('image_path') or '')
        if not path or not os.path.isfile(path):
            return
        try:
            if os.path.getsize(path) > MAX_IMAGE_BYTES:
                return
            with open(path, 'rb') as handle:
                raw = handle.read(MAX_IMAGE_BYTES + 1)
            item = _image_attachment_from_bytes(raw, os.path.basename(path))
        except Exception:                                        # noqa: BLE001
            return
        if not item.get('data'):
            return
        count = int(getattr(self, '_tool_image_count', 0))
        if count >= MAX_ATTACHMENTS:
            return
        self._tool_image_count = count + 1
        label = ('当前图表截图' if str(name) == 'desk_screenshot'
                 else '图片文件')
        messages.append({
            'role': 'user',
            'content': (f'【{label}】`{item["name"]}`'
                        f'（{item["size"] // 1024 or 1}KB），'
                        '请直接查看图片内容。'),
            'attachments': [item],
        })
        self.save(messages)
        self.attachments = list(self.attachments or []) + [item]

    def _run(self) -> None:
        # ★ 老会话 / 已损坏的会话（压缩切断过工具调用）→ 先修好再发
        #   （不然每次请求都 400，用户只能新建会话 ✗）
        messages = sanitize_tool_pairs(list(self.session.get('messages') or []))
        if self.reuse_last_user:
            # 「重新生成」：上一条 user 消息已经在里面了，不重复追加 ✓
            self.push({'event': 'restart'})
        else:
            content = self.text
            if self.refs:
                extra = read_refs(self.root, self.refs)
                if extra:
                    content = content + chr(10) + chr(10) + extra
            # ★ 用户文字里写的本地图片路径 / 图片 URL → 自动读成图片附件 ✓
            #   （以前 `tradingview\2.png` 只是普通文字，模型只能 dir 看文件名）
            extra_images, image_errors = collect_image_refs(
                self.text, self.root, self.attachments)
            if extra_images:
                self.attachments = sanitize_attachments(
                    list(self.attachments) + extra_images)
            if image_errors:
                content = (content + chr(10) + chr(10)
                           + '【图片读取失败】' + '；'.join(image_errors)).strip()
            note = describe_attachments(self.attachments)
            if note:
                content = (content + chr(10) + chr(10) + note).strip()
            user_message: dict[str, Any] = {'role': 'user',
                                            'content': content}
            if self.attachments:
                user_message['attachments'] = self.attachments
            messages.append(user_message)
            self.save(messages)
            self.push({'event': 'user', 'text': content,
                       'attachments': [
                           {key: item.get(key) for key in
                            ('name', 'mime', 'kind', 'size')}
                           for item in self.attachments]})
        # ★ 拍一份工作区快照（回合结束对比出「命令改过的文件」✓）
        try:
            self._ws_snapshot = self.workspace_snapshot()
        except Exception:                                        # noqa: BLE001
            self._ws_snapshot = None
        messages = self.prepare_context(messages)

        messages = self.with_system(messages)
        tools = self.filtered_tools()
        effort = EFFORT_LEVELS.get(str(self.options.get('effort') or 'medium'),
                                   EFFORT_LEVELS['medium'])
        # ★「工具轮数」= 0 → **不限制**（只在 TURN_HARD_CAP 兜底）✓
        raw_turns = turns_of(self.config)
        turn_cap = TURN_HARD_CAP if raw_turns <= 0 else raw_turns
        for turn in range(turn_cap):
            # ★ 长任务 / 工具轮数无限制：**每轮都检查上下文**（以前只在进循环前
            #   检查一次 → 循环内 tool 结果无限堆积、上下文/消息暴涨、UI 卡死）✗
            if turn > 0:
                try:
                    body = [item for item in messages
                            if str(item.get('role')) != 'system']
                    prepared = self.prepare_context(body)
                    messages = self.with_system(prepared)
                    if prepared is not body:
                        self.save(messages)
                except Exception as error:                       # noqa: BLE001
                    print(f'[desk] 上下文裁剪失败：{error!r}')
            # ★ 用户在执行中插话 → 这里带上（不用 stop+重启 ✓）
            self._drain_pending(messages)
            if self.cancelled:
                self.push({'event': 'done', 'cancelled': True})
                return
            blocked = self._budget_blocked_reason()
            if blocked:
                self.push({
                    'event': 'error',
                    'error': f'预算已超限，已拦截本次模型请求：{blocked}',
                    'budget_blocked': True,
                })
                self.push({
                    'event': 'done', 'cancelled': False,
                    'budget_blocked': True,
                    'files': [dict(item) for item in self.file_changes],
                })
                return
            started = time.monotonic()
            mode = self.reasoning_for(messages)
            reply = self._ask_model(messages, tools, effort, mode)
            # ★ 自愈（2026-12-19 第二轮）：thinking 模式的模型对
            #   `reasoning_content` 很挑 —— 缺了报 400（must be passed back），
            #   多传 / 旧轮也带上也可能报 400（not allowed）→
            #   按阶梯换一档**重试**（off → tools → all ↔ 退 current → off），
            #   试过的那一档写进会话（下次直接用，不再浪费一次 400 ✓）
            #   ★ 以前「已经开过就不再重试」→ 用户看到的是一直报同样的错 ✗
            for _attempt in range(3):
                if reply.get('ok'):
                    break
                error = reply.get('error')
                following = next_reasoning_mode(mode, error)
                if following == mode:
                    break
                mode = self.set_reasoning_mode(following)
                self.push({'event': 'appended',
                           'text': REASONING_NOTES.get(
                               mode, '调整思考回传（reasoning_content）重试中…')})
                reply = self._ask_model(messages, tools, effort, mode)
            if self.cancelled:
                self.push({'event': 'done', 'cancelled': True})
                return
            if not reply.get('ok') and not self._ask_streamed:
                # ★ 网络抖动（DNS 解析失败 / 断连 / 超时 / 5xx）→ 自动重试，
                #   别把这一轮直接打断（用户 2026-12-26 ✗）
                reply = self._retry_transient_net(
                    messages, tools, effort, mode, reply.get('error'))
            if not reply.get('ok'):
                self.push({'event': 'error',
                           'error': reply.get('error') or '请求失败'})
                return
            round_usage = self.track_usage(reply.get('usage'), messages)
            content = str(reply.get('content') or '')
            thought = str(reply.get('thinking') or '')
            calls = reply.get('tool_calls') or []
            assistant: dict[str, Any] = {
                'role': 'assistant', 'content': content,
                # ★ 这几项只给界面看（api_messages() 会剥掉 ✓）
                'thinking': thought,
                'usage': round_usage,
                'model': str(self.config.get('model') or ''),
                'seconds': round(time.monotonic() - started, 1),
            }
            if calls:
                assistant['tool_calls'] = [
                    {'id': call.get('id') or f'call{index}',
                     'type': 'function',
                     'function': {'name': call.get('name') or '',
                                  'arguments': call.get('arguments') or '{}'}}
                    for index, call in enumerate(calls)]
            messages.append(assistant)
            self.save(messages)
            if content:
                self.push({'event': 'assistant', 'text': content})
            if not calls:
                # ★ 执行中「追加发送」：如果当前回答没有工具调用就结束，但还有
                #   排队的追加消息 → 不结束，下一轮把追加消息带上继续回答 ✓
                with self._pending_lock:
                    has_pending = bool(self.pending)
                if has_pending:
                    continue
                note = ''
                if str(reply.get('finish') or '') == 'length':
                    note = '（回答被 max_tokens 截断了 —— 可以把「强度」调高，'
                    '或回「继续」接着写）'
                elif not content.strip():
                    note = '（模型这次没有返回文字：可以直接回「继续」，'
                    '或换个更明确的说法）'
                # ★ 把「命令改过的文件」也补进来（read 快照对比 ✓）
                try:
                    self._collect_command_changes()
                except Exception:                                # noqa: BLE001
                    ...
                files = [dict(item) for item in self.file_changes]
                if files:
                    assistant['file_changes'] = files
                    self.save(messages)
                if note:
                    self.push({'event': 'assistant', 'text': note})
                self.push({'event': 'done', 'cancelled': self.cancelled,
                           'note': note, 'files': files})
                return
            for call in calls:
                if self.cancelled:
                    self.push({'event': 'done', 'cancelled': True,
                               'note': '已停止'})
                    return
                name = str(call.get('name') or '')
                started = time.monotonic()
                try:
                    args = json.loads(call.get('arguments') or '{}')
                except ValueError:
                    args = {}
                self.push({'event': 'tool', 'name': name,
                           'args': compact_tool_args(
                               args, limit=self.event_args_limit)})
                # ★ 内置 PI 智能体文件位置跟随（默认前端关闭；只在 PI 页生效）✓
                before_text = ''
                write_target = ''
                write_before_exists = False
                follow_on = self.event_type == 'pi_event'
                if follow_on and name == 'write_file' and isinstance(args, dict):
                    raw_target = args.get('path') or args.get('file_path')
                    write_target = _agent_follow.resolve_inside(
                        self.root, raw_target)
                    write_before_exists = bool(
                        write_target and os.path.isfile(write_target))
                    before_text = _agent_follow.read_before_text(
                        self.root, raw_target) if write_before_exists else ''
                if follow_on:
                    follow = _agent_follow.extract_follow(
                        name, args, self.root, phase='before')
                    if follow:
                        self.push(follow)
                checkpoint_meta = None
                proposal_handled = False
                preapply = False
                if (follow_on and name.startswith('desk_')
                        and isinstance(args, dict)):
                    try:
                        request = _desk_tools.confirm_request(name, args)
                    except Exception:                        # noqa: BLE001
                        request = None
                    if request:
                        result = self._run_desk_confirm(name, args, request)
                        proposal_handled = True
                if (follow_on and name == 'write_file' and write_target
                        and isinstance(args, dict)):
                    try:
                        from . import user_prefs as _prefs
                        preapply = bool(
                            (_prefs.settings() or {}).get(
                                'pi_preapply_diff') is True)
                    except Exception:                        # noqa: BLE001
                        preapply = False
                if preapply and not proposal_handled:
                    proposed = self._run_proposal_write(
                        name, args, write_target, write_before_exists)
                    if proposed is not None:
                        proposal_handled = True
                        result, checkpoint_meta = proposed
                if not proposal_handled:
                    result = run_tool(
                        name, args if isinstance(args, dict) else {},
                        self.root, self.limits, desk=self.desk,
                        session=self.session_id)
                    if (follow_on and name == 'write_file' and write_target
                            and str(result or '').startswith('已写入')):
                        try:
                            from . import checkpoints as _checkpoints
                            too_big = bool(
                                write_before_exists and not before_text
                                and os.path.isfile(write_target)
                                and os.path.getsize(write_target) > 0)
                            if not too_big:
                                checkpoint_meta = _checkpoints.record_change(
                                    write_target,
                                    before_text if write_before_exists else None,
                                    str(args.get('content') or ''),
                                    source='pi', tool='write_file',
                                    session_id=self.session_id, root=self.root)
                        except Exception:                    # noqa: BLE001
                            checkpoint_meta = None
                        self._record_file_change(
                            write_target, checkpoint_meta,
                            before_text if write_before_exists else '',
                            str(args.get('content') or ''))
                if follow_on and not proposal_handled:
                    follow = _agent_follow.extract_follow(
                        name, args, self.root, phase='result',
                        result=result, before_text=before_text)
                    if follow:
                        if checkpoint_meta:
                            follow['checkpoint'] = str(
                                checkpoint_meta.get('id') or '')
                            follow['summary'] = str(
                                checkpoint_meta.get('summary') or '')
                            follow['added'] = int(
                                checkpoint_meta.get('added') or 0)
                            follow['removed'] = int(
                                checkpoint_meta.get('removed') or 0)
                        self.push(follow)
                # ★ D3：大工具输出落盘，上下文只保留路径 + 预览占位 ✓
                spill_info = None
                display_result = result
                try:
                    from . import pi_context as _pi_context
                    spill_info = _pi_context.spill_tool_output(
                        self.session_id, name, result)
                    if spill_info:
                        display_result = _pi_context.format_spill_placeholder(
                            spill_info)
                except Exception:                                # noqa: BLE001
                    spill_info = None
                    display_result = result
                tool_message: dict[str, Any] = {
                    'role': 'tool',
                    'tool_call_id': call.get('id') or '',
                    'name': name,
                    # 参数 / 耗时也存下来：重开会话时工具卡才画得出来 ✓
                    'args': json.dumps(args, ensure_ascii=False)[:4000],
                    # ★ 保留三位小数且至少 0.001s：以前 round(...,2) 对极快的
                    #   工具（write_file / read_file 等）会四舍五入成 0.0 →
                    #   前端「耗时 > 0 才显示」直接不显示时间 ✓（用户 2026-12-26）
                    'elapsed': round(max(0.001,
                                         time.monotonic() - started), 3),
                    # ★ 以前写死 8000（无视「高级 → 工具输出」设置 ✗）
                    'content': display_result[:self.limits['output']]
                    if self.limits['output'] > 0 else display_result,
                }
                if checkpoint_meta:
                    tool_message['checkpoint'] = str(
                        checkpoint_meta.get('id') or '')
                if spill_info:
                    tool_message['spilled'] = str(
                        spill_info.get('path') or '')
                messages.append(tool_message)
                self.save(messages)
                event_text = (display_result[:self.limits['output']]
                              if self.limits['output'] > 0 else display_result)
                if len(event_text) > self.event_text_limit:
                    event_text = event_text[:self.event_text_limit]
                self.push({'event': 'tool_result', 'name': name,
                           'text': event_text,
                           'elapsed': round(max(0.001,
                                                time.monotonic() - started), 3),
                           'limit': int(self.limits['output']),
                           'spilled': spill_info or None,
                           'truncated': bool(
                               (self.limits['output'] > 0
                                and len(result) > self.limits['output'])
                               or len(result) > self.event_text_limit)})
                # ★ desk_screenshot 落盘后把 PNG 自动附给模型（不按模型限制）✓
                self._inject_tool_image(messages, name, result)
                self._drain_pending(messages)
        limit = turns_of(self.config)
        if limit <= 0:
            # 无限制模式走到这里 = 撞上安全阀（真死循环）✓
            note = '（工具调用已经到达安全上限，先停在这里 —— ' \
                   '回「继续」我就接着做）'
        else:
            note = (f'（已经连续调了 {limit} 轮工具，先停在这里 —— '
                    '回「继续」我就接着做；也可以让我一步到位）')
        # ★ 轮数用尽那条出口：同样把命令改过的文件补进来 ✓
        try:
            self._collect_command_changes()
        except Exception:                                        # noqa: BLE001
            ...
        files = [dict(item) for item in self.file_changes]
        if files and messages and str(messages[-1].get('role')) == 'assistant':
            messages[-1]['file_changes'] = files
            self.save(messages)
        self.push({'event': 'assistant', 'text': note})
        self.push({'event': 'done', 'cancelled': self.cancelled,
                   'note': note, 'limit': limit, 'files': files})

    def _turns_hint(self) -> str:
        """系统提示里的「工具轮数」那句（无限制 / N 轮 ✓）"""
        limit = turns_of(getattr(self, 'config', None))
        if limit <= 0:
            return ('可以连续调用多个工具（**轮数不限**），'
                    '一步一步把任务做完，每一步都简短说明在做什么。')
        return (f'可以连续调用多个工具（最多 {limit} 轮），'
                '把任务做完，每一步都简短说明在做什么。')

    def with_system(self, messages: list[dict[str, Any]]) \
            -> list[dict[str, Any]]:
        """插入 system 提示（工作区 / 技能 / 强度说明 ✓）"""
        effort = EFFORT_LEVELS.get(str(self.options.get('effort') or 'medium'),
                                   EFFORT_LEVELS['medium'])
        lines = [
            '你是 PI 助手，运行在 minibt desk（Python 量化交易终端）里，'       # noqa: ISC004
            '帮用户读写项目文件、跑命令、改策略与指标。',
            f'当前工作区：{self.root}',
            '工具只能操作这个工作区；改文件前先读一遍，改完给出验证方法。',
            self._turns_hint(),
            effort['hint'],
            # ★ 工具选择规则（v1.3.7-45）：实测能把「加指标 + 回放」从 48 轮降到 1~3 轮
            '【工具选择规则 · 很重要】',
            '1. 不确定指标 key 时**先调 desk_find_indicator{query}**，'                # noqa: ISC004
            '不要猜（例：`pandas_ta.macd` 的真实 key 是 `pta_macd`；'
            '`macd` 有多个版本，必须从候选里挑一个）。',
            '2. `desk_indicator_picker` 只是**打开选择器让用户自己挑**，'               # noqa: ISC004
            '不会添加指标；模型要加指标一律用 `desk_add_indicator`。',
            '3. 本地图表（CSV 数据）的所有工具都要带 `local:true`：'                     # noqa: ISC004
            '`desk_add_indicator{key, local:true}`、`desk_replay{local:true}`、'
            "`desk_set_layout{local:true, symbols:['数据集A','数据集B']}`；"
            '不需要传 symbol（自动用当前格的数据集）。',
            '4. 一件任务需要 2 步以上（查指标 → 加 → 回放 / 切布局 → 加指标）时，'        # noqa: ISC004
            '**优先用 `desk_sequence{steps:[{tool,args}…]}` 一次调完**（≤6 步），'
            '不要一轮只做一步。下单 / 实盘 / 撤单不能放进 sequence。',
            '5. 不确定当前状态先 `desk_status`（带 hints / local_pages），'             # noqa: ISC004
            '别反复试错；工具回 `next_hint` / `candidates` 时照它做。',
            '6. 例：用户说「给本地图表 test 加 pandas_ta 的 macd 并回放」→ 一次：'       # noqa: ISC004
            '`desk_sequence{steps:[{tool:"desk_add_indicator",'
            'args:{key:"pta_macd", local:true}},'
            '{tool:"desk_replay", args:{local:true}}]}'
            '`（不确定 key 就先加一步 desk_find_indicator）。',
            '7. **涉及账户 / 下单**：先 `desk_account{action:"summary"}` 看登录'        # noqa: ISC004
            '与资金；`ready:false` 说明交易没连上 → 先 `desk_login_futures`，'
            '**不要**硬下单。`desk_order` 回 `need_login` / `ok:false` 时必须'
            '如实告诉用户「委托没有提交」，绝不能说成已下单。',
            '8. 账户查询统一用 `desk_account`：`summary` / `positions` / '             # noqa: ISC004
            '`orders`（全部委托）/ `unfilled`（真实未成交）/ `trades`（成交）/ '
            '`pending` / `audit`（委托审计）。审计里的 `PENDING` 只是'
            '「已提交给柜台」，**不是成交**，也不是"排队等重连生效"。',
            '9. **分析行情要数字，不要凭截图猜**：`desk_market{action:"klines"}`'       # noqa: ISC004
            ' 拿 OHLCV + 涨跌幅 / 高低 / MA；`desk_market{action:"indicator", key, '
            'params}` 拿指标数值（金叉 / 背离按两列自己比）；'
            '`desk_market{action:"summary"}` 一次给报价 + K 线统计 + 图上指标；'
            '`desk_market{action:"quote", symbols}` 看多合约最新价。'
            '本地 CSV 加 `local:true`(+`name`)。',
            '11. **分析一段行情优先一条命令**：'                                        # noqa: ISC004
            '`desk_market{action:"analysis"}` —— 一次返回 支撑阻力（levels）+ '
            'ATR/RSI/趋势（stats）+ K 线形态（patterns）+ 紧凑文本（text），'
            '**不要**连调三次。要下钻再单独取数：`{action:"levels"}` 支撑阻力'
            '（前高前低 / 斐波那契 / 成交量分布 POC）、`{action:"stats"}` ATR·波动率·'
            'RSI·趋势斜率、`{action:"patterns"}` K 线形态、`{action:"depth"}` 五档'
            '买卖压力、`{action:"digest"}` 紧凑文本（长对话省 token）；'
            '多合约一起挑用 `desk_scan{symbols, key, op:"cross_up", value}`；'
            '回测结果 / 策略信号用 `desk_strategy_data{action:"summary"|"trades"|'
            '"equity"|"signals"}`。**不要凭截图猜数字**。',
            '10. 「全部K线 / 只看最近 300 根」是**视图缩放**，'                          # noqa: ISC004
            '用 `desk_bars{action:"all"}` / `desk_bars{action:"last", count:300}`；'
            '**不要去改设置里的 `chart_data_length`**（那是加载长度，改了会影响'
            '所有图表，也不一定立刻生效）。',
            '12. **看图表画面 / 用户发来的图片**：需要看当前图表截图时调 '
            '`desk_screenshot`（截图会自动作为图片附给你）。'
            '用户消息里的本地图片路径 / 图片 URL 会自动读取为图片附件。'
            '收到图片附件时请**直接读取图片内容**回答（不要只说只有文件名/'
            '元信息）。图片一律会随消息发送给模型，不做模型能力限制。',
        ]
        skills = str(self.options.get('skillsPrompt') or '').strip()
        if skills:
            lines.append('可用的技能（按需遵循）：\n' + skills)
        keep = [item for item in messages
                if str(item.get('role')) != 'system']
        return [{'role': 'system', 'content': '\n'.join(lines)}] + keep

    def external_names(self) -> list[str]:
        """外部 MCP 工具名（每次都查缓存，挂新 server 不用重启 ✓）"""
        try:
            from . import mcp_client
            return mcp_client.names()
        except Exception:                                     # noqa: BLE001
            return []

    def filtered_tools(self) -> list[dict[str, Any]] | None:
        """按「权限」过滤工具（只读 / 默认 / 完全 ✓）"""
        if not self.config.get('tools'):
            return None
        permission = str(self.options.get('permission') or 'default')
        allowed = set(TOOL_GROUPS.get(permission, TOOL_GROUPS['default']))
        candidates = list(TOOLS)
        # ★ 外部 MCP 工具：只读档不给（它们可能写数据 / 花钱 ✓）
        if permission != 'readonly':
            extra = external_tools()
            allowed.update(
                str((tool.get('function') or {}).get('name'))
                for tool in extra)
            candidates += extra
        rows = [tool for tool in candidates
                if str((tool.get('function') or {}).get('name')) in allowed]
        return rows or None

    def context_overhead(self) -> int:
        """这次请求的**固定开销**：tools 定义 + system 提示（≈ 1.4 万 token）✓

        用户 2026-11：只看 `messages_tokens()` 会系统性低估 —— PI 有 80+ 个
        工具，光 tools 的 JSON 就有 4.3 万字。缓存一次，别每轮重算 ✓
        """
        cached = getattr(self, '_overhead', None)
        if isinstance(cached, int):
            return cached
        options = getattr(self, 'options', None) or {}
        permission = str(options.get('permission') or 'default')
        system_text = ''
        try:
            if hasattr(self, 'with_system'):
                system_text = '\n'.join(
                    str(item.get('content') or '')
                    for item in self.with_system([]) if isinstance(item, dict))
        except Exception:                                        # noqa: BLE001
            system_text = ''
        value = context_overhead(permission, system_text)
        self._overhead = value
        return value

    def estimate_context(self, messages: list[dict[str, Any]]) -> int:
        """**下一轮真会发出去**的 token 数（估算，含开销）✓"""
        return messages_tokens(messages) + self.context_overhead()

    def compress_at(self) -> float:
        """自动压缩的触发比例（占窗口 0.5~1.0；默认 `COMPRESS_AT` = 90%）✓

        用户 2026-12-25：压缩菜单里可以设「压缩比例」（50% ~ 100%）→
        存 `options['compress_at']`（0.6 / 60 两种写法都认 ✓）
        """
        raw = (self.options or {}).get('compress_at')
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return COMPRESS_AT
        if not (value > 0):
            return COMPRESS_AT
        if value > 1.0:
            value = value / 100.0
        return max(0.5, min(1.0, value))

    def maybe_compress(self, messages: list[dict[str, Any]]) \
            -> list[dict[str, Any]]:
        """「压缩」开关：超过设定比例（默认 90%）就先让模型总结旧对话 ✓"""
        if not self.options.get('compress'):
            return messages
        window = int(self.config.get('window') or DEFAULT_WINDOW)
        tokens, _source = live_context(self.session.get('usage') or {},
                                       messages, self.context_overhead())
        at = self.compress_at()
        if tokens <= window * at:
            return messages
        result = compress_messages(self.config, messages)
        if result is None:
            return trim_messages(
                messages, self.config, self.context_overhead(),
                token_factor(self.session.get('usage') or {}))
        self.drop_real_context()
        # ★ 立刻落盘（以前等下一轮 assistant 才存 → 中途失败就白压了 ✗）
        self.save(result)
        # ★ 压完**立刻**重报上下文（用户 2026-12-19：右上角还挂着压缩前的
        #   那个数字 → 看着像「没压下来」/「数字乱跳」✗）
        report = self.publish_context(result)
        self.push({'event': 'compressed',
                   'chars': len(str(result[0].get('content') or '')),
                   # ★ 压了多少条也带上（反馈行要写得出数字 ✓）
                   'dropped': max(0, len(messages) - len(result)),
                   # ★ 前端要写得出「12 条 → 1 条 · 上下文 3.4%」✓
                   'before': len(messages), 'after': len(result),
                   'context': int(report.get('context') or 0),
                   'window': int(report.get('window') or 0),
                   'auto': True,
                   'at': round(at, 3),
                   'percent': report['percent']})
        return result

    def trim_enabled(self) -> bool:
        """会不会自动压缩 / 裁剪上下文（「不裁剪」→ False ✓）"""
        raw = self.config.get('trim')
        if raw in (None, ''):
            raw = (self.options or {}).get('contextTrim')
        if raw in (None, ''):
            return session_trim_mode(self.session) != 'off'
        return context_trim_mode(raw) != 'off'

    def prepare_context(self, messages: list[dict[str, Any]]) \
            -> list[dict[str, Any]]:
        """上下文太长 → 先告警、再裁剪（用户能看见 ✓）"""
        window = int(self.config.get('window') or DEFAULT_WINDOW)
        # ★ 判断口径 = 真值（模型报回来的）+ 之后新增消息的估算增量 ✓
        #   以前这里把「乘过系数的估算」减「没乘的 context_est」→
        #   增量被放大 (factor-1) 倍 → 真值 67% 时估算喊 99% → 立刻裁掉
        #   42 条历史 ✗（用户 2026-12-19）
        tokens, _source = live_context(self.session.get('usage') or {},
                                       messages, self.context_overhead())
        percent = 100.0 * tokens / max(1, window)
        if percent >= CONTEXT_WARN * 100:
            self.push({'event': 'context_warn', 'percent': round(percent, 1),
                       'context': tokens, 'window': window})
        # ★ 用户 2026-12-20：关了「上下文裁剪」→ 不压缩、不裁剪，
        #   历史一条不丢（超窗口就让模型报错，绝不偷偷删对话 ✗）
        if not self.trim_enabled():
            return messages
        # ★ 开了「压缩」→ **先压缩**（保留语义），压缩不了才硬裁剪 ✓
        #   以前 95% 那条分支直接 return → 压缩永远轮不到 ✗
        compressed = self.maybe_compress(messages)
        if compressed is not messages:
            return compressed
        if percent >= CONTEXT_TRIM * 100:
            kept = trim_messages(
                messages, self.config, self.context_overhead(),
                token_factor(self.session.get('usage') or {}))
            dropped = len(messages) - len(kept)
            if dropped > 0:
                self.drop_real_context()
                self.save(kept)
                # ★ 裁完**立刻**重报（以前只推 trimmed → meter 还停在裁剪前
                #   那个 90k，用户看到的「截断时的显示」✗）
                report = self.publish_context(kept)
                self.push({'event': 'trimmed', 'dropped': dropped,
                           'context': report['context'],
                           'percent': report['percent'],
                           'window': report['window']})
                return kept
        return messages

    def _budget_blocked_reason(self) -> str:
        """检查月度预算上限（D2）；超限时返回原因字符串 ✓"""
        try:
            from . import pi_usage as _usage
            state = _usage.check_budget()
            if state.get('blocked'):
                return str(state.get('reason') or '本月预算已用尽')
        except Exception:                                        # noqa: BLE001
            return ''
        return ''

    def track_usage(self, usage: Any,
                    messages: list[dict[str, Any]]) -> dict[str, Any]:
        """累计 token / 花费（服务没回 usage 就本地粗估 ✓）→ 返回**单轮**用量"""
        round_usage = usage_of(usage, messages, self.config)
        prompt = int(round_usage['prompt'])
        completion = int(round_usage['completion'])
        total = int(round_usage['total'])
        cached = int(round_usage['cached'])
        cost = float(round_usage['cost'])
        current = self.session.get('usage') or {}
        # ★ 统一口径：`messages` 可能带 system；`context_overhead()` 已包含
        #   system + tools → 估算正文时去掉 system，避免系统提示重复计算，
        #   并让「运行中百分比 / 完成后 / 重开会话」三者一致 ✓
        body = [item for item in (messages or [])
                if str(item.get('role')) != 'system']
        overhead = self.context_overhead()
        current = {
            'prompt': int(current.get('prompt') or 0) + prompt,
            'completion': int(current.get('completion') or 0) + completion,
            'cached': int(current.get('cached') or 0) + cached,
            'total': int(current.get('total') or 0) + total,
            'cost': float(current.get('cost') or 0.0) + cost,
            'calls': int(current.get('calls') or 0) + 1,
            'last_prompt': prompt,
            'last_completion': completion,
            # ★ 模型报回来的**真实上下文** + 那一刻的估算值 / 消息条数
            #   （算增量 + 判断真值是否过期 ✓）
            'context_real': prompt + completion,
            # ★ 和 `context_report` 同一套口径（含 tools / system 开销）→
            #   「真值过期」判断才不会误判 ✓
            'context_est': self.estimate_context(body),
            'context_at': len(body),
            'context_head': _context_head(body),
            'context_window': context_window(
                str(self.config.get('model') or ''), self.config),
            # ★ 保存当时的固定开销（system + tools）：重开会话复用同一份，
            #   否则前端重开时 system 少算/重复算 → 25% 变 14% ✗
            'context_overhead': overhead,
            # ★ 「真值 / 估算」→ 以后估算也按这个比例换算（用户 2026-11）✓
            'token_factor': round(
                (prompt + completion)
                / max(1, self.estimate_context(body)), 3),
        }
        self.session['usage'] = current
        # ★ 推送的 context/percent 和界面用的是**同一套口径**（真值优先）
        report = context_report(body, self.config, '', current, overhead)
        self.push({'event': 'usage', 'usage': current,
                   'round': round_usage,
                   'context': report['context'], 'window': report['window'],
                   'percent': report['percent'],
                   'source': report['source']})
        try:
            from . import pi_usage as _usage
            _usage.record_usage(
                session_id=self.session_id, run_id=self.run_id,
                turn=self.usage_turn,
                model=str(self.config.get('model') or ''),
                provider=str(self.options.get('provider') or ''),
                usage=round_usage, config=self.config)
            self.usage_turn += 1
        except Exception:                                    # noqa: BLE001
            ...
        return round_usage

    def publish_context(self, messages: list[dict[str, Any]] | None = None,
                        *, final: bool = False) -> dict[str, Any]:
        """把**当前**上下文进度报给界面（右上角 meter）→ 返回 report ✓

        `messages` 为空 = 用会话里已保存的消息（任务结束时用这个）。
        裁剪 / 压缩之后必须调一次 —— 不然界面还挂着裁剪前的旧数字 ✗
        """
        if messages is None:
            rows = list(self.session.get('messages') or [])
        else:
            rows = list(messages or [])
        stored = [item for item in rows
                  if str(item.get('role')) != 'system']
        usage = dict(self.session.get('usage') or {})
        try:
            overhead = int(usage.get('context_overhead')
                           or self.context_overhead())
        except (TypeError, ValueError):
            overhead = self.context_overhead()
        report = context_report(stored, self.config,
                                str(self.config.get('model') or ''),
                                usage, overhead)
        self.push({'event': 'usage', 'usage': usage, 'round': None,
                   'context': report['context'], 'window': report['window'],
                   'percent': report['percent'],
                   'source': report.get('source') or 'estimate',
                   **({'final': True} if final else {})})
        return report

    def _publish_final_context(self) -> None:
        """任务结束：按会话实际保存的消息重新上报上下文进度 ✓"""
        self.publish_context(None, final=True)

    def drop_real_context(self) -> None:
        """压缩 / 裁剪后：上一次的真值不再代表当前上下文 → 作废 ✓"""
        usage = self.session.get('usage')
        if isinstance(usage, dict) and (usage.get('context_real')
                                        or usage.get('context_est')
                                        or usage.get('context_at')):
            usage['context_real'] = 0
            usage['context_est'] = 0
            usage['context_at'] = 0
            usage['context_head'] = ''
            self.session['usage'] = usage

    def save(self, messages: list[dict[str, Any]]) -> None:
        # ★ system 提示是**每轮现拼**的，不写进会话文件
        #   （以前会写进 json：上下文虚高、重开会话多一条看不见的消息 ✗）
        self.session['messages'] = [
            item for item in (messages or [])
            if str(item.get('role')) != 'system']
        if not str(self.session.get('title') or '').strip() \
                or self.session.get('title') == '新会话':
            head = ' '.join(str(self.text or '').split())
            self.session['title'] = (head[:40] or '新会话')
        # ★ 用户中途重命名过 → 用磁盘上的标题，别拿旧快照盖回去 ✓
        keep_disk_title(self.session)
        save_session(self.session,
                     window=int(self.config.get('window') or 0) or None)


def start_run(desk, session: dict[str, Any], config: dict[str, Any],
              text: str, reuse_last_user: bool = False,
              refs: list[str] | None = None,
              attachments: list[dict[str, Any]] | None = None,
              event_type: str = 'ai_event') -> AgentRun:
    """后台线程跑一次对话（返回句柄，供 `ai_stop` 取消 ✓）"""
    run = AgentRun(desk, session, config, text,
                   reuse_last_user=reuse_last_user, refs=refs,
                   attachments=attachments, event_type=event_type)
    # ★ 先登记再启动线程：极快失败时线程 finally 的 unregister 可能先于
    #   调用方 register → RUNS 留下僵尸条目，页面重启显示 running=true ✗
    register(run)
    threading.Thread(target=run.run, daemon=True).start()
    return run


def truncate_for_regenerate(session: dict[str, Any]) -> dict[str, Any]:
    """把会话截到「最后一条 user 消息」为止（重新生成回答用 ✓）"""
    messages = list(session.get('messages') or [])
    cut = None
    for index in range(len(messages) - 1, -1, -1):
        if str(messages[index].get('role')) == 'user':
            cut = index
            break
    if cut is None:
        return session
    session['messages'] = messages[:cut + 1]
    return session


#: 正在跑的会话（`session id → AgentRun`）
RUNS: dict[str, AgentRun] = {}
_LOCK = threading.Lock()


def register(run: AgentRun) -> None:
    with _LOCK:
        RUNS[run.session_id] = run


def cancel(session_id: str) -> bool:
    with _LOCK:
        run = RUNS.get(str(session_id))
    if run is None:
        return False
    run.cancelled = True
    return True


def unregister(session_id: str) -> None:
    with _LOCK:
        RUNS.pop(str(session_id), None)
