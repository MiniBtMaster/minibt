"""从源码**自动生成** minibt 的模块依赖图（Mermaid）+ 规模统计 ✓

为什么需要它：minibt 已经 40 多个模块、20 万行，手画的依赖图**几周就过期**。
这个脚本用 `ast` 静态扫描（不 import、几秒跑完），产出：

* `minibt_docs/docs/architecture/_modules.md`：Mermaid 依赖图 + 规模表 + 循环依赖
* 可选 `--dot out.dot`：同一份数据的 Graphviz 版本（方便贴到别处 / 离线渲染）

```bash
python scripts/gen_arch_deps.py                 # 写文档
python scripts/gen_arch_deps.py --check         # 只检查（过期 → 退出码 1，可挂 CI）
python scripts/gen_arch_deps.py --dot build/arch.dot --min-edge 3
```

规则：
* 节点 = **顶层**子包（`minibt.desk`）或顶层模块（`minibt.core`）；
* 边 = `import` 语句（`from ..x import y` / `from minibt.x import y` 都算），
  带引用次数；`--min-edge N` 以下的不画（大图才不会成"毛线球"）；
* 跳过 `build/`、`dist/`、`__pycache__`、`egg-info`、`tutorials/`。
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PACKAGE = REPO / 'minibt'
OUT = REPO / 'minibt_docs' / 'docs' / 'architecture' / '_modules.md'
SKIP_PARTS = ('build', 'dist', '__pycache__', 'egg-info', 'tutorials',
              'minibt_docs', 'tests')

#: 分层：`(subgraph id, 标题, 成员)` —— **id 必须 ASCII**，
#: 标题里可以有中文 / `/` / 括号（Mermaid 的 `subgraph id["标题"]` 语法 ✓）。
#: 以前直接把标题当 id（`subgraph AI_/_强化学习[...]`）→ 浏览器里报
#: 「Syntax error in text」（`/` 不是合法标识符）✗
LAYERS: dict[str, tuple[str, tuple[str, ...]]] = {
    'L_data': ('数据层', ('minibt.data', 'minibt.core', 'minibt.utils',
                          'minibt.other')),
    'L_ind': ('指标层', ('minibt.indicators', 'minibt.ta', 'minibt.ta_',
                         'minibt.zigzag', 'minibt.stop')),
    'L_strat': ('策略层', ('minibt.strategy', 'minibt.strategies',
                           'minibt.tradingsymtem', 'minibt.tradingstrategy',
                           'minibt.signals')),
    'L_run': ('执行 / 回测层', ('minibt.bt', 'minibt.btplot',
                                'minibt.optimization', 'minibt.tools')),
    'L_ai': ('AI / 强化学习', ('minibt.elegantrl', 'minibt.agents',
                               'minibt.muon')),
    'L_broker': ('行情与交易接口', ('minibt.stock_api', 'minibt.trader',
                                  'minibt.broker')),
    'L_desk': ('桌面终端（desk）', ('minibt.desk',)),
    'L_misc': ('其它', ()),
}


@dataclass
class Node:
    name: str
    files: int = 0
    lines: int = 0
    top: list[tuple[int, str]] = field(default_factory=list)


def _skip(path: Path) -> bool:
    return any(part in SKIP_PARTS for part in path.parts)


def node_of(module: str) -> str:
    """`minibt.desk.app` → `minibt.desk`；`minibt.core` → `minibt.core` ✓"""
    parts = module.split('.')
    if len(parts) <= 2:
        return '.'.join(parts[:2])
    return '.'.join(parts[:2])


LAZY_PARENTS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _scene(stack, path) -> str:
    """这条 import 是 顶层 / 函数内(惰性) / TYPE_CHECKING ✓"""
    for node in stack:
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name)                 and node.test.id == 'TYPE_CHECKING':
            return 'tc'
    if any(isinstance(node, LAZY_PARENTS) for node in stack):
        return 'lazy'
    return 'top'


def scan():
    """扫源码 → (节点, 边(按场景计数), 边位置) ✓

    边 = `(源, 目标)`；值 = `{'top': n, 'lazy': n, 'tc': n}`。
    区分场景很重要：**TYPE_CHECKING 的边运行时根本不存在**，
    而"惰性导入"正是打破循环的手段（画成虚线才能看出真实结构）。
    """
    nodes: dict[str, Node] = {}
    edges: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {'top': 0, 'lazy': 0, 'tc': 0})
    places: dict[tuple[str, str, str], str] = {}

    existing: set[str] = set()
    sources: list[tuple[Path, Path]] = []
    for path in sorted(PACKAGE.rglob('*.py')):
        relative = path.relative_to(PACKAGE)
        if _skip(relative):
            continue
        parts = list(relative.with_suffix('').parts)
        if parts and parts[-1] == '__init__':
            parts = parts[:-1]
        if parts:
            existing.add('minibt.' + '.'.join(parts))
        sources.append((path, relative))

    for path, relative in sources:
        module = 'minibt.' + '.'.join(relative.with_suffix('').parts)
        if module.endswith('.__init__'):
            module = module[:-len('.__init__')]
        name = node_of(module)
        node = nodes.setdefault(name, Node(name=name))
        try:
            source = path.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            continue
        node.files += 1
        lines = source.count(chr(10)) + 1
        node.lines += lines
        node.top.append((lines, str(relative)))

        package_parts = relative.parts[:-1]
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue

        def walk(current, stack):
            if isinstance(current, (ast.Import, ast.ImportFrom)):
                targets = []
                if isinstance(current, ast.ImportFrom):
                    if current.level:
                        base = list(package_parts)
                        cut = len(base) - (current.level - 1)
                        base = base[:max(cut, 0)]
                        if current.module:
                            targets = ['.'.join(
                                ['minibt', *base, *current.module.split('.')])]
                        else:
                            # `from . import render` 这种：names 可能是**子模块**
                            candidates = ['.'.join(['minibt', *base, alias.name])
                                          for alias in current.names]
                            targets = [name for name in candidates
                                       if name in existing]
                    elif (current.module or '').startswith('minibt'):
                        targets = [current.module]
                else:
                    targets = [alias.name for alias in current.names
                               if alias.name.startswith('minibt')]
                for target in targets:
                    target_node = node_of(target.strip('.'))
                    if (not target_node or target_node == name
                            or target_node == 'minibt'):
                        continue
                    scene = _scene(stack, path)
                    edges[(name, target_node)][scene] += 1
                    if scene != 'top':
                        places[(name, target_node, scene)] = (
                            f'{relative.as_posix()}:{current.lineno}')
            for child in ast.iter_child_nodes(current):
                walk(child, stack + [current])

        walk(tree, [])
    return nodes, edges, places


def layer_of(name: str) -> str:
    """模块 → 分层 id（`L_data` / `L_ind` …，未列出的归 `L_misc`）✓"""
    for layer_id, (_title, members) in LAYERS.items():
        if name in members:
            return layer_id
    return 'L_misc'


def _runtime(counts: dict[str, int]) -> int:
    """运行时真实存在的引用次数（TYPE_CHECKING 不算 ✓）"""
    return counts.get('top', 0) + counts.get('lazy', 0)


def cycles(edges: dict[tuple[str, str], dict[str, int]]
           ) -> list[tuple[str, str, str]]:
    """两个方向**运行时**都存在 → `(左, 右, 说明)` ✓

    `if TYPE_CHECKING:` 的边运行时不存在，不能算循环（以前误报过 logger ⇄ strategy ✗）。
    说明里标出"哪边是延迟导入"：全靠延迟导入的那对是**安全**的，
    两边都是顶层 import 的才是**真循环**（Python 会直接 ImportError）。
    """
    found: list[tuple[str, str, str]] = []
    for (left, right), counts in edges.items():
        if left >= right:
            continue
        back = edges.get((right, left))
        if not back or not _runtime(counts) or not _runtime(back):
            continue
        if counts['top'] and back['top']:
            note = '⚠️ 两边都是顶层 import（危险）'
        elif counts['top']:
            note = f'`{right}` 侧是延迟导入'
        elif back['top']:
            note = f'`{left}` 侧是延迟导入'
        else:
            note = '两边都是延迟导入'
        found.append((left, right, note))
    return sorted(found)


def render_mermaid(edges: dict[tuple[str, str], dict[str, int]],
                   min_edge: int = 1) -> str:
    """Mermaid 流程图：**实线 = 顶层依赖**，**虚线 = 靠函数内延迟导入** ✓

    TYPE_CHECKING 的边不画（运行时不存在），单独在表格里列。
    """
    solid = {pair: counts['top'] for pair, counts in edges.items()
             if counts['top'] >= min_edge}
    dashed = {pair: counts['lazy'] for pair, counts in edges.items()
              if counts['top'] == 0 and counts['lazy'] >= 1}
    nodes = sorted({name for pair in list(solid) + list(dashed) for name in pair})
    grouped: dict[str, list[str]] = defaultdict(list)
    for name in nodes:
        grouped[layer_of(name)].append(name)

    lines = ['```mermaid', 'flowchart LR']
    for layer_id, (title, _members) in LAYERS.items():
        members = grouped.get(layer_id) or []
        if not members:
            continue
        # ★ `subgraph <ASCII id>["中文标题"]`：id 不能含中文 / `/` ✗
        lines.append(f'  subgraph {layer_id}["{title}"]')
        lines.append('    direction TB')
        for name in members:
            short = name.split('.')[-1]
            lines.append(f'    {name.replace(".", "_")}["{short}"]')
        lines.append('  end')
    for (source, target), count in sorted(solid.items()):
        left, right = source.replace('.', '_'), target.replace('.', '_')
        lines.append(f'  {left} -->|{count}| {right}')
    for (source, target), count in sorted(dashed.items()):
        left, right = source.replace('.', '_'), target.replace('.', '_')
        lines.append(f'  {left} -.->|lazy {count}| {right}')
    lines.append('```')
    return chr(10).join(lines)


def render_dot(edges: dict[tuple[str, str], dict[str, int]],
               min_edge: int = 1) -> str:
    lines = ['digraph minibt {', '  rankdir=LR;',
             '  node [shape=box, fontname="Helvetica"];']
    for (source, target), counts in sorted(edges.items()):
        if counts['top'] >= min_edge:
            lines.append(f'  "{source}" -> "{target}" [label="{counts["top"]}"];')
        elif counts['lazy']:
            lines.append(f'  "{source}" -> "{target}" '
                         f'[label="lazy {counts["lazy"]}", style=dashed];')
    lines.append('}')
    return chr(10).join(lines)
def render_markdown(nodes: dict[str, Node],
                    edges: dict[tuple[str, str], dict[str, int]],
                    places: dict[tuple[str, str, str], str], *,
                    min_edge: int = 1) -> str:
    total_files = sum(node.files for node in nodes.values())
    total_lines = sum(node.lines for node in nodes.values())

    in_degree = Counter()
    out_degree = Counter()
    for (source, target), counts in edges.items():
        out_degree[source] += counts['top'] + counts['lazy']
        in_degree[target] += counts['top'] + counts['lazy']

    rows = []
    for name in sorted(nodes, key=lambda key: -nodes[key].lines):
        node = nodes[name]
        biggest = max(node.top, key=lambda item: item[0]) if node.top else (0, '')
        rows.append(f'| `{name}` | {layer_of(name)} | {node.files} | '
                    f'{node.lines:,} | {in_degree[name]} / {out_degree[name]} | '
                    f'`{biggest[1]}` |')

    # 延迟导入 / 仅类型检查的边：这是"循环依赖为什么没炸"的答案 ✓
    lazy_rows = []
    tc_rows = []
    for (source, target), counts in sorted(edges.items()):
        where = places.get((source, target, 'lazy'))
        if counts['lazy'] and where:
            lazy_rows.append(f'| `{source}` → `{target}` | {counts["lazy"]} | `{where}` |')
        where_tc = places.get((source, target, 'tc'))
        if counts['tc'] and where_tc:
            tc_rows.append(f'| `{source}` → `{target}` | `{where_tc}` |')
    if not lazy_rows:
        lazy_rows = ['| — | — | — |']
    if not tc_rows:
        tc_rows = ['| — | — |']

    loops = cycles(edges)
    loop_lines = [f'- `{left}` ⇄ `{right}`：{note}'
                  for left, right, note in loops] or ['- 无']

    solid = sum(1 for counts in edges.values() if counts['top'] >= min_edge)
    dashed = sum(1 for counts in edges.values()
                 if counts['top'] == 0 and counts['lazy'] >= 1)

    return f'''# minibt 模块依赖（自动生成）

> **本页由 `scripts/gen_arch_deps.py` 生成，请勿手改** ✓
> 统计口径：`minibt/` 下所有 `.py`（跳过 `build/`、`dist/`、`__pycache__`、egg-info）。
>
> 重新生成：`python scripts/gen_arch_deps.py`；只检查是否过期：
> `python scripts/gen_arch_deps.py --check`

## 规模总览

| 指标 | 值 |
| --- | --- |
| 顶层模块 / 子包 | **{len(nodes)}** 个 |
| `.py` 文件 | **{total_files}** 个 |
| 总行数 | **{total_lines:,}** 行 |
| **顶层依赖边**（实线，≥{min_edge} 次） | **{solid}** 条 |
| **靠延迟导入的边**（虚线） | **{dashed}** 条 |
| 仅 `TYPE_CHECKING` 的边（运行时不发生） | **{len(tc_rows) if tc_rows != ["| — | — |"] else 0}** 条 |

## 依赖图

{render_mermaid(edges, min_edge)}

> **实线** = 模块顶层 `import`（真依赖，改动要小心）；
> **虚线** = 只在函数 / 方法里延迟导入（**常见的"打破循环"手段**，见下一节）；
> `TYPE_CHECKING` 的边**不画**（运行时根本不存在，纯给类型检查器看）。

## 靠延迟导入维持的依赖（重点看这里）

| 依赖（源 → 目标） | 次数 | 位置 |
| --- | --- | --- |
{chr(10).join(lazy_rows)}

## 仅类型检查（`if TYPE_CHECKING:`）的边

| 依赖 | 位置 |
| --- | --- |
{chr(10).join(tc_rows)}

## 双向依赖（需要留意的耦合）

{chr(10).join(loop_lines)}

> 双向依赖不一定是 bug（Python 里常见的是"延迟导入"）；但如果**新增**了双向边、
> 又**不是**延迟导入，就很可能在某个导入顺序下炸（历史案例：
> `stop ⇄ indicators` 曾靠 `minibt/__init__.py` 的顺序侥幸成立）。

## 规模明细（按行数排序）

| 模块 | 分层 | 文件 | 行数 | 被依赖 / 依赖 | 最大文件 |
| --- | --- | --- | --- | --- | --- |
{chr(10).join(rows)}
'''


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='生成 minibt 模块依赖图（Mermaid）')
    parser.add_argument('--out', default=str(OUT))
    parser.add_argument('--min-edge', type=int, default=1,
                        help='少于 N 次的边不画（默认 1 = 全画）')
    parser.add_argument('--dot', default='', help='同时输出 Graphviz .dot')
    parser.add_argument('--check', action='store_true',
                        help='只检查文档是否过期（退出码 1 = 过期）')
    args = parser.parse_args(argv)

    nodes, edges, places = scan()
    text = render_markdown(nodes, edges, places, min_edge=args.min_edge)
    target = Path(args.out)

    if args.check:
        current = target.read_text(encoding='utf-8') if target.is_file() else ''
        if current != text:
            print(f'[FAIL] {target} 已过期（源码变了）→ 重新跑 '
                  '`python scripts/gen_arch_deps.py`')
            return 1
        print('[OK] 依赖图是最新的'
              f'（{len(nodes)} 个模块 / '
              f'{sum(n.lines for n in nodes.values()):,} 行）')
        return 0

    target.parent.mkdir(parents=True, exist_ok=True)
    # ★ 必须 LF：CRLF 会让 `check_mermaid.mjs` 的正则匹配不到块 ✗
    target.write_bytes(text.encode('utf-8'))
    print(f'已写 {target.relative_to(REPO)}'
          f'（{len(nodes)} 个模块 / {sum(n.lines for n in nodes.values()):,} 行）')
    if args.dot:
        dot = Path(args.dot)
        dot.parent.mkdir(parents=True, exist_ok=True)
        dot.write_bytes(render_dot(edges, args.min_edge).encode('utf-8'))
        print(f'已写 {dot}（Graphviz，可 `dot -Tsvg` 渲染）')
    return 0


if __name__ == '__main__':  # pragma: no cover
    sys.exit(main())
