#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --days --go env: -"""










import glob
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP_PATTERNS = ['aramtest_*', 'scanrun_*', 'scanruntest_*', 'fograngetest_*', 'rarctest_*', 'replay_*', 'intake_*',
                'probetest*', 'tmp*.rec', 'fogrange_*.png', 'gamecheck_*', 'smoketest_*', 'lookuptest*', 'dtktest*',
                'fpesttest*', 'switchsplit*', 'mutate_*', 'sentinel_jail_*', 'sandbox_*']


def derived_patterns():
    ""

    import re
    pats = set()
    for f in glob.glob(os.path.join(ROOT, 'tools', '*.py')) + glob.glob(os.path.join(ROOT, 'tools', 'audit', '*.py')):
        for pre in re.findall(r"""(?:mkdtemp|mkstemp|TemporaryDirectory|NamedTemporaryFile)\([^)]*prefix=['"]([A-Za-z0-9_.-]{3,})['"]""",
                              open(f, errors='replace').read()):
            pats.add(pre + '*')
    return sorted(pats)


def size(p):
    if os.path.isfile(p) or os.path.islink(p):
        return os.path.getsize(p) if os.path.isfile(p) else 0
    n = 0
    for dp, _, fs in os.walk(p):
        for f in fs:
            try:
                n += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    return n


def main():
    a = sys.argv[1:]
    if a and a[0] in ('-h', '--help'):
        print(__doc__); return 0
    days = float(a[a.index('--days') + 1]) if '--days' in a else 1.0
    go = '--go' in a
    cut = time.time() - days * 86400
    found = []
    for pat in TMP_PATTERNS + derived_patterns():
        found += glob.glob(os.path.join('/tmp', pat))
    found += glob.glob(os.path.join(os.path.dirname(ROOT), 'scanbacktest_*'))
    busy = time.time() - 600
    found = sorted(p for p in set(found) if (os.path.getmtime(p) < cut or days == 0) and os.path.getmtime(p) < busy)
    total = 0
    for p in found:
        s = size(p)
        total += s
        if go:
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) and not os.path.islink(p) else os.remove(p)
    if go:
        subprocess.run(['git', 'worktree', 'prune'], cwd=ROOT, capture_output=True)
    print(f'cleanup: {len(found)} leftover entries, {total / 1e9:.2f} GB' +
          (' removed' if go else ' (dry run - add --go to delete)') + f' (older than {days:g} day(s))')
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
