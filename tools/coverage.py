#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --write-tested env: -"""




import collections, glob, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'audit'))
_argv, sys.argv = sys.argv, ['harness', '1']
try:
    import harness
except ImportError:
    harness = None
sys.argv = _argv
TESTED_FILE = os.path.join(os.path.dirname(HERE), 'config', 'tested_forms.json')


def tested_keys():
    ""

    if harness is not None:
        return {key(w) for _, w, _ in harness.T}
    import json
    return set(json.load(open(TESTED_FILE, encoding='utf-8'))['forms'])
XO9 = {266, 40, 10, 8, 138, 136, 202, 200, 234, 232, 104, 235, 75, 11, 491, 459}
A5 = {18, 20, 21, 22, 23, 24, 25, 26, 28, 29, 30, 31}
PS5 = {10, 11, 12, 13, 14, 15, 18, 20, 21, 23, 24, 25, 26, 28, 29, 30, 31}
NAMES = {'3': 'twi', '17': 'sc', '31/598': 'sync', '19/150': 'isync', '31/83': 'mfmsr', '31/146': 'mtmsr',
         '63/26': 'frsqrte', '31/595': 'mfsr', '19/50': 'rfi', '4/24': 'ps_res', '31/371': 'mftb',
         '31/20': 'lwarx', '31/150': 'stwcx.', '31/86': 'dcbf', '31/54': 'dcbst', '31/470': 'dcbi', '31/982': 'icbi',
         '31/278': 'dcbt', '63/583': 'mffs', '63/711': 'mtfsf', '63/38': 'mtfsb1', '63/70': 'mtfsb0',
         '4/1014': 'dcbz_l', '59/24': 'fres', '63/24': 'fres', '4/26': 'ps_rsqrte', '31/339': 'mfspr',
         '31/467': 'mtspr', '31/210': 'mtsr', '31/597': 'lswi', '31/725': 'stswi'}

def key(w):
    op = w >> 26
    if op == 31:
        x9 = (w >> 1) & 0x1FF
        return f'31/{x9}' if x9 in XO9 else f'31/{(w >> 1) & 0x3FF}'
    if op == 19: return f'19/{(w >> 1) & 0x3FF}'
    if op == 63:
        x5 = (w >> 1) & 31
        return f'63/{x5}' if x5 in A5 else f'63/{(w >> 1) & 0x3FF}'
    if op == 59: return f'59/{(w >> 1) & 31}'
    if op == 4:
        x5, x6 = (w >> 1) & 31, (w >> 1) & 63
        if x5 in PS5: return f'4/{x5}'
        if x6 in (6, 7, 38, 39): return f'4x/{x6}'
        return f'4/{(w >> 1) & 0x3FF}'
    return str(op)

def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    if sys.argv[1] == '--write-tested':
        import json
        if harness is None:
            sys.exit('coverage: tools/audit/harness.py is not here - the list is written where the tests are')
        open(TESTED_FILE, 'w', encoding='utf-8').write(json.dumps({'forms': sorted(tested_keys())}, indent=1) + '\n')
        print(f'coverage: {len(tested_keys())} tested instruction forms -> {TESTED_FILE}'); return
    import clierr
    clierr.need(sys.argv[1])
    tested = tested_keys() | {'16', '18', '19/16', '19/528'}
    cnt = collections.Counter()
    for f in glob.glob(os.path.join(sys.argv[1], 'code_*.c')):
        for m in re.finditer(r'/\* ([0-9a-f]{8}) ([0-9a-f]{8}) \*/', open(f).read()):
            cnt[key(int(m.group(2), 16))] += 1
    total = sum(cnt.values())
    if not total:
        sys.exit(f'coverage: no generated code (code_*.c) in {sys.argv[1]} - port or build the game first')
    unt = {k: v for k, v in cnt.items() if k not in tested}
    print(f'reachable instructions: {total}, forms: {len(cnt)}, covered: {100 * (total - sum(unt.values())) / total:.3f}%')
    for k, v in sorted(unt.items(), key=lambda x: -x[1]):
        print(f'  {NAMES.get(k, "?"):10s} {k:8s} {v}')

if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); sys.exit(0)
    import clierr; clierr.run(main)
