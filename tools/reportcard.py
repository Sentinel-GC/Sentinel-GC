#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json --out env: -"""








import json
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

SCORE = {'dsp-unknown': 3, 'dsp-zelda': 1, 'mmu': 3, 'ambiguous-shape': 2, 'modules-many': 1, 'open-risk': 2, 'movies': 1}


def known_ucodes():
    known = {}
    ax = open(os.path.join(ROOT, 'runtime', 'ax.c'), errors='replace').read()
    m = re.search(r'known\[\]\s*=\s*\{([^}]*)\}', ax)
    for h in re.findall(r'0x([0-9a-fA-F]{8})', m.group(1) if m else ''):
        known[int(h, 16)] = 'AX'
    zl = open(os.path.join(ROOT, 'runtime', 'zelda.c'), errors='replace').read()
    for h, nm in re.findall(r'\{\s*0x([0-9a-fA-F]{8})\s*,\s*[^,]+,\s*"([^"]+)"\s*\}', zl):
        known[int(h, 16)] = 'Zelda-type'
    return known


def dsp_program(b, known):
    ""
    seen = False
    for i in range(0, len(b) - 16, 4):
        if b[i] != 0x02 or b[i + 1] != 0x9F or b[i + 4] != 0x02 or b[i + 5] != 0x9F:
            continue
        seen = True
        h = 0
        for k in range(min(0x6000, len(b) - i)):
            h ^= b[i + k]; h = ((h << 3) | (h >> 29)) & 0xFFFFFFFF
            if h in known:
                return known[h]
    return 'unknown' if seen else 'none'


def uses_mmu(words):
    ""

    return any((w >> 26) == 31 and ((w >> 1) & 0x3FF) == 306 for w in words.values())


def titles(folder):
    ""
    out = []
    for d in sorted(os.listdir(folder)):
        p = os.path.join(folder, d)
        dol = next((x for x in (os.path.join(p, 'main.dol'), os.path.join(p, 'sys', 'main.dol')) if os.path.isfile(x)), None)
        if not dol:
            continue
        gid, title = d[:6], d
        info = os.path.join(p, 'info.txt')
        if os.path.exists(info):
            first = open(info, errors='replace').readline().strip()
            gid, _, title = first.partition(' ')
        else:
            bb = os.path.join(p, 'sys', 'boot.bin')
            if os.path.exists(bb):
                h = open(bb, 'rb').read(0x60)
                gid, title = h[:6].decode('latin1'), h[0x20:0x60].split(b'\0')[0].decode('latin1', 'replace')
        mods = []
        for dp, _, fs in os.walk(os.path.join(p, 'files')):
            mods += [os.path.join(dp, f) for f in fs if f.lower().endswith(('.rel', '.elf', '.dol'))]
        out.append((gid, title, dol, sorted(mods)))
    return out


def card(gid, title, dol, mods, known=None):
    import sdkscan
    import preflight
    known = known if known is not None else known_ucodes()
    raw = open(dol, 'rb').read()
    text = raw.decode('latin-1')
    for m in mods[:40]:
        try:
            text += open(m, 'rb').read(8 << 20).decode('latin-1')
        except OSError:
            pass
    found, info = sdkscan.scan(dol, log=lambda *a: None)
    shapes = info.get('shapes', {})
    libs = preflight.known_libraries(text, set(shapes))
    from elfimg import Image
    from funcs import Analysis
    img = Image(dol)
    words = Analysis(img, log=lambda *a: None).words
    c = {'id': gid, 'title': title, 'dol_kb': len(raw) // 1024, 'modules': len(mods), 'dsp': dsp_program(raw, known),
         'mmu': uses_mmu(words), 'libraries': [{'name': l['name'], 'found_by': how, 'risks': l.get('risks', [])} for l, how in libs],
         'shapes': {k: [f'{a:08x}' for a in v] for k, v in shapes.items()},
         'sdk': sorted(set(re.findall(r'<< Dolphin SDK - (\w+)', text))),
         'movies': any(k in text for k in ('Sofdec', 'Bink', 'HVQM', 'THPPlayer', '.thp'))}
    why, score = [], 0
    def add(k, w):
        nonlocal score
        score += SCORE[k]; why.append(w)
    if c['dsp'] == 'unknown':
        add('dsp-unknown', 'DSP sound program not recognised from the disc (the boot log decides: Mario Kart / NightFire are emulated)')
    elif c['dsp'] == 'Zelda-type':
        add('dsp-zelda', 'Zelda-type sound program (less tested than AX)')
    if c['mmu']:
        add('mmu', 'virtual memory / page tables (Rogue Leader-style)')
    if any(len(v) > 1 for v in shapes.values()):
        add('ambiguous-shape', 'a known bug shape found more than once (not patched)')
    if c['modules'] > 10:
        add('modules-many', f'{c["modules"]} code modules')
    if any('(open' in r for l in c['libraries'] for r in l['risks']):
        add('open-risk', 'uses a library with an OPEN problem (' + ', '.join(l['name'] for l in c['libraries'] if any('(open' in r for r in l['risks'])) + ')')
    if c['movies']:
        add('movies', 'movies decoded on the CPU')
    c['score'], c['why'] = score, why
    return c


def markdown(cards):
    out = ['# Library report card (tools/reportcard.py)', '',
           'Trouble score: higher = more likely to need work. Known bug shapes are patched at conversion already.', '',
           '| score | game | sound | libraries (known risks) | bug shapes | why |', '|---|---|---|---|---|---|']
    for c in sorted(cards, key=lambda c: (-c['score'], c['title'])):
        libs = '; '.join(l['name'] for l in c['libraries']) or '-'
        sh = ', '.join(f'{k} @{"/".join(v)}' for k, v in c['shapes'].items()) or '-'
        out.append(f'| {c["score"]} | {c["id"]} {c["title"]} | {c["dsp"]} | {libs} | {sh} | {"; ".join(c["why"]) or "-"} |')
    out += ['', '## Risks per library', '']
    seen = {}
    for c in cards:
        for l in c['libraries']:
            seen.setdefault(l['name'], (l['risks'], []))[1].append(c['id'])
    for n, (risks, ids) in sorted(seen.items()):
        out.append(f'- **{n}** ({", ".join(sorted(ids))}): ' + ' / '.join(risks))
    return '\n'.join(out) + '\n'


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); return 2
    out = a[a.index('--out') + 1] if '--out' in a else None
    js = a[a.index('--json') + 1] if '--json' in a else None
    rest = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] not in ('--out', '--json'))]
    import clierr
    clierr.need(rest[0])
    known = known_ucodes()
    cards = []
    for gid, title, dol, mods in titles(rest[0]):
        try:
            c = card(gid, title, dol, mods, known)
        except Exception as x:
            c = {'id': gid, 'title': title, 'score': 0, 'why': [f'not read: {type(x).__name__}: {x}'], 'dsp': '?',
                 'libraries': [], 'shapes': {}}
        cards.append(c)
        print(f'{c["score"]:2d}  {gid} {title[:40]:40s} {c["dsp"]:10s} {", ".join(l["name"] for l in c["libraries"])}', flush=True)
    md = markdown(cards)
    if out:
        open(out, 'w').write(md)
    if js:
        json.dump(cards, open(js, 'w'), indent=1)
    print(f'reportcard: {len(cards)} title(s)' + (f' -> {out}' if out else ''))
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
