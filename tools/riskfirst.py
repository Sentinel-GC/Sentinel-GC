#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""







import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMPS = [os.path.join(ROOT, 'build', 'gamecheck.json'), os.path.join(ROOT, 'build', 'deepcheck.json')]
HISTORY = os.path.join(ROOT, 'build', 'riskhistory.json')
KEEP = 5


def risky(stamps=None):
    ""

    out = {}
    for p in stamps or STAMPS:
        try:
            d = json.load(open(p))
        except (OSError, ValueError):
            continue
        for row in d.get('results', []):
            row = list(row)
            if len(row) == 4:
                if row[0] != 'boot':
                    continue
                row = row[1:]
            if len(row) < 3:
                continue
            name, ok, text = row[0], row[1], str(row[2])
            game = re.sub(r' \((old )?state\)$', '', str(name))
            if ok is False or 'FLAKY' in text:
                out.setdefault(game, f'{os.path.basename(p)}: {name} {"FAIL" if ok is False else "FLAKY"}')
    return out


def history(path=None):
    try:
        h = json.load(open(path or HISTORY))
        return h if isinstance(h, list) else []
    except (OSError, ValueError):
        return []


def record(stamp, path=None):
    ""
    p = path or os.path.join(os.path.dirname(os.path.abspath(stamp)), 'riskhistory.json')
    h = history(p) + [{'stamp': os.path.basename(stamp), 'risky': risky([stamp])}]
    h = h[-KEEP:]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(h, open(p, 'w'), indent=1)


def order(names, stamps=None, hist=None):
    ""
    r = risky(stamps)
    for run in history(hist)[-KEEP:]:
        for g, why in (run.get('risky') or {}).items():
            r.setdefault(g, why + ' (an earlier run)')
    return [g for g in names if g in r] + [g for g in names if g not in r]


def main():
    r = risky()
    for run in history()[-KEEP:]:
        for g, why in (run.get('risky') or {}).items():
            r.setdefault(g, why + ' (an earlier run)')
    if not r:
        print('riskfirst: nothing failed or was flaky in the last gamecheck / deep run - the usual order')
        return 0
    for g, why in r.items():
        print(f'  {g}: {why}')
    print(f'riskfirst: {len(r)} game(s) go first')
    return 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
