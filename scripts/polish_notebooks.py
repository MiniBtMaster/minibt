"""把 `tutorials/**/*.ipynb` 统一成**教程格式**（`scripts/polish_notebooks.py` ✓）

参照 `tutorials/test/alpha.ipynb` 的写法，给每个 notebook 补齐：

1. **头部 markdown**：标题 / 一句话简介 / 「本次演示」要点 / 前置条件 / 对应文档；
2. **每个代码单元前**一个 `## N. 小节名`（小节名来自 `scripts/notebook_meta.py`，
   没写就按代码首行注释 / 表达式自动生成）；
3. **结尾 markdown**：小结 + 下一步（链接到相关章节）。

代码单元**原样保留**（含已有输出，正好当"预期结果"看 ✓）。

用法：

    py -3.12 scripts/polish_notebooks.py            # 只看统计
    py -3.12 scripts/polish_notebooks.py --write    # 写回 notebooks
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from notebook_meta import META  # noqa: E402

TUTORIALS = ROOT / 'tutorials'
NL = chr(10)

PRELUDE = """**前置条件**：`pip install minibt`（本页只用**内置数据**，
不需要联网 / 账号，也不会下单）。终端若为 GBK，先设 `PYTHONIOENCODING=utf-8`。"""


def md(text: str) -> dict:
    return {'cell_type': 'markdown', 'metadata': {}, 'source': text.splitlines(True)}


def _code(cell: dict) -> str:
    return ''.join(cell.get('source') or [])


def auto_label(cell: dict, index: int) -> str:
    """从代码里猜一个小节名（首行注释 / 首个表达式）✓"""
    text = _code(cell).strip()
    if not text:
        return f'步骤 {index}'
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('#'):
            title = line.lstrip('#').strip()
            if title:
                return title[:40]
        break
    first = text.splitlines()[0].strip()
    # `kline.macd(height=300)` → `kline.macd(...)`
    match = re.match(r'([A-Za-z_][\w.]*)\s*\(', first)
    if match:
        return f'`{match.group(1)}(…)`'
    if first.startswith(('import ', 'from ')):
        return '导入依赖'
    snippet = re.sub(r'\s+', ' ', first)[:40]
    return f'`{snippet}`' if snippet else f'步骤 {index}'


def is_header_cell(cell: dict) -> bool:
    return (cell.get('cell_type') == 'markdown'
            and ''.join(cell.get('source') or []).lstrip().startswith('# '))


def polish(path: pathlib.Path, meta: dict, write: bool) -> tuple[str, int]:
    nb = json.loads(path.read_text(encoding='utf-8'))
    cells = [c for c in nb.get('cells', []) if c.get('cell_type') in ('markdown', 'code')]
    code_count = sum(1 for c in cells if c['cell_type'] == 'code')
    has_header = bool(cells) and is_header_cell(cells[0])

    header = []
    if not has_header:
        header = [
            f"# {meta['title']}",
            '',
            meta['intro'],
            '',
            '**本次演示**',
            '',
            *[f'- {item}' for item in meta.get('bullets', [])],
            '',
            PRELUDE,
        ]
        if meta.get('doc'):
            header += ['', f"**对应文档**：[{meta['doc'].rsplit('/', 1)[-1]}]"
                           f"({meta['doc']})"]

    steps = list(meta.get('steps') or [])
    has_sections = any(
        ''.join(c.get('source') or []).lstrip().startswith('## ')
        for c in cells if c['cell_type'] == 'markdown')
    out: list[dict] = []
    if header:
        out.append(md(NL.join(header) + NL))
    step_index = 0
    trailing = []
    for cell in cells:
        if cell['cell_type'] == 'code':
            step_index += 1
            label = (steps[step_index - 1] if step_index - 1 < len(steps)
                     else auto_label(cell, step_index))
            # 标签里自带序号（①/②/1.）→ 去掉，统一用 `## N. 标题` ✓
            label = re.sub(r'^[\s①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳㉑㉒㉓㉔㉕㉖㉗㉘㉙㉚㉛㉜㉝㉞㉟㊱㊲㊳㊴㊵㊶㊷㊸㊹㊺㊻㊼㊽㊾㊿]+',
                           '', str(label)).strip() or f'步骤 {step_index}'
            if not has_sections:            # 已有分节 → 保留原样 ✓
                out.append(md(f'## {step_index}. {label}{NL}'))
            out.append(cell)
        else:
            text = ''.join(cell.get('source') or [])
            if text.lstrip().startswith('## 在 desk 里可以继续做什么'):
                trailing.append(cell)       # 已有的"还能做什么"放最后 ✓
                continue
            out.append(cell)

    tail = []
    if meta.get('summary'):
        tail += ['## 小结', '', *[f'- {item}' for item in meta['summary']], '']
    tail += [
        '## 下一步',
        '',
        '- 想把结论画进桌面端：见 [1.33 Gui.Desk]'
        '(../minibt_docs/docs/minibt_basic/1.33minibt_desk_gui.md)；',
        '- 想找其它例子：看 [`tutorials/README.md`](../README.md) 的目录表；',
        '- 有疑问 / 想补充：[提 Issue](https://github.com/MiniBtMaster/minibt/issues)。',
    ]
    out.extend(trailing)
    out.append(md(NL.join(tail) + NL))

    nb['cells'] = out
    nb.setdefault('metadata', {})
    nb['metadata'].setdefault('language_info', {'name': 'python'})
    if write:
        path.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + NL,
                        encoding='utf-8')
    return path.relative_to(ROOT).as_posix(), code_count


def main(argv: list[str]) -> int:
    write = '--write' in argv
    missing = []
    total = 0
    for path in sorted(TUTORIALS.rglob('*.ipynb')):
        if '__pycache__' in path.parts:
            continue
        key = path.relative_to(TUTORIALS).as_posix()   # `test/alpha.ipynb`
        nb_peek = json.loads(path.read_text(encoding='utf-8'))
        md_cells = sum(1 for c in nb_peek.get('cells', [])
                       if c.get('cell_type') == 'markdown')
        meta = META.get(key)
        if meta is None:
            # 已经是教程格式（≥3 个 markdown 单元）→ 保持原样 ✓
            if md_cells >= 3:
                continue
            missing.append(key)
            continue
        name, codes = polish(path, meta, write)
        total += codes
        print(f'{name:<54} 代码单元 {codes:>3}')
    print(f'合计：{len(META)} 个 notebook / {total} 个代码单元')
    if missing:
        print('⚠ 没有元信息（保持原样）：')
        for item in missing:
            print('   ', item)
    if not write:
        print('（--write 才会写回文件）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
