"""在 Python 3.9 上定位「mkdocs 构建崩在 html.parser」的那一行（排查工具 ✓）

背景
----
mkdocs 1.6 的 `_RawHTMLPreprocessor` 会把**原始 markdown** 整篇喂给
`html.parser`（为收集锚点 id）。Python 3.9 的
`HTMLParser.check_for_whole_start_tag()` 在某些"半合法标签"上会
`raise AssertionError("we should not get here!")`（3.10+ 改成了返回 `i + 1`），
于是整站构建直接挂掉，报错只指到 `changelog.md` 这种"第一个撞上的页面" ✗

用法（在 `minibt_docs/` 目录下）：

    python3 ../scripts/find_docs_bad_html.py             # 用当前目录的 mkdocs.yml
    python3 ../scripts/find_docs_bad_html.py --fix-tag   # 顺手把坏标签当普通文本跳过（能出站）

输出示例：

    !!! docs/changelog.md 第 446 行触发 AssertionError('we should not get here!')
    !!! 内容： ... `kline.tradingsystem.<分类>_<系统>()` ...

拿到行号后把那段里的 `<` 换成 `&lt;`（代码块/反引号外的），或改写占位符
（例如 `<分类>` → `分类`）即可 ✓
"""
from __future__ import annotations

import sys

import mkdocs.config
import mkdocs.structure.files as files_mod
import mkdocs.structure.pages as pages


def _patch(fix_tag: bool) -> None:
    original = pages._RawHTMLPreprocessor

    class Reporting(original):
        def run(self, lines):                     # noqa: D102
            parser = pages._HTMLHandler()
            for index, line in enumerate(lines, 1):
                try:
                    parser.feed(line + '\n')
                except AssertionError as error:
                    print(f"!!! 第 {index} 行触发 {error!r}")
                    print(f"!!! 内容：{line[:220]}")
                    if not fix_tag:
                        raise
                    # 把这一行整行当普通文本（跳过解析），继续构建 ✓
                    continue
            parser.close()
            self.present_anchor_ids = parser.present_anchor_ids
            return lines

    pages._RawHTMLPreprocessor = Reporting


def main(argv: list[str]) -> int:
    fix_tag = '--fix-tag' in argv
    _patch(fix_tag)
    from mkdocs.__main__ import cli               # noqa: PLC0415

    sys.argv = ['mkdocs', 'build', *[a for a in argv if not a.startswith('--fix-tag')]]
    cli()
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
