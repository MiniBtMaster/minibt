"""Audit docs/assets: sizes, references in docs, and MANIFEST coverage.

Usage (from the repository root)::

    python scripts/audit_assets.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
ASSETS = os.path.join(PKG, "docs", "assets")

MD_FILES = [
    "README.md", "README.zh-CN.md", "README.zh-TW.md", "README.ja.md",
    "README.ko.md", "README.es.md", "README.ru.md",
    "CHANGELOG.md", "RELEASE_NOTES.md",
    os.path.join("docs", "en", "README.md"),
    os.path.join("docs", "en", "global-preview.md"),
    os.path.join("docs", "assets", "README.md"),
]


def main() -> int:
    if not os.path.isdir(ASSETS):
        raise SystemExit("docs/assets not found")
    texts = {}
    seen_paths: set[str] = set()
    candidates = [os.path.join(PKG, rel) for rel in MD_FILES]
    docs_root = os.path.join(PKG, "docs")
    for folder, _dirs, files in os.walk(docs_root):
        if os.path.basename(folder) == "site":
            continue
        for name in files:
            if name.lower().endswith(".md"):
                candidates.append(os.path.join(folder, name))
    for path in candidates:
        real = os.path.normpath(os.path.abspath(path))
        if real in seen_paths or not os.path.isfile(real):
            continue
        seen_paths.add(real)
        rel = os.path.relpath(real, PKG)
        with open(real, encoding="utf-8") as handle:
            texts[rel] = handle.read()
    manifest = ""
    mpath = os.path.join(PKG, "MANIFEST.in")
    if os.path.isfile(mpath):
        with open(mpath, encoding="utf-8") as handle:
            manifest = handle.read()
    manifest_docs_line = next(
        (line.strip() for line in manifest.splitlines()
         if line.strip().startswith("recursive-include docs")), "")
    allowed_ext = {item[1:] for item in manifest_docs_line.split()[2:] if item.startswith('*.')} if manifest_docs_line else set()

    errors = []
    rows = []
    for name in sorted(os.listdir(ASSETS)):
        if name.lower() == "readme.md":
            continue
        path = os.path.join(ASSETS, name)
        if not os.path.isfile(path):
            continue
        size_kb = os.path.getsize(path) / 1024.0
        refs = []
        for rel, text in texts.items():
            if name in text or ("assets/" + name) in text:
                refs.append(rel)
        ext = os.path.splitext(name)[1].lower()
        manifest_ok = (not allowed_ext) or (ext in allowed_ext)
        if not refs:
            errors.append(f"{name}: not referenced in any tracked markdown doc")
        if not manifest_ok:
            errors.append(f"{name}: extension {ext} not covered by MANIFEST.in ({manifest_docs_line})")
        rows.append((name, size_kb, len(refs), "ok" if (refs and manifest_ok) else "WARN"))
    print(f"{'asset':32s} {'size KB':>9s} {'refs':>5s}  status")
    for name, size_kb, refs, status in rows:
        print(f"{name:32s} {size_kb:9.1f} {refs:5d}  {status}")
    total = sum(r[1] for r in rows)
    print(f"\n{len(rows)} assets, {total:.1f} KB total")
    for err in errors:
        print(f"[error] {err}")
    if errors:
        return 1
    print("MANIFEST docs line:", manifest_docs_line or "(none)")
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
