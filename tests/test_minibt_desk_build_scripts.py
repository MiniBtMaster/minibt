# coding: utf-8
"""构建脚本加固 + 体积预算（用户 2026-12-26）✓

本机踩过的坑：空闲内存 < 3.5GB 时**并发 2 会卡死**（子进程 CPU 不再增长），
单个入口偶尔超时挂住 / `WinError 1455 页面文件太小` →
`build.mjs` 现在按空闲内存**自适应并发**、每个入口带**超时 + 重试 + 降 heap**、
并支持 `BUILD_ONLY` 单独重跑失败项 ✓
"""
from __future__ import annotations

import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(rel: str) -> str:
    return io.open(os.path.join(ROOT, rel), encoding='utf-8').read()


def test_build_script_is_memory_adaptive_and_retries():
    src = _src('jslib/scripts/build.mjs')
    # ① 按空闲内存自适应并发 / heap
    assert "import os from 'node:os';" in src
    assert 'os.freemem()' in src
    assert 'LOW_MEM_MB = 3500' in src
    assert '(lowMem ? 1 : 2)' in src          # 内存低 → 串行
    assert '(lowMem ? 1600 : 2560)' in src    # heap 也跟着降
    # ② 超时 + 重试 + 降一档 heap
    assert 'BUILD_TIMEOUT_MS' in src
    assert 'BUILD_RETRIES' in src
    assert "child.kill('SIGKILL')" in src
    assert 'heapMb = Math.max(1200, Math.round(heapMb * 0.75));' in src
    # ③ 只建部分入口 / 失败可单独重跑
    assert 'BUILD_ONLY' in src
    assert 'BUILD_ONLY=' in src               # 失败提示里给出重跑命令
    # ④ 进度 + 自适应信息打印出来（排查时看得见）
    assert '[build] 进度' in src
    assert '空闲内存' in src


def test_postbuild_budget_has_no_known_overflow():
    src = _src('jslib/scripts/postbuild.mjs')
    m = re.search(r'const BUDGET_KB = \{(.*?)\n\};', src, re.S)
    assert m, 'BUDGET_KB 表没找到'
    table = dict(re.findall(r"'([\w.-]+)'\s*:\s*(\d+)", m.group(1)))
    # 报价页英文词典 47.1KB → 预算提到 56（并注明再涨要拆词典）
    assert int(table['desk-quote-en.js']) == 56
    assert '拆词典' in src
    # 其余关键 chunk 预算都还在表里（别被误删）
    for name in ('desk.js', 'desk.css', 'desk-editor.js', 'desk-quote.js',
                 'desk-settings.js', 'desk-chart-core.js'):
        assert name in table, name
