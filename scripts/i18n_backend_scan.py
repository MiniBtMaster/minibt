#!/usr/bin/env python3
"""Phase 9：盘点 minibt/desk/**.py 推送到桌面前端的界面文案。

扫描范围（AST）：
  - patch_toast / patch_status / patch_rows_loading / patch_login / patch_boot
  - _protocol_push_toast / risk._toast / 直接 push 的字面量 patch dict
  - dict 字面量中 type 为 toast/status/alert/login/rows_loading 的字段
  - toast actions 的 label、菜单数据（patch_menu / default_menu_items）

输出：
  - docs/i18n_backend_inventory.md   人工可读清单（含分类与覆盖状态）
  - docs/i18n_backend_inventory.json 结构化清单

用法：
  python scripts/i18n_backend_scan.py            # 生成清单并打印统计
  python scripts/i18n_backend_scan.py --check    # 有「需模板/需结构化」且不在豁免表时退出码 1
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESK = ROOT / 'minibt' / 'desk'
DICT_DIR = ROOT / 'jslib' / 'src' / 'desk' / 'i18n'
DOCS = ROOT / 'docs'
CJK = re.compile(r'[\u4e00-\u9fff]')

UI_FUNCS = {
    'patch_toast', 'patch_status', 'patch_rows_loading', 'patch_login',
    'patch_boot', 'patch_alert', '_protocol_push_toast', '_toast', 'toast',
    'push_alert', '_push_instruments', 'record_cancel_event',
    '_note_feed_health', '_schedule_feed_retry',
}
MSG_KEYS = {
    'text', 'message', 'title', 'detail', 'hint', 'error', 'label', 'confirm',
    'cancel', 'description', 'tooltip', 'placeholder', 'subtitle', 'content',
    'summary', 'reason', 'empty', 'empty_text',
}
PATCH_TYPES = {'toast', 'status', 'alert', 'login', 'rows_loading'}
# 动态值 / 外部数据 / 调试文本：明确不翻译（作为豁免写进清单）
SKIP_PATTERNS = [
    re.compile(r'^[A-Za-z0-9_\-.]+$'),
]


def norm(s: str) -> str:
    return re.sub(r'\s+', ' ', s).strip()


def template_from_joined(node: ast.JoinedStr) -> tuple[str, bool]:
    parts: list[str] = []
    idx = 0
    has_cjk = False
    for v in node.values:
        if isinstance(v, ast.Constant) and isinstance(v.value, str):
            parts.append(v.value)
            if CJK.search(v.value):
                has_cjk = True
        else:
            idx += 1
            parts.append('{v%d}' % idx)
    return norm(''.join(parts)), has_cjk


def extract_expr(node, path: str, out: list, assigned: dict | None = None, depth: int = 0):
    """从表达式提取界面文案（字面量 / f-string / 三元 / 变量简单回溯）。"""
    if node is None or depth > 4:
        return
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if CJK.search(node.value):
            out.append((node.lineno, path, norm(node.value)))
    elif isinstance(node, ast.JoinedStr):
        tpl, has_cjk = template_from_joined(node)
        if has_cjk:
            out.append((node.lineno, path, tpl))
    elif isinstance(node, ast.BoolOp):
        for v in node.values:
            extract_expr(v, path, out, assigned, depth)
    elif isinstance(node, ast.IfExp):
        extract_expr(node.body, path, out, assigned, depth)
        extract_expr(node.orelse, path, out, assigned, depth)
    elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        for v in node.elts:
            extract_expr(v, path, out, assigned, depth)
    elif isinstance(node, ast.Dict):
        for k, v in zip(node.keys, node.values):
            key = k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else ''
            if key in MSG_KEYS:
                extract_expr(v, f'{path}.{key}', out, assigned, depth)
    elif isinstance(node, ast.Name):
        if assigned and node.id in assigned:
            for v in assigned[node.id]:
                extract_expr(v, path, out, assigned, depth + 1)
    elif isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute) and node.func.attr == 'format':
            extract_expr(node.func.value, path, out, assigned, depth)
        elif isinstance(node.func, ast.Attribute) and node.func.attr == 'strip':
            extract_expr(node.func.value, path, out, assigned, depth)
        elif isinstance(node.func, ast.Name) and node.func.id in ('str', 'int', 'float'):
            for a in node.args:
                extract_expr(a, path, out, assigned, depth)


def collect_assignments(fn: ast.AST) -> dict[str, list]:
    """函数内（含嵌套函数）局部变量赋值简单回溯。"""
    assigned: dict[str, list] = defaultdict(list)
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assigned[target.id].append(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.value is not None:
                assigned[node.target.id].append(node.value)
        elif isinstance(node, ast.NamedExpr):
            assigned[node.target.id].append(node.value)
    return assigned


def scan_file(path: Path) -> list[dict]:
    rel = path.relative_to(ROOT).as_posix()
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'))
    except Exception as exc:  # noqa: BLE001
        print(f'[warn] parse failed {rel}: {exc}', file=sys.stderr)
        return []

    module_assign: dict[str, list] = defaultdict(list)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    module_assign[t.id].append(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            module_assign[node.target.id].append(node.value)

    records: list[dict] = []
    seen_nodes: set[tuple[int, str, str]] = set()

    def push(lineno: int, kind: str, field: str, text: str):
        key = (lineno, kind, text)
        if key in seen_nodes:
            return
        seen_nodes.add(key)
        records.append({
            'file': rel, 'line': lineno, 'kind': kind, 'field': field, 'key': text,
        })

    for fn in [*ast.walk(tree)]:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        assigned = defaultdict(list)
        for k, vals in module_assign.items():
            assigned[k].extend(vals)
        for k, vals in collect_assignments(fn).items():
            assigned[k].extend(vals)
        for node in ast.walk(fn):
            if not isinstance(node, ast.Call):
                continue
            fname = None
            if isinstance(node.func, ast.Name):
                fname = node.func.id
            elif isinstance(node.func, ast.Attribute):
                fname = node.func.attr
            if fname in UI_FUNCS:
                if fname in ('_toast', '_protocol_push_toast', 'toast',
                             '_push_instruments', 'record_cancel_event'):
                    kind = 'toast'
                elif fname == 'push_alert':
                    kind = 'alert'
                elif fname in ('_note_feed_health', '_schedule_feed_retry'):
                    kind = 'status'
                else:
                    kind = fname.replace('patch_', '')
                out: list[tuple[int, str, str]] = []
                # toast/status/_toast 第一个位置参数是正文
                if node.args:
                    extract_expr(node.args[0], 'text', out, assigned)
                    for i, extra in enumerate(node.args[1:], start=1):
                        extract_expr(extra, f'arg{i}', out, assigned)
                for kw in node.keywords:
                    extract_expr(kw.value, kw.arg or 'kw', out, assigned)
                for ln, field, text in out:
                    push(ln, kind, field, text)
            elif fname == 'patch_menu':
                out = []
                for i, a in enumerate(node.args):
                    extract_expr(a, f'arg{i}', out, assigned)
                for kw in node.keywords:
                    extract_expr(kw.value, kw.arg or 'kw', out, assigned)
                for ln, field, text in out:
                    push(ln, 'menu', field, text)
            elif fname == 'push' and node.args:
                arg = node.args[0]
                ptype = None
                if isinstance(arg, ast.Dict):
                    for k, v in zip(arg.keys, arg.values):
                        if isinstance(k, ast.Constant) and k.value == 'type' and isinstance(v, ast.Constant):
                            ptype = v.value
                if ptype in PATCH_TYPES:
                    out = []
                    for k, v in zip(arg.keys, arg.values):
                        key = k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else ''
                        if key and key != 'type':
                            extract_expr(v, key, out, assigned)
                    for ln, field, text in out:
                        push(node.lineno, ptype, field, text)

    # 任何位置的 patch dict 字面量（type 为 UI patch）也纳入（含变量中转）
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        ptype = None
        for k, v in zip(node.keys, node.values):
            if isinstance(k, ast.Constant) and k.value == 'type' and isinstance(v, ast.Constant):
                ptype = v.value
                break
        if ptype not in PATCH_TYPES:
            continue
        out = []
        for k, v in zip(node.keys, node.values):
            key = k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else ''
            if key and key != 'type':
                extract_expr(v, key, out, None)
        for ln, field, text in out:
            push(node.lineno, ptype, field, text)

    # 菜单默认项（函数返回值字面量）
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == 'default_menu_items':
            out = []
            for stmt in node.body:
                extract_expr(stmt, 'menu', out, None)
            for ln, field, text in out:
                push(ln, 'menu', field, text)
            # 直接遍历 return 的嵌套 dict / list
            for sub in ast.walk(node):
                if isinstance(sub, ast.Return) and sub.value is not None:
                    collect_labels(sub.value, out)
            for ln, field, text in out:
                push(ln, 'menu', field, text)

    records.sort(key=lambda r: (r['file'], r['line'], r['key']))
    return records


def collect_labels(node, out: list):
    """收集 dict 字面量里的 label / title 值。"""
    if isinstance(node, ast.Dict):
        for k, v in zip(node.keys, node.values):
            key = k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else ''
            if key in ('label', 'title', 'hint'):
                extract_expr(v, key, out, None)
            else:
                collect_labels(v, out)
    elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        for elt in node.elts:
            collect_labels(elt, out)
    elif isinstance(node, ast.Call):
        for a in node.args:
            collect_labels(a, out)
        for kw in node.keywords:
            collect_labels(kw.value, out)


def load_existing_keys() -> tuple[set[str], dict[str, str]]:
    """读取前端所有词典的中文源 key（含 Phase 9 词典）。"""
    keys: set[str] = set()
    sources: dict[str, str] = {}
    paths = sorted(DICT_DIR.glob('*.ts'))
    # 另外补上 ui-i18n.ts 里的 UI_EN 与 app-dict.ts 的 APP_EN
    extra = [ROOT / 'jslib' / 'src' / 'desk' / 'ui-i18n.ts']
    for path in [*paths, *extra]:
        if not path.exists():
            continue
        text = path.read_text(encoding='utf-8')
        # 简单 key 提取：单行或多行 key（只关心含中文的 key）
        for m in re.finditer(r"(?:^|[{,])\s*(['\"])((?:(?!\1).)*)\1\s*:", text, re.M):
            raw = m.group(2)
            if CJK.search(raw):
                try:
                    key = bytes(raw, 'utf-8').decode('unicode_escape') if '\\u' in raw else raw
                except Exception:  # noqa: BLE001
                    key = raw
                key = norm(key)
                keys.add(key)
                sources.setdefault(key, path.name)
    return keys, sources


def label_for_path(path: str) -> str:
    base = path.split('/')[-1]
    mapping = {
        'trading.py': '模拟盘/交易',
        'commands_trade.py': '下单/撤单/交易',
        'commands_login.py': '登录/行情源切换',
        'commands_alert.py': '告警/预警',
        'commands_layout.py': '布局/工作区',
        'commands_local.py': '本地图表',
        'commands_chart.py': '图表/指标',
        'commands_lab.py': '策略实验室任务',
        'commands_strategy.py': '策略保存/回测/优化',
        'commands_export.py': '文件导入导出',
        'commands_quote.py': '行情报价',
        'commands_account.py': '账户/切换',
        'commands_datahub.py': '数据平台',
        'commands_pi.py': 'PI 助手',
        'commands_editor.py': '编辑器',
        'commands_ops.py': '平台运维',
        'commands_indicator.py': '指标库',
        'commands_misc.py': '其它命令',
        'commands_templates.py': '模板',
        'commands_tv.py': 'TradingView 指标',
        'commands_explorer.py': '文件浏览',
        'commands_dev.py': '开发者工具',
        'risk.py': '风控',
        'protocol.py': '协议基础',
    }
    return mapping.get(base, base)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true', help='存在未覆盖文案时退出码 1')
    ap.add_argument('--json', action='store_true', help='仅输出 JSON 路径')
    args = ap.parse_args()

    records: list[dict] = []
    for path in sorted(DESK.rglob('*.py')):
        records.extend(scan_file(path))

    existing, sources = load_existing_keys()

    # 去重键清单
    by_key: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_key[r['key']].append(r)

    def classify(key: str) -> tuple[str, str]:
        if key in existing:
            return '已覆盖', sources.get(key, '')
        if any(p.search(key) for p in SKIP_PATTERNS):
            return '不译', '数据/标识符'
        if '{v' in key:
            return '需结构化', '含动态参数，需模板词典 + params'
        return '需模板', '静态提示，需补模板词典'

    items = []
    for key, rows in by_key.items():
        status, note = classify(key)
        kinds = sorted({r['kind'] for r in rows})
        files = sorted({r['file'] for r in rows})
        items.append({
            'key': key,
            'count': len(rows),
            'kinds': kinds,
            'files': files,
            'scenarios': sorted({label_for_path(f) for f in files}),
            'status': status,
            'note': note,
            'samples': rows[:4],
        })
    items.sort(key=lambda x: (-x['count'], x['key']))

    status_counts = Counter(i['status'] for i in items)
    kind_counts = Counter(r['kind'] for r in records)

    DOCS.mkdir(exist_ok=True)
    (DOCS / 'i18n_backend_inventory.json').write_text(
        json.dumps({
            'summary': {
                'records': len(records),
                'unique': len(items),
                'kind_counts': dict(kind_counts),
                'status_counts': dict(status_counts),
            },
            'items': items,
        }, ensure_ascii=False, indent=2), encoding='utf-8')

    lines = [
        '# 后端界面文案盘点清单（Phase 9）',
        '',
        '> 由 `python scripts/i18n_backend_scan.py` 自动生成。扫描 `minibt/desk/**.py` 中',
        '> `patch_toast / patch_status / patch_rows_loading / patch_login / patch_boot / `',
        '> `_protocol_push_toast / _toast`、UI patch dict 字面量、toast 按钮 / 菜单数据等。',
        '> 状态含义：**已覆盖**（前端词典有对应 key，含模板）、**需模板**（静态提示待补）、',
        '> **需结构化**（含 `{vN}` 动态参数，需模板词典 + params）、**不译**（数据/标识符豁免）。',
        '',
        f'- 记录数：**{len(records)}**；去重文案：**{len(items)}**',
        f'- 按类型：' + ' · '.join(f'`{k}` {v}' for k, v in kind_counts.most_common()),
        f'- 按状态：' + ' · '.join(f'**{k}** {v}' for k, v in status_counts.most_common()),
        '',
        '| # | 场景 | 类型 | 次数 | 文案（中文源 / 模板） | 状态 | 来源文件 |',
        '| --- | --- | --- | ---: | --- | --- | --- |',
    ]
    for idx, item in enumerate(items, start=1):
        key_cell = item['key'].replace('|', '\\|')
        files = ', '.join(Path(f).name for f in item['files'])
        lines.append(
            f"| {idx} | {'、'.join(item['scenarios'])} | {'/'.join(item['kinds'])} | "
            f"{item['count']} | `{key_cell}` | {item['status']} | {files} |")
    lines.append('')
    (DOCS / 'i18n_backend_inventory.md').write_text('\n'.join(lines), encoding='utf-8')

    print(f'records={len(records)} unique={len(items)} kinds={dict(kind_counts)}')
    print('status=' + json.dumps(dict(status_counts), ensure_ascii=False))
    if args.json:
        print(str(DOCS / 'i18n_backend_inventory.json'))
    if args.check:
        pending = [i for i in items if i['status'] in ('需模板', '需结构化')]
        if pending:
            print(f'[i18n_backend_scan] 仍有 {len(pending)} 条未覆盖：')
            for i in pending[:40]:
                print('  -', i['key'], i['files'][:2])
            return 1
        print('[i18n_backend_scan] 全部覆盖 ✓')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())