#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --games env: -"""






import collections
import csv
import sys





INFERRED = {'AX': 'AX', 'AX?': 'AX', 'dsp-6f2b44fe': 'AX', 'dsp-13c914dd': 'AX', 'dsp-082257d9': 'AX', 'dsp-bfc2b23c': 'AX',
            'dsp-e5e20c67': 'Zelda', 'dsp-3f9c6287': 'Zelda', 'dsp-76677725': 'Zelda', 'dsp-20fa437f': 'Zelda',
            'dsp-711a07c1': 'Factor5?',


            'dsp-d0015f7e': 'Zelda', 'dsp-421a10a6': 'Zelda', 'dsp-38006df8': 'Zelda', 'dsp-9724a177': 'Zelda',
            'dsp-1a33734c': 'Zelda', 'dsp-3860be36': 'CARD', 'CARD-unlock': 'CARD'}
EMULATED = {'AX'}


def families(r):
    ""
    fam, inferred = set(), False
    for d in (r['dsp_programs'] or '').split(';'):
        if not d:
            continue
        if ':' in d:
            fam.add(d.split(':')[0])
        elif d in INFERRED:
            fam.add(INFERRED[d]); inferred |= d.startswith('dsp-') or d == 'AX?'
        else:
            fam.add('unknown'); inferred = True
    fam.discard('CARD'); fam.discard('GBA')
    return fam, inferred


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(2)
    rows = [r for r in csv.DictReader(open(a[0], encoding='utf-8', errors='replace'))]
    ok = [r for r in rows if r['status'] == 'ok']
    print(f'survey: {len(rows)} discs, {len(ok)} readable')
    if not ok:
        return
    seen = {}
    for r in ok:
        seen.setdefault(r['id'][:4], r)
    games = list(seen.values())
    print(f'distinct games (by 4-letter ID): {len(games)}')
    dsp = collections.defaultdict(list)
    for r in games:
        for d in (r['dsp_programs'] or '').split(';'):
            if d:
                dsp[d].append(r['title'])
    print('\nDSP programs found (games carrying each; AX = emulated):')
    for d, ts in sorted(dsp.items(), key=lambda x: -len(x[1])):
        print(f'  {d:16s} {len(ts):3d}  e.g. {", ".join(sorted(ts)[:4])}')
    gaps = collections.Counter()
    blocked = collections.defaultdict(list)
    n_inf = 0
    for r in games:
        g = []
        fam, inf = families(r)
        n_inf += inf
        r['_snd'] = '+'.join(sorted(fam)) or 'none found'
        if not fam & EMULATED:
            g.append('sound: ' + (r['_snd'] if fam else 'no program found (JSystem? scanner gap)'))
        if int(r['rel_modules'] or 0):
            g.append('REL modules')
        for x in g:
            gaps[x] += 1
        r['_gaps'] = g
        blocked[len(g)].append(r['title'])
    if n_inf:
        print(f'\n({n_inf} games classified from old fingerprints via the INFERRED table - re-run Survey Library '
              f'with the current gciso to confirm)')
    print('\nmissing features (games affected):')
    for k, n in gaps.most_common():
        print(f'  {k:24s} {n}')
    print(f'\ngames with NO known blocker (emulated sound, no REL): {len(blocked[0])}')
    print('  ' + ', '.join(sorted(blocked[0])[:30]) + (' ...' if len(blocked[0]) > 30 else ''))
    elf = [r['title'] for r in games if '.elf' in r['executables'].lower()]
    print(f'\nboot an ELF executable (EA style, like Nightfire): {len(elf)}')
    mk = collections.Counter(m for r in games for m in (r['engine_markers'] or '').split(';') if m)
    print('engine markers: ' + ', '.join(f'{k} {v}' for k, v in mk.most_common()))
    yrs = collections.Counter(r['os_build'].split()[2] if len(r['os_build'].split()) >= 3 else '?' for r in games)
    print('SDK (OS library) build year: ' + ', '.join(f'{k} {v}' for k, v in sorted(yrs.items())))
    maps = [r['title'] for r in games if int(r['map_files'] or 0)]
    print(f'discs shipping symbol map files (debugging gold): {len(maps)}  {", ".join(maps[:8])}')
    if '--games' in a:
        print()
        for r in sorted(games, key=lambda r: r['title']):
            print(f'  {r["id"]} {r["title"][:40]:40s} {r["_snd"][:22]:22s} REL {r["rel_modules"]:>3}  '
                  f'{"; ".join(r["_gaps"]) or "no known blocker"}')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); sys.exit(0)
    import os as _os
    sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    import clierr
    clierr.run(main)
