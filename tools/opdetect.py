#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json --log --out --say env: -"""




















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, os, re, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)


SYMPTOMS = [
    ('crash', re.compile(r'indirect call to unknown address ([0-9a-f]{8})', re.I)),
    ('crash', re.compile(r'ppc_unimpl.*?(?:at |pc )?([0-9a-f]{8})', re.I)),
    ('crash', re.compile(r'\b(?:CRASH|crashed|segmentation fault|access violation|unhandled exception)\b.*?(?:at |pc |lr )?(8[0-1][0-9a-f]{6})?', re.I)),
    ('not emulated', re.compile(r'not emulated[^\n]*?(8[0-1][0-9a-f]{6})?', re.I)),
    ('replay left its recording', re.compile(r'\[replay\] (?:DIVERGED|STALLED)[^\n]*|\[clip\] NOT YOUR PLAY[^\n]*')),
    ('snapshot not taken', re.compile(r'\[state\] (?:Snapshot|Rewind point) skipped[^\n]*?(?:at |thread at )(8[0-1][0-9a-f]{6})', re.I)),
    ('state link not proven', re.compile(r'\[state\] chain link not proven: (8[0-1][0-9a-f]{6})')),
    ('hang', re.compile(r'\b(?:hung|HANG|no progress|stuck|watchdog)\b[^\n]*?(8[0-1][0-9a-f]{6})?', re.I)),
    ('pre-flight FAIL', re.compile(r'\[FAIL\][^\n]*?(?:at |code at )([0-9a-f]{8})', re.I)),
    ('slowdown marked', re.compile(r'(?:SLOWDOWN|FREEZE|sound crackle)[^\n]*')),
    ('desync', re.compile(r'\b(?:desync|out of sync|GX FIFO|fifo overflow|bad GX command)\b[^\n]*', re.I)),
]
ADDR = re.compile(r'(?<![0-9a-fA-Fx])(8[0-1][0-9a-fA-F]{6}|9[0-9a-fA-F]{7})(?![0-9a-fA-F])')
MAX_LINES = 400


def gdir(game):
    import sentinel_operator
    return sentinel_operator.gdir(game)


def read_symptoms(text):
    ""
    out, seen = [], {}
    for ln in text.splitlines()[:200000]:
        if ln.startswith(('[perf]', '[stats]', '[prof]')):
            continue
        for kind, rx in SYMPTOMS:
            m = rx.search(ln)
            if not m:
                continue
            key = (kind, re.sub(r'\d+', '#', ln.strip())[:160])
            if key in seen:
                out[seen[key]][3] += 1
                break
            addrs = sorted({a.lower() for a in ADDR.findall(ln)})
            seen[key] = len(out)
            out.append([kind, ln.strip()[:240], addrs, 1])
            break
    return out


def routines(game, addrs):
    ""
    out = {}
    try:
        import addrnames
        N = addrnames.load(game)
    except Exception:
        N = None
    try:
        import opsig
        S = opsig.build(game)['sigs']
        starts = sorted(S)
        idx = opsig.index()
    except Exception:
        S, starts, idx = {}, [], {}
    import bisect
    for a in addrs:
        x = int(a, 16)
        nm = N.name(x) if N else None
        tw = []
        if starts:
            i = bisect.bisect_right(starts, x) - 1
            if i >= 0:
                f = starts[i]
                h, n = S[f]
                if x < f + 4 * n:
                    tw = sorted({g for g, _ in idx.get(h, []) if g != game}) if n >= 6 else []
                    if not nm and x == f:
                        nm = f'f_{f:08x}'
                    elif not nm:
                        nm = f'f_{f:08x}+0x{x - f:x}' if x != f else f'f_{f:08x}'
        if nm or tw:
            out[a] = {'name': nm, 'twins': tw}
    return out


def ghidra_says(game, addrs):
    ""
    try:
        j = json.load(open(os.path.join(gdir(game), 'ghidra_switches.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return []
    txt = json.dumps(j)
    return [a for a in addrs if a in txt.lower()]


def dolphin_says(game):
    try:
        import dolphinini
        gid = dolphinini.game_id(game)
        if isinstance(gid, tuple):
            gid, rev = gid
        else:
            rev = 0
        if not gid:
            return []
        info = dolphinini.parse(gid, rev)
        return [l for l in dolphinini.report_lines(info, game) if l.strip()][:14]
    except Exception:
        return []


def operator_knows(game):
    try:
        import sentinel_operator
        lib = sentinel_operator.collect(game, write=False)
        return [f'{e["role"]} {e["addr"] or "-"} ({e["sure"]}): {e["evidence"][:90]}' for e in lib['entries']
                if e['sure'] in ('proven', 'learned', 'named')][:12]
    except Exception:
        return []


def detect(game, texts=(), say=''):
    text = '\n'.join(texts)
    sy = read_symptoms(text)
    addrs = sorted({a for s in sy for a in s[2]})
    R = routines(game, addrs)
    import sentinel_operator
    q = ' '.join([say] + [s[0] + ' ' + s[1] for s in sy[:40]] + [v['name'] or '' for v in R.values()])
    sim = sentinel_operator.similar(q, top=8) if q.strip() else []
    return {'game': game, 'said': say, 'symptoms': [{'kind': k, 'line': l, 'addrs': a, 'times': n} for k, l, a, n in sy],
            'routines': R, 'cases': [{'score': round(s, 1), **{k: c[k] for k in ('game', 'id', 'symptom', 'cause')}} for s, c in sim],
            'ghidra': ghidra_says(game, addrs), 'dolphin': dolphin_says(game), 'operator': operator_knows(game)}


def page(d):
    L = [f'BUG DETECTIVE - {d["game"]}' + (f' - the player: "{d["said"]}"' if d['said'] else '')]
    kinds = {}
    for s in d['symptoms']:
        kinds[s['kind']] = kinds.get(s['kind'], 0) + s['times']
    L.append('')
    L.append('1 SYMPTOMS: ' + (', '.join(f'{k} x{n}' for k, n in kinds.items()) or 'none found in the log'))
    for s in d['symptoms'][:24]:
        L.append(f'  [{s["kind"]}] {s["line"]}' + (f'  (x{s["times"]})' if s['times'] > 1 else ''))
    L.append('')
    L.append('2 ROUTINES INVOLVED')
    for a, r in d['routines'].items():
        L.append(f'  {a} {r["name"] or "(no name)"}' + (f' - the same code in {len(r["twins"])} other game(s): {", ".join(r["twins"][:6])}' if r['twins'] else ' - this game\'s own code'))
    if not d['routines']:
        L.append('  (no guest address in the symptom lines)')
    L.append('')
    L.append('3 NEAREST PAST CASES')
    for c in d['cases']:
        L.append(f'  {c["score"]:5.1f} {c["game"]} {c["id"]}: {c["symptom"][:110]}')
        L.append(f'        cause: {c["cause"][:150]}')
    L.append('')
    L.append('4 SECOND OPINIONS')
    L.append('  Ghidra: ' + (f'its switch tables mention {", ".join(d["ghidra"])}' if d['ghidra'] else 'nothing at these addresses (games/<g>/ghidra_switches.json)'))
    L.append('  Dolphin (its settings for this disc):' + ('' if d['dolphin'] else ' none'))
    L += ['    ' + l.strip()[:150] for l in d['dolphin']]
    L.append('  The Operator already knows:' + ('' if d['operator'] else ' nothing proven'))
    L += ['    ' + l for l in d['operator']]
    return '\n'.join(L) + '\n'


def main(a):
    if not a or a[0].startswith('-'):
        print(__doc__); return 2
    game = a[0]
    logs, say, out, js = [], '', None, '--json' in a
    i = 1
    while i < len(a):
        if a[i] == '--log':
            i += 1
            while i < len(a) and not a[i].startswith('--'):
                logs.append(a[i]); i += 1
            continue
        if a[i] == '--say' and i + 1 < len(a):
            say = a[i + 1]; i += 2; continue
        if a[i] == '--out' and i + 1 < len(a):
            out = a[i + 1]; i += 2; continue
        i += 1
    texts = []
    for p in logs:
        try:
            texts.append(open(p, encoding='utf-8', errors='replace').read())
        except OSError as e:
            sys.stderr.write(f'opdetect: error: {e}\n'); return 1
    d = detect(game, texts, say)
    s = json.dumps(d, indent=1) if js else page(d)
    if out:
        open(out, 'w', encoding='utf-8').write(s)
    else:
        print(s)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
