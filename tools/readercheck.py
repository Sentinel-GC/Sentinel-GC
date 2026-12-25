#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""












import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import os, re, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))

READERS = {'j3d': 'j3dmodel', 'hal': 'haldat', 'gma': 'gmamodel', 'eagl': 'eaglmodel', 'retro': 'discmodel', 'hvs': 'hunterjam', 'nfsu': 'nfsumodel', 'edb': 'edbmodel', 'rl': 'rlmodel', 'nud': 'nudmodel', 'hsf': 'hsfmodel', 'pkm': 'pikminmod', 'ttyd': 'ttydmodel', 'sc2': 'sc2model'}

FEATURES = {
    'edges':     (r"\['wrap'\]|'wrap':|'w': \[ws, wt\]", "a picture's edges past 0..1: stop / repeat / MIRROR (Peach's face, 02 #635)"),
    'see':       (r"\['see'\]|'see':", "see-through surfaces: by the picture's alpha or added light (Dream Land's water 02 #630, HP2's glass W39)"),
    'colour':    (r"\['dif'\]|'dif':", "the material's own colour (a surface with no picture, a tint)"),
    'layers':    (r"\['layers'\] = (?!\[\])|'layers': (?!\[\])", "a second picture layer on a surface (Yoshi's nose, W22)"),
    'skin':      (r"\['sj'\]|'sj':", "corners tied to bones - the model can play the game's moves"),
    'hd_keys':   (r"'tex_keys'", "each picture's GameCube key - HD / AI textures show on the model"),
    'assembled': (r"(?m)^ROUTE = |^LEVELS_WHOLE = True|^PLACED = True", "a level kept in pieces shown as ONE model, each piece where the game puts it "
                  "(HP2's races from track.rob); LEVELS_WHOLE = a format with nothing to put together; PLACED = a level put together from the game's own placements (v2.01y NightFire on foot)"),
    'version':   (r"'rv':", "the reader's version in model.json - a model read before a reader fix is read again"),
}


def checklist(reader):
    ""
    mod = READERS.get(reader, reader)
    try:
        src = open(os.path.join(TOOLS, mod + '.py'), encoding='utf-8').read()
    except OSError:
        return {}
    return {f: bool(re.search(p, src)) for f, (p, _w) in FEATURES.items()}


def missing(reader):
    return [f for f, ok in checklist(reader).items() if not ok]


def main(a):
    if a and a[0] in ('-h', '--help'):
        print(__doc__); return 0
    rs = [a[0]] if a else list(READERS)
    w = max(len(f) for f in FEATURES)
    print(' ' * 8 + ' '.join(f'{f:>{w}}' for f in FEATURES))
    for r in rs:
        c = checklist(r)
        print(f'{r:<8}' + ' '.join(f'{("yes" if c.get(f) else "-"):>{w}}' for f in FEATURES))
    print()
    for f, (_p, why) in FEATURES.items():
        print(f'  {f}: {why}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
