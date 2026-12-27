"""算"搬迁成本"：从若干类/函数出发，**传递闭包**要带多少行一起搬 ✓

为什么需要：`minibt/utils.py` 里有些东西看起来是一小块（比如 `Broker`），
但它引用 `Base`，`Base` 用 `StrategyInstances`，`Broker` 又用 `Config`/`Orders`/
`DataSetBase`… —— 真正能独立搬走的最小集合得算出来，不能凭感觉。

```bash
# 假设把 Broker/BtAccount 搬走，需要一起搬哪些、共多少行？
python scripts/arch_frontier.py --start Broker,BtAccount

# 看其它候选（可给任意顶层名字）
python scripts/arch_frontier.py --start DataSetBase,Quotes --start-span
python scripts/arch_frontier.py --start Config --json
```

输出示例（本仓库 2026-11-24）：

```
trading-core（Base/Broker/BtAccount/…）: 30 个名字 / 2,699 行（占 utils 28%）
  需要一起搬：BtID, DataFrameSet, DataSetBase, IndSetting, OrderedAddict,
              Quotes, SIGNAL_Str, SignalLabel, SignalText, SpanList, SpanStyle,
              SymbolInfo, TradeMarkerStyle, TradeStyle, normalise_signal_text_style, …
```

结论：**这 30 个名字是一个强连通块**（无论从哪个人出发，闭包都一样），
所以"拆 account"不是切一小片，而是要一次性搬 28% 的 utils → 适合放到 2.0。
"""
from __future__ import annotations

import argparse
import ast
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_FILE = REPO / 'minibt' / 'utils.py'


def _defined(node: ast.AST) -> list[str]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.Assign):
        return [target.id for target in node.targets if isinstance(target, ast.Name)]
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return [node.target.id]
    return []


def _local_names(node: ast.AST) -> set[str]:
    """节点内部自己定义的名字（函数名 / 类名 / 参数 / 赋值）→ 不算外部依赖 ✓"""
    found: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef,
                              ast.ClassDef)):
            found.add(child.name)
        elif isinstance(child, ast.arg):
            found.add(child.arg)
        elif isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
            found.add(child.id)
    return found


def index(source: str) -> dict[str, dict]:
    """顶层名字 → {refs: 引用的其它顶层名字, size: 行数, line: 起始行} ✓"""
    tree = ast.parse(source)
    info: dict[str, dict] = {}
    for node in tree.body:
        names = _defined(node)
        if not names:
            continue
        local = _local_names(node)
        refs = {child.id for child in ast.walk(node)
                if isinstance(child, ast.Name)} - local - set(names)
        for name in names:
            info[name] = {'refs': refs, 'size': getattr(node, 'end_lineno',
                                                       node.lineno) - node.lineno + 1,
                          'line': node.lineno}
    return info


def closure(info: dict[str, dict], roots) -> set[str]:
    """传递闭包：从 roots 出发，把所有（直接/间接）引用到的顶层名字收进来 ✓"""
    seen: set[str] = set()
    stack = list(roots)
    while stack:
        name = stack.pop()
        if name in seen or name not in info:
            continue
        seen.add(name)
        stack.extend(info[name]['refs'] - seen)
    return seen


def report(info: dict[str, dict], roots, total_lines: int) -> dict:
    names = closure(info, roots)
    size = sum(info[name]['size'] for name in names)
    return {'roots': list(roots), 'names': sorted(names),
            'count': len(names), 'lines': size,
            'percent': round(size * 100 / total_lines, 1) if total_lines else 0.0,
            'outsideRoots': sorted(names - set(roots))}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description='算某个类/函数的搬迁成本（传递闭包）')
    parser.add_argument('--file', default=str(DEFAULT_FILE))
    parser.add_argument('--start', action='append', default=[],
                        required=True, help='起点名字（可多次 / 逗号分隔）')
    parser.add_argument('--span', action='store_true',
                        help='同时打印每个名字的行号与行数')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)

    path = pathlib.Path(args.file)
    if not path.is_file():
        raise SystemExit(f'找不到文件：{path}')
    source = path.read_text(encoding='utf-8')
    info = index(source)
    roots: list[str] = []
    for item in args.start:
        roots.extend(part.strip() for part in str(item).split(',') if part.strip())
    missing = [name for name in roots if name not in info]
    if missing:
        raise SystemExit(f'这些名字不在 {path.name} 的顶层：{missing}')

    data = report(info, roots, source.count(chr(10)) + 1)
    data['file'] = str(path)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    print(f'{path.name}：从 {", ".join(roots)} 出发')
    print(f'  闭包 {data["count"]} 个名字 / {data["lines"]} 行'
          f'（占全文 {data["percent"]}%）')
    print('  需要一起搬：' + ', '.join(data['outsideRoots']))
    if args.span:
        print()
        for name in data['names']:
            item = info[name]
            print(f'  {item["line"]:6d}..{item["line"] + item["size"] - 1:6d}'
                  f'  {item["size"]:5d} 行  {name}')
    return 0


if __name__ == '__main__':  # pragma: no cover
    sys.exit(main())
