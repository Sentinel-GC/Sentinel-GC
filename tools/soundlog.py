#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --late env: -"""









import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import sys


def read(path):
    ""
    out = []
    for line in open(path, encoding='utf-8', errors='replace'):
        if line.startswith('#') or not line.strip():
            continue
        p = line.rstrip('\n').split('\t')
        if len(p) < 9:
            continue
        try:
            out.append({'field': int(p[0]), 'voice': p[1], 'sample': p[2], 'fmt': p[3], 'loop': p[4] == '1',
                        'stream': p[5] == '1', 'ratio': int(p[6], 16), 'queued': int(p[7]), 'underruns': int(p[8])})
        except ValueError:
            continue
    return out


def at(field):
    s = field / 60.0
    return f'{int(s // 60)}:{s % 60:04.1f}'


def summary(rows, late=150):
    ""
    if not rows:
        return ['soundlog: no sound starts in this log']
    q = sorted(r['queued'] for r in rows if r['queued'] >= 0)
    pct = (lambda f: q[min(len(q) - 1, int(len(q) * f))]) if q else (lambda f: -1)
    samples = {}
    for r in rows:
        samples.setdefault(r['sample'], []).append(r)
    L = [f'soundlog: {len(rows)} sound starts, {len(samples)} different sounds, game time {at(rows[0]["field"])} - '
         f'{at(rows[-1]["field"])}',
         f'  heard after (ms queued for the PC when started): median {pct(0.5)}, 90 % {pct(0.9)}, worst {q[-1] if q else -1}']
    lates = [r for r in rows if r['queued'] >= late]
    L.append(f'  started {late} ms or more before they could be heard: {len(lates)}')
    shown, last = 0, -10 ** 9
    for r in lates:
        if r['field'] - last > 120 and shown < 10:
            n = sum(1 for x in lates if 0 <= x['field'] - r['field'] <= 120)
            L.append(f'    {at(r["field"])} (field {r["field"]}): {n} start(s), up to '
                     f'{max(x["queued"] for x in lates if 0 <= x["field"] - r["field"] <= 120)} ms late')
            shown += 1
        last = r['field'] if r['field'] - last > 120 else last
    under = [r for i, r in enumerate(rows) if i and r['underruns'] > rows[i - 1]['underruns']]
    L.append(f'  output ran dry {rows[-1]["underruns"] - rows[0]["underruns"]} time(s) during the log; '
             f'{len(under)} start(s) came right after one')
    for r in under[:5]:
        L.append(f'    {at(r["field"])} (field {r["field"]}): sound {r["sample"]} after underrun {r["underruns"]}')
    top = sorted(samples.items(), key=lambda kv: -len(kv[1]))[:8]
    L.append('  most played: ' + ', '.join(f'{s} x{len(v)}' + (' (stream)' if v[0]['stream'] else '') for s, v in top))
    return L


def compare(a, b):
    ""
    ka = [(r['field'], r['sample']) for r in a]
    kb = [(r['field'], r['sample']) for r in b]
    for i, (x, y) in enumerate(zip(ka, kb)):
        if x != y:
            return False, (f'soundlog compare: DIFFERENT at start {i + 1}: {x[1]} on field {x[0]} vs {y[1]} on field {y[0]} '
                           f'({at(min(x[0], y[0]))})')
    if len(ka) != len(kb):
        n = min(len(ka), len(kb))
        return False, f'soundlog compare: the first {n} starts match, then one log goes on ({len(ka)} vs {len(kb)} starts)'
    return True, f'soundlog compare: SAME - {len(ka)} sound starts on the same fields'


def main():
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'summary':
        late = int(a[a.index('--late') + 1]) if '--late' in a else 150
        print('\n'.join(summary(read(a[1]), late)))
        return 0
    if len(a) >= 3 and a[0] == 'compare':
        same, text = compare(read(a[1]), read(a[2]))
        print(text)
        return 0 if same else 1
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
