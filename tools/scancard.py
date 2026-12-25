#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""





import collections
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGED = 'work/Desktop/Project Sentinel/support/scan_scorecard.jsonl'


def load(p):
    rows = []
    for l in open(p, errors='replace'):
        try:
            rows.append(json.loads(l))
        except ValueError:
            pass
    return rows


def summary(rows):
    seen = {}
    for r in rows:
        for e in r.get('events', []):
            seen.setdefault((r.get('game'), e['what']), dict(e, game=r.get('game'), time=r.get('time')))
    ev = list(seen.values())
    out = [f'scan scorecard: {len(rows)} sessions, {len(ev)} distinct things shown, '
           f'{sum(e["predicted"] for e in ev)} foreseen ({100 * sum(e["predicted"] for e in ev) / max(1, len(ev)):.0f} %)']
    for title, keyf in (('by kind', lambda e: e['kind']), ('by game', lambda e: e['game'])):
        g = collections.defaultdict(list)
        for e in ev:
            g[keyf(e)].append(e)
        out.append(f'  {title}: ' + ', '.join(f'{k} {sum(x["predicted"] for x in v)}/{len(v)}' for k, v in sorted(g.items())))
    miss = [e for e in ev if not e['predicted']]
    if miss:
        out.append('  not foreseen (each = a rule or test-run improvement to make):')
        out += [f'    {e["game"]}: {e["kind"]} {e["what"]} (first {e["time"]})' for e in miss[:20]]
    return '\n'.join(out)


def main():
    a = sys.argv[1:]
    if a and a[0] in ('-h', '--help'):
        print(__doc__); return 0
    p = a[0] if a else (STAGED if os.path.exists(STAGED) else os.path.join(ROOT, '..', 'support', 'scan_scorecard.jsonl'))
    if not os.path.exists(p):
        if a:
            sys.stderr.write(f'scancard.py: error: No such file or directory: {p}\n'); return 1
        print(f'scancard: no scorecard at {p} (runreport.py writes it after each session from v1.43z)'); return 0
    print(summary(load(p)))
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _o; sys.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import clierr
    clierr.run(main)
