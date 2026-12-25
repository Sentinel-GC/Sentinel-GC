#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --first --record --survey env: -"""




















import glob
import hashlib
import json
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
BASELINE = os.path.join(TOOLS, 'bugshape_baseline.json')
STATUSES = ('unique', 'candidate', 'added', 'rejected')


def game_dol(game):
    lj = os.path.join(ROOT, 'games', game, 'launch.json')
    if not os.path.exists(lj):
        return None
    a = json.load(open(lj)).get('args', [])
    return a[0] if a and os.path.exists(a[0]) else None


def code_of(dol):
    ""
    st = os.stat(dol)
    key = hashlib.sha1(f'{os.path.abspath(dol)}|{st.st_size}|{int(st.st_mtime)}'.encode()).hexdigest()[:16]
    cdir = os.path.join(ROOT, 'build', 'bugshape_cache'); cf = os.path.join(cdir, key + '.json')
    from elfimg import Image
    from funcs import Analysis
    img = Image(dol)
    ana = Analysis(img, log=lambda *a: None)
    if os.path.exists(cf):
        funcs = [tuple(x) for x in json.load(open(cf))]
    else:
        funcs = ana.find_functions()
        os.makedirs(cdir, exist_ok=True); json.dump(funcs, open(cf, 'w'))
    return ana.words, funcs


def fingerprint_dol(dol, addr):
    import sdknames
    words, funcs = code_of(dol)
    f = [(s, e) for s, e in funcs if s <= addr < e]
    if not f:
        return None
    s, e = f[0]
    ws = [words[a] for a in range(s, e, 4) if a in words]
    if len(ws) != (e - s) // 4:
        return None
    return {'routine': f'0x{s:08x}', 'size': e - s, 'checksum': f'0x{list(sdknames.checksum(ws))[-1]:08x}', 'first': f'0x{ws[0]:08x}'}


def roots(survey=None):
    ""
    out = []
    for lj in sorted(glob.glob(os.path.join(ROOT, 'games', '*', 'launch.json'))):
        g = os.path.basename(os.path.dirname(lj)); d = game_dol(g)
        if d:
            out.append((g, d))
    if survey:
        for d in sorted(glob.glob(os.path.join(survey, '*', 'main.dol'))):
            out.append(('survey ' + os.path.basename(os.path.dirname(d)), d))
    return out


def search(size, checksum, first=None, survey=None, log=None):
    import sdkscan
    shape = {'name': 'x', 'size': int(size), 'checksum': str(checksum)}
    if first:
        shape['first'] = str(first)
    hits = []
    for label, dol in roots(survey):
        try:
            words, funcs = code_of(dol)
        except Exception as x:
            if log:
                log(f'  {label}: not read ({type(x).__name__})')
            continue
        _, h = sdkscan.shape_patches(words, funcs, [shape])
        hits += [f'{label} 0x{a:08x}' for a in h.get('x', [])]
    return hits


def known():
    return json.load(open(os.path.join(TOOLS, 'knownshapes.json'))).get('shapes', [])


def candidate(game, bug, addr, survey=None, record=False):
    dol = game_dol(game)
    if not dol:
        return None, f'no converted code for {game} (games/{game}/launch.json)'
    fp = fingerprint_dol(dol, addr)
    if not fp:
        return None, f'{addr:#x} is in no function of {game}'
    fp['hits'] = search(fp['size'], fp['checksum'], fp['first'], survey)
    same = [k for k in known() if int(str(k['size'])) == fp['size'] and int(str(k['checksum']), 16) == int(fp['checksum'], 16)]
    others = [h for h in fp['hits'] if not h.startswith(game + ' ')]
    fp['status'] = 'added' if same else 'candidate' if others else 'unique'
    if record:
        p = os.path.join(ROOT, 'config', f'{game}.bugs.json')
        reg = json.load(open(p))
        hit = [b for b in reg['bugs'] if b.get('id') == bug]
        if not hit:
            return fp, f'no bug {bug!r} in config/{game}.bugs.json'
        hit[0]['shape'] = fp
        json.dump(reg, open(p, 'w'), indent=1, ensure_ascii=False); open(p, 'a').write('\n')
    return fp, None


def problems(root=None, baseline=None):
    ""
    root = root or ROOT; baseline = baseline or BASELINE
    base = set(json.load(open(baseline)).get('ids', [])) if os.path.exists(baseline) else set()
    fails, warns = [], []
    ks = {(int(str(k['size'])), int(str(k['checksum']), 16)) for k in known()}
    for p in sorted(glob.glob(os.path.join(root, 'config', '*.bugs.json'))):
        game = os.path.basename(p)[:-len('.bugs.json')]
        for b in json.load(open(p)).get('bugs', []):
            bid = b.get('id', '?'); sh = b.get('shape')
            if sh is None:
                if f'{game}:{bid}' not in base:
                    fails.append(f'{game}:{bid} has no "shape" (bugshape.py candidate {game} {bid} <routine addr> --record, '
                                 f'or "shape": {{"none": "why"}})')
                continue
            if isinstance(sh, dict) and 'none' in sh:
                if not str(sh['none']).strip():
                    fails.append(f'{game}:{bid}: "shape": {{"none": ...}} needs a reason')
                continue
            st = sh.get('status') if isinstance(sh, dict) else None
            if st not in STATUSES:
                fails.append(f'{game}:{bid}: shape status {st!r} (one of {", ".join(STATUSES)})'); continue
            if st == 'added' and (int(sh.get('size', 0)), int(str(sh.get('checksum', '0')), 16)) not in ks:
                fails.append(f'{game}:{bid}: shape "added" but knownshapes.json has no routine of size {sh.get("size")} checksum {sh.get("checksum")}')
            if st == 'rejected' and not str(sh.get('why', '')).strip():
                fails.append(f'{game}:{bid}: shape "rejected" needs a "why"')
            if st == 'candidate':
                warns.append(f'{game}:{bid}: shape candidate in {len(sh.get("hits", []))} place(s) - add to knownshapes.json or reject')
    return fails, warns


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    opt = lambda n: a[a.index(n) + 1] if n in a and a.index(n) + 1 < len(a) else None
    if a[0] == 'fingerprint' and len(a) >= 3:
        dol = game_dol(a[1])
        if not dol:
            print(f'bugshape: no converted code for {a[1]}'); return 1
        fp = fingerprint_dol(dol, int(a[2], 16))
        print(json.dumps(fp) if fp else f'bugshape: {a[2]} is in no function'); return 0 if fp else 1
    if a[0] == 'search' and len(a) >= 3:
        hits = search(int(a[1]), a[2], opt('--first'), opt('--survey'), log=print)
        print('\n'.join(hits) if hits else 'bugshape: no game has that routine'); return 0
    if a[0] == 'candidate' and len(a) >= 4:
        fp, err = candidate(a[1], a[2], int(a[3], 16), opt('--survey'), '--record' in a)
        if fp:
            print(json.dumps(fp, indent=1))
        if err:
            print('bugshape: ' + err); return 1
        print(f'bugshape: {fp["status"]}' + (' - recorded in config/%s.bugs.json' % a[1] if '--record' in a else ''))
        return 0
    if a[0] == 'check':
        fails, warns = problems()
        for x in fails:
            print('  FAIL ' + x)
        for x in warns:
            print('  WARN ' + x)
        print(f'bugshape: {"FAIL" if fails else "WARN" if warns else "PASS"} ({len(fails)} missing / wrong, {len(warns)} undecided)')
        return 1 if fails else 0
    print(__doc__); return 2


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
