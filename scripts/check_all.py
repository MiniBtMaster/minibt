"""Local preflight: docs consistency + asset audit + docs/site generation check.

Does NOT touch git or network. Run from the repository root / package folder::

    python scripts/check_all.py
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)


def run(cmd: list[str], cwd: str | None = None) -> bool:
    print("$", " ".join(cmd))
    result = subprocess.run(cmd, cwd=cwd or PKG)
    return result.returncode == 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pytest", action="store_true",
                        help="also run the local docs/assets regression tests")
    args = parser.parse_args()
    ok = True
    ok = run([sys.executable, os.path.join(HERE, "check_docs.py")]) and ok
    ok = run([sys.executable, os.path.join(HERE, "audit_assets.py")]) and ok
    ok = run([sys.executable, os.path.join(HERE, "check_plugin_templates.py")]) and ok
    ok = run([sys.executable, os.path.join(HERE, "build_demo_storyboard.py"), "--check"]) and ok
    # docs site build is deterministic/local; regenerate only when markdown is present
    try:
        import markdown  # noqa: F401
        ok = run([sys.executable, os.path.join(HERE, "build_en_docs.py")]) and ok
        ok = run([sys.executable, os.path.join(HERE, "check_docs.py")]) and ok
    except ImportError:
        print("[skip] build_en_docs.py (markdown not installed)")
    if args.pytest:
        root = (PKG if os.path.isdir(os.path.join(PKG, "tests"))
                else os.path.dirname(PKG))
        tests = [
            os.path.join(root, "tests", "test_minibt_docs_consistency.py"),
            os.path.join(root, "tests", "test_minibt_assets_audit.py"),
            os.path.join(root, "tests", "test_minibt_desk_backtest_chart_inject.py"),
            os.path.join(root, "tests", "test_minibt_docs_site.py"),
        ]
        existing = [t for t in tests if os.path.isfile(t)]
        if existing:
            ok = run([sys.executable, "-m", "pytest", "-q", *existing], cwd=root) and ok
        else:
            print("[skip] regression tests not found next to package")
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
