"""Lightweight docs/asset consistency checks for minibt (stdlib only).

Checks:
1. Relative markdown links / images in docs resolve to existing files.
2. Sample dataset names referenced in docs exist in data/test/*.csv.
3. Flags stale "not shipped yet" wording for known shipped items.

Usage (from the repository root / package folder)::

    python scripts/check_docs.py
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)

MD_FILES = [
    "README.md", "README.zh-CN.md", "README.zh-TW.md", "README.ja.md",
    "README.ko.md", "README.es.md", "README.ru.md",
    "DATA_SOURCES.md", "CONTRIBUTING.md",
    "SECURITY.md", "CODE_OF_CONDUCT.md",
]
DOC_DIRS = [os.path.join("docs",)]

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
SAMPLE_RE = re.compile(r"\bsample_[a-z0-9_]+_daily\b")
STALE_PATTERNS = [
    ("global sample pack not shipped", re.compile(
        r"global sample pack.{0,60}not shipped|not shipped yet.{0,80}sample",
        re.IGNORECASE | re.DOTALL)),
]


def _iter_md():
    for name in MD_FILES:
        path = os.path.join(PKG, name)
        if os.path.isfile(path):
            yield path
    for base in DOC_DIRS:
        root = os.path.join(PKG, base)
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                if name.lower().endswith(".md"):
                    yield os.path.join(dirpath, name)


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []
    data_test = os.path.join(PKG, "data", "test")
    if not os.path.isdir(data_test):
        data_test = os.path.join(PKG, "minibt", "data", "test")
    sample_names = {
        os.path.splitext(name)[0]
        for name in os.listdir(data_test)
        if name.lower().endswith(".csv")
    }
    checked_links = 0
    checked_files = 0
    for path in sorted(set(_iter_md())):
        checked_files += 1
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        for match in LINK_RE.finditer(text):
            target = match.group(1).strip().split()[0].strip("<>")
            if not target or target.startswith(
                    ("http://", "https://", "mailto:", "#")):
                continue
            target = target.split("#", 1)[0]
            if not target:
                continue
            checked_links += 1
            resolved = os.path.normpath(os.path.join(os.path.dirname(path), target))
            if not os.path.exists(resolved):
                rel = os.path.relpath(path, PKG)
                errors.append(f"{rel}: broken link -> {target}")
        for name in sorted(set(SAMPLE_RE.findall(text))):
            if name not in sample_names:
                rel = os.path.relpath(path, PKG)
                errors.append(f"{rel}: mentions {name} but data/test/{name}.csv "
                              "does not exist")
        rel = os.path.relpath(path, PKG)
        for label, pattern in STALE_PATTERNS:
            if pattern.search(text):
                warnings.append(f"{rel}: stale wording ({label})")

    print(f"checked {checked_files} markdown files, {checked_links} relative links")
    for warning in warnings:
        print(f"[warn] {warning}")
    for error in errors:
        print(f"[error] {error}")
    if errors:
        print(f"FAILED: {len(errors)} error(s)")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
