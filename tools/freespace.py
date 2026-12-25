#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""





import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAIL_GB, WARN_GB = 1.5, 3.0


def check(path=ROOT, usage=shutil.disk_usage):
    ""
    free = usage(path).free / 2**30
    if free < FAIL_GB:
        return 'FAIL', f'only {free:.1f} GB free (need {FAIL_GB}) - delete scratch runs / build leftovers first (tools/cleanup.py)'
    if free < WARN_GB:
        return 'WARN', f'{free:.1f} GB free (under {WARN_GB} GB: long runs may fill the disk - tools/cleanup.py)'
    return 'PASS', f'{free:.1f} GB free'


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    lvl, msg = check()
    print(f'freespace: {lvl} ({msg})')
    sys.exit(1 if lvl == 'FAIL' else 0)
