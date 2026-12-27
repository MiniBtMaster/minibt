#!/usr/bin/env python
"""minibt desk 中英双语 i18n 覆盖扫描（只读工具，Phase 0）.

扫描 `jslib/src/desk/*.ts` 中含中文的字符串字面量，去重后与现有词典做精确比对：
- 精确短语：`ui-i18n.ts` 的 `UI_EN` 键、`i18n/*.ts` 页面词典键、`i18n.ts` 的 zh 译文；
- 模板短语：键里带 `{0}` / `{name}` 占位符的按「归一化占位符」比对（`${x}` 归一为 `{*}`）。

口径说明：统计包含注释块/模板字符串片段/正则/帮助文案等噪声，
用于工作量估算与趋势对比；验收以「页面 en 走查 + 覆盖测试白名单」为准。

用法（在仓库任意目录）：
    python scripts/i18n_scan.py                 # 汇总 + Top 40
    python scripts/i18n_scan.py --all           # 输出全部文件
    python scripts/i18n_scan.py --files settings-page.ts home-page.ts --samples 40
    python scripts/i18n_scan.py --json          # 机器可读（测试 / CI 用）
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

CJK = re.compile(r'[\u4e00-\u9fff]')
# 模板字符串 | 单引号字符串 | 双引号字符串
STR = re.compile(r"""`((?:\\`|(?!`).)*?)`|'((?:\\.|[^'\\\n])*)'|"((?:\\.|[^"\\\n])*)\"""", re.S)
PLACEHOLDER = re.compile(r'\{(\w+)\}')


def default_desk_dir() -> pathlib.Path:
    """<repo>/scripts/i18n_scan.py → <repo>/jslib/src/desk"""
    return pathlib.Path(__file__).resolve().parent.parent / 'jslib' / 'src' / 'desk'


def parse_ui_en_keys(text: str) -> set[str]:
    match = re.search(r'export const UI_EN[^{]*\{(.*?)\n\};', text, re.S)
    if not match:
        return set()
    block = match.group(1)
    keys = set()
    for mm in re.finditer(
            r"^\s{4}(?:'((?:[^'\\]|\\.)*)'|([A-Za-z_]\w*))\s*:", block, re.M):
        keys.add(mm.group(1) or mm.group(2))
    return keys


def parse_i18n_zh(text: str) -> tuple[set[str], set[str], set[str]]:
    """返回 (zh keys, zh 中含中文的译文值, en keys)"""
    zm = re.search(r'\bzh:\s*\{(.*?)\n    \},\n    en:', text, re.S)
    enm = re.search(r'\ben:\s*\{(.*?)\n    \},\n\};', text, re.S)
    zh_keys: set[str] = set()
    zh_values: set[str] = set()
    if zm:
        for line in zm.group(1).split('\n'):
            mm = re.match(r"^\s{8}'((?:[^'\\]|\\.)*)'\s*:\s*'(.*)',?\s*$", line)
            if mm:
                zh_keys.add(mm.group(1))
                if CJK.search(mm.group(2)):
                    zh_values.add(mm.group(2))
    en_keys: set[str] = set()
    if enm:
        en_keys = set(re.findall(r"^\s{8}'((?:[^'\\]|\\.)*)'\s*:", enm.group(1), re.M))
    return zh_keys, zh_values, en_keys


def parse_page_dicts(desk_dir: pathlib.Path) -> set[str]:
    """`i18n/*.ts` 页面词典（对象字面量的键，后续页面英文化使用）"""
    keys: set[str] = set()
    folder = desk_dir / 'i18n'
    if not folder.is_dir():
        return keys
    for path in sorted(folder.glob('*.ts')):
        text = path.read_text(encoding='utf-8', errors='ignore')
        text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
        text = re.sub(r'(?m)^\s*//.*$', '', text)
        for mm in re.finditer(r"(?m)^\s*(?:'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\")\s*:", text):
            raw = mm.group(1) if mm.group(1) is not None else mm.group(2)
            if raw and CJK.search(raw):
                keys.add(raw)
    return keys


def normalize(text: str) -> str:
    text = text.strip()
    text = re.sub(r'\$\{(?:[^{}]|\{[^{}]*\})*\}', '{*}', text)
    text = re.sub(r'\s+', ' ', text)
    return text


def normalize_template(text: str) -> str:
    """把 `{0}`/`{name}` 统一成 `{*}`，便于与源码模板串比对"""
    return normalize(PLACEHOLDER.sub('{*}', text))


def collect_dictionary(desk_dir: pathlib.Path) -> dict:
    ui_i18n = desk_dir / 'ui-i18n.ts'
    i18n = desk_dir / 'i18n.ts'
    ui_text = ui_i18n.read_text(encoding='utf-8', errors='ignore')
    i18n_text = i18n.read_text(encoding='utf-8', errors='ignore')
    ui_keys = parse_ui_en_keys(ui_text)
    zh_keys, zh_values, en_keys = parse_i18n_zh(i18n_text)
    page_keys = parse_page_dicts(desk_dir)
    pattern_count = len(re.findall(r'^\s{8}re:', ui_text, re.M))
    # en_keys 含大量中文兼容键（t('中文') 直查 I18N_DICTS.en），
    # 与运行时 lookupDict 一致，应计入已覆盖（只匹配中文，不会误把英文语义键当覆盖）。
    exact = set(ui_keys) | set(page_keys) | set(zh_values) | set(en_keys)
    templates = {normalize_template(k) for k in exact if PLACEHOLDER.search(k)}
    return {
        'ui_en': len(ui_keys),
        'ui_en_keys': ui_keys,
        'i18n_zh_keys': len(zh_keys),
        'i18n_en_keys': len(en_keys),
        'missing_en': len(zh_keys - en_keys),
        'page_dict_keys': len(page_keys),
        'patterns': pattern_count,
        'exact': exact,
        'templates': templates,
    }


def _is_covered_text(raw: str, dictionary: dict) -> bool:
    exact = dictionary['exact']
    templates = dictionary['templates']
    norm = normalize(raw)
    if norm in exact:
        return True
    if normalize_template(raw) in templates:
        return True
    # `·` 分隔的片段（状态栏 / 菜单后缀）：逐段翻译时每段命中即可 ✓
    if '·' in norm:
        parts = [part.strip() for part in norm.split('·') if part.strip()]
        if parts and any(CJK.search(part) for part in parts):
            return all(_is_covered_text(part, dictionary) for part in parts)
    # 与 UI 翻译层的去尾缀规则一致
    variants = [norm.rstrip('：:').strip(), norm.rstrip(' ✓').strip(),
                norm.rstrip('…').strip(), norm.rstrip('.').strip()]
    for cand in variants:
        if cand and cand in exact:
            return True
    return False


_JS_EXPR = re.compile(r'\$\{(?:[^{}]|\{[^{}]*\})*\}')
_HTML_TAG = re.compile(r'<[^>]*>', re.S)
_HTML_TEXT_ATTRS = re.compile(
    r'\b(?:title|placeholder|aria-label|alt)\s*=\s*"([^"]*)"', re.S)


def _html_fragments(raw: str) -> list[str] | None:
    """从 HTML 模板字面量里提取会在运行时变成文本节点 / 提示属性的中文片段。

    返回 None 表示这不是 HTML 字符串；返回空列表表示中文只出现在 `${...}` 表达式里
    （由表达式内的 tvT / ct 等自行翻译，不应按整段 HTML 误报未覆盖）。
    """
    if '>' not in raw or ('<' not in raw and not _HTML_TEXT_ATTRS.search(raw)):
        return None
    # 表达式保留成占位符：`<span>低${x}</span>` → 文本节点 `低{*}`，
    # 正好能和模板词典 `低{v1}` 归一化匹配。
    cleaned = _JS_EXPR.sub('{*}', raw)
    frags: list[str] = []
    for part in re.split(r'[<>]', cleaned):
        part = normalize(part)
        if part and CJK.search(part):
            # 属性片段交给下面按 title/placeholder 等单独提取
            if re.search(r'\b(?:title|placeholder|aria-label|alt|data-[\w-]+)\s*=', part):
                continue
            frags.append(part)
    for match in _HTML_TEXT_ATTRS.finditer(cleaned):
        part = normalize(match.group(1))
        if part and CJK.search(part):
            frags.append(part)
    return frags


def _expr_literals(raw: str) -> list[str]:
    """提取模板字符串 `${...}` 表达式里的中文字符串字面量（如三元分支 / 内联双语）。"""
    out: list[str] = []
    for em in _JS_EXPR.finditer(raw):
        expr = em.group(0)[2:-1]
        for sm in STR.finditer(expr):
            val = sm.group(1) if sm.group(1) is not None else (
                sm.group(2) if sm.group(2) is not None else sm.group(3))
            if val is None:
                continue
            value = val.replace('\\n', ' ').replace('\\t', ' ').strip()
            if value and CJK.search(value):
                out.append(value)
    return out


def is_covered(raw: str, dictionary: dict) -> bool:
    # 整串只有表达式（`${row.name || '策略'}`）时，运行时文本来自表达式本身，
    # 不按模板源码判断未覆盖（表达式里的中文由内联双语 / 词典兜底负责）。
    if re.fullmatch(r'\$\{(?:[^{}]|\{[^{}]*\})*\}', raw.strip()):
        return True
    if _is_covered_text(raw, dictionary):
        return True
    frags = _html_fragments(raw)
    if frags is None:
        return False
    # HTML 字符串：逐文本节点 / 提示属性检查，避免整段 HTML 误报
    return all(_is_covered_text(frag, dictionary) for frag in frags)


def scan_file(path: pathlib.Path, dictionary: dict) -> dict:
    text = path.read_text(encoding='utf-8', errors='ignore')
    stripped = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    stripped = re.sub(r'(?m)^\s*//.*$', '', stripped)
    literals: list[str] = []
    tokens = list(STR.finditer(stripped))
    index = 0
    while index < len(tokens):
        mm = tokens[index]
        raw = mm.group(1) if mm.group(1) is not None else (
            mm.group(2) if mm.group(2) is not None else mm.group(3))
        quote = stripped[mm.start()]
        # 合并单 / 双引号字面量拼接链（'第一段' + '第二段'），避免把
        # 词典里完整命中的整句误报成多个未覆盖片段。
        if quote in "'\"" and raw is not None:
            parts = [raw]
            last = mm
            end_index = index
            while end_index + 1 < len(tokens):
                nxt = tokens[end_index + 1]
                nq = stripped[nxt.start()]
                gap = stripped[last.end():nxt.start()]
                if nq not in "'\"" or not re.fullmatch(r'\s*\+\s*', gap):
                    break
                nr = nxt.group(1) if nxt.group(1) is not None else nxt.group(2)
                if nr is None:
                    break
                parts.append(nr)
                last = nxt
                end_index += 1
            if len(parts) > 1:
                joined = ''.join(parts)
                value = joined.replace('\\n', ' ').replace('\\t', ' ').strip()
                if value and CJK.search(value) and not is_covered(value, dictionary):
                    literals.append(value)
                index = end_index + 1
                continue
        if raw is not None and CJK.search(raw):
            value = raw.replace('\\n', ' ').replace('\\t', ' ').strip()
            if value:
                if quote == '`':
                    # 嵌套模板的 token 可能被内层反引号截断（`${a ? \`...\` : ...`）：
                    # 未闭合的 `${` 说明这是截断片段，跳过避免把 JS 源码当文案。
                    if raw.count('${') > raw.count('}'):
                        index += 1
                        continue
                    # 表达式里的中文字面量单独统计；模板本体只检查表达式之外的静态文字
                    for item in _expr_literals(raw):
                        literals.append(item)
                    static = normalize(raw)
                    if CJK.search(static):
                        literals.append(value)
                else:
                    literals.append(value)
        elif raw is not None and quote == '`':
            for item in _expr_literals(raw):
                literals.append(item)
        index += 1
    uniq = sorted(set(literals))
    uncovered = [item for item in uniq if not is_covered(item, dictionary)]
    return {
        'file': path.name,
        'literals': len(literals),
        'unique': len(uniq),
        'covered': len(uniq) - len(uncovered),
        'uncovered': len(uncovered),
        'uncovered_samples': uncovered,
    }


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:  # noqa: BLE001
        pass
    parser = argparse.ArgumentParser(description='minibt desk i18n 覆盖扫描（只读）')
    parser.add_argument('--desk-dir', type=pathlib.Path, default=default_desk_dir())
    parser.add_argument('--files', nargs='*', default=None, help='只列出这些文件的未覆盖样例')
    parser.add_argument('--samples', type=int, default=60, help='每个文件打印多少条样例（默认 60）')
    parser.add_argument('--top', type=int, default=40, help='默认表格输出前 N 个文件（默认 40）')
    parser.add_argument('--all', action='store_true', help='输出全部文件')
    parser.add_argument('--json', action='store_true', help='输出 JSON（机器可读）')
    args = parser.parse_args(argv)

    desk_dir: pathlib.Path = args.desk_dir
    if not desk_dir.is_dir():
        print(f'目录不存在: {desk_dir}', file=sys.stderr)
        return 2

    dictionary = collect_dictionary(desk_dir)
    # i18n 基础设施文件：自身就是词典或自带双语逻辑，不按「页面文案覆盖」统计
    skip = {
        'ui-i18n.ts', 'i18n.ts', 'ui-i18n-client.ts',
        'ui-dialogs.ts', 'desk-format.ts', 'chart-text-i18n.ts',
    }
    rows = []
    for path in sorted(desk_dir.glob('*.ts')):
        if path.name in skip:
            continue
        row = scan_file(path, dictionary)
        if row['unique']:
            rows.append(row)
    rows.sort(key=lambda r: (-r['uncovered'], r['file']))

    totals = {
        'files': len(rows),
        'literals': sum(r['literals'] for r in rows),
        'unique': sum(r['unique'] for r in rows),
        'covered': sum(r['covered'] for r in rows),
        'uncovered': sum(r['uncovered'] for r in rows),
    }
    totals['coverage_pct'] = round(
        totals['covered'] / max(1, totals['unique']) * 100, 1)

    if args.json:
        payload = {
            'dictionary': {
                'ui_en': dictionary['ui_en'],
                'i18n_zh_keys': dictionary['i18n_zh_keys'],
                'i18n_en_keys': dictionary['i18n_en_keys'],
                'missing_en': dictionary['missing_en'],
                'page_dict_keys': dictionary['page_dict_keys'],
                'patterns': dictionary['patterns'],
            },
            'totals': totals,
            'files': [{k: v for k, v in row.items() if k != 'uncovered_samples'}
                      for row in rows],
        }
        if args.files:
            by_name = {row['file']: row for row in rows}
            payload['samples'] = {
                name: by_name.get(name, {}).get('uncovered_samples', [])[:args.samples]
                for name in args.files
            }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"desk 目录: {desk_dir}")
    print(
        f"UI_EN 词条: {dictionary['ui_en']} · 页面词典: {dictionary['page_dict_keys']} · "
        f"PATTERNS: {dictionary['patterns']} · "
        f"I18N zh keys: {dictionary['i18n_zh_keys']} / en keys: {dictionary['i18n_en_keys']} "
        f"(缺 en: {dictionary['missing_en']})")
    print()
    limit = len(rows) if args.all else min(args.top, len(rows))
    print(f"{'file':34} {'lits':>5} {'uniq':>5} {'cov':>5} {'uncov':>5}")
    for row in rows[:limit]:
        print(f"{row['file']:34} {row['literals']:5} {row['unique']:5} "
              f"{row['covered']:5} {row['uncovered']:5}")
    if not args.all and len(rows) > limit:
        print(f"... 其余 {len(rows) - limit} 个文件用 --all 查看")
    print()
    print(f"TOTAL files={totals['files']} literals={totals['literals']} "
          f"unique={totals['unique']} covered_unique={totals['covered']} "
          f"uncovered_unique={totals['uncovered']}")
    print(f"rough unique coverage: {totals['coverage_pct']}%")

    if args.files:
        by_name = {row['file']: row for row in rows}
        for name in args.files:
            row = by_name.get(name)
            if not row:
                print(f"\n===== {name}: 没有含中文的字面量（或文件不存在）=====")
                continue
            samples = row['uncovered_samples']
            print(f"\n===== {name} uncovered ({len(samples)}) =====")
            for sample in samples[:args.samples]:
                print('  ', sample.replace('\n', ' ')[:160])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())