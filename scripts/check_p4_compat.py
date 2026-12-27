#!/usr/bin/env python
"""P4-1 compatibility check: old imports, wrappers, deprecation registry."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    from minibt import DEPRECATIONS, deprecation_registry
    from minibt.desk import app as appmod
    from minibt.desk.app_helpers import (
        imported_indicator_entries_impl,
        strategy_choices_impl)
    checks = {
        'deprecations_nonempty': bool(DEPRECATIONS),
        'registry_copy': deprecation_registry() == DEPRECATIONS,
        'strategy_wrapper': appmod.strategy_choices([]) ==
            strategy_choices_impl([]),
        'indicator_wrapper': appmod.imported_indicator_entries(None) ==
            imported_indicator_entries_impl(None),
        'write_export_binary_exists': callable(
            getattr(appmod, '_write_export_binary', None)),
        'tk_choose_directory_exists': callable(
            getattr(appmod, '_tk_choose_directory', None)),
        'attach_wrapper': callable(
            getattr(appmod, '_attach_indicator_params', None)),
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        print('P4 compat missing: ' + ', '.join(failed), file=sys.stderr)
        return 1
    print(f'P4 compat OK ({len(checks)} checks)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
