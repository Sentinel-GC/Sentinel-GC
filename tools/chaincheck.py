#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --melty --no-dolphin --no-render --save env: -"""




















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.environ.get('SENTINEL_GAMES') or os.path.join(ROOT, 'games')
KEEP = os.environ.get('CHAIN_KEEP') or os.path.join(ROOT, 'config', 'chain')
FINE = ('same', 'animated', 'moved')


def frame_name(gxc):
    b = os.path.basename(gxc)
    for ext in ('.gz', '.gxc'):
        if b.endswith(ext):
            b = b[:-len(ext)]
    return b


def models_dir(game):
    try:
        import libpaths
        return os.path.join(libpaths.game_dir(game, GAMES), 'models')
    except Exception:
        return os.path.join(GAMES, game, 'models')


def readers(gxc, game, out, log=print):
    ""
    import drawcheck
    fr = os.path.join(out, 'frame')
    drawcheck.frame(gxc, fr)
    dm = drawcheck.load(fr)
    keys = set(drawcheck.signatures(dm))
    md = models_dir(game)
    disc = drawcheck.disc_dir(md, keys=keys) if os.path.isdir(md) else []
    r = drawcheck.compare(dm, disc)
    cases = []
    for row in r['rows']:
        if any(row['verdict'].startswith(f) for f in FINE):
            continue
        cases.append({'kind': 'model_format', 'what': f'{row["model"]}: {row["verdict"]}',
                      'where': {'model': row['model'], 'textures': row['textures']},
                      'evidence': f'found {row["found"]:.0%} of its triangles drawn, {row["foreign"]:.0%} of the drawn ones not on the disc'
                                  + (f', matrix {row["matrix"]}' if row.get('matrix') else '')})
    if not cases:
        for k in r.get('tex_differ') or []:
            t = r['textures'].get(k, {})
            cases.append({'kind': 'model_format', 'what': f'picture {k[:16]} drawn with coordinates no disc model has',
                          'where': {'texture': k}, 'evidence': f'{t.get("foreign")} of its {t.get("drawn")} drawn triangles'})
    log(f'chain readers: {len(disc)} disc model(s) with the frame\'s pictures, {r["matched"]} in the frame, '
        f'{r["tex_same"]} of {r["tex_on_disc"]} pictures drawn the same')
    return r, cases


def renderer(gxc, out, dolphin=True, log=print):
    ""
    import matcheck
    rep = matcheck.run(gxc, os.path.join(out, 'render'), dolphin=dolphin, log=lambda *a: None)
    cases = []
    for x in rep.get('flagged') or []:
        where = {'material': x['material'], 'draws': x['draws'], 'textures': x['textures']}
        if x['who'] in ('sentinel', 'both'):
            cases.append({'kind': 'renderer', 'what': f'material {x["material"]} drawn differently by Dolphin',
                          'where': where, 'evidence': f'{x["sentinel_vs_dolphin_off"]:.0%} of its {x["pixels"]} pixels off; recipe {x["recipe"]}'})
        if x['who'] in ('gallery', 'both'):
            cases.append({'kind': 'viewer', 'what': f'material {x["material"]} drawn differently by the Gallery',
                          'where': where, 'evidence': f'{x["gallery_off"]:.0%} of its {x["pixels"]} pixels off; recipe {x["recipe"]}'})
    log(f'chain renderer: the Gallery agrees with Sentinel on {rep.get("agree") or 0:.1%} of the 3D pixels'
        + (f'; Dolphin: {rep.get("whole_frame_dolphin", 0):.1%} of blocks differ' if rep.get('dolphin') else '; no Dolphin picture'))
    return rep, cases


def melty(game, folder, log=print):
    import meltycheck
    rep = meltycheck.compare(game, folder, log=lambda *a: None)
    cases = [{'kind': 'model_format', 'what': f'{x["name"]}: MeltyTool reads it differently', 'where': {'model': x['model'], 'glb': x['glb']},
              'evidence': '; '.join(x.get('why') or [])} for x in rep['rows'] if x['verdict'] == 'look at']
    n = sum(1 for x in rep['rows'] if x['verdict'] == 'agree')
    log(f'chain melty: {n} agree, {len(cases)} to look at')
    return rep, cases


def run(gxc, game, out, dolphin=True, render=True, melty_dir=None, save=False, log=print):
    os.makedirs(out, exist_ok=True)
    res = {'frame': frame_name(gxc), 'game': game, 'at': time.strftime('%Y-%m-%d %H:%M'), 'steps': {}, 'cases': []}
    steps = [('readers', lambda: readers(gxc, game, out, log))]
    if render:
        steps.append(('renderer', lambda: renderer(gxc, out, dolphin, log)))
    if melty_dir:
        steps.append(('melty', lambda: melty(game, melty_dir, log)))
    for name, fn in steps:
        try:
            rep, cases = fn()
            res['steps'][name] = {'ok': True, 'cases': len(cases)}
            for c in cases:
                c['frame'] = res['frame']; c['step'] = name
            res['cases'] += cases
        except Exception as ex:
            if 'no 3D triangles' in str(ex):
                res['steps'][name] = {'ok': True, 'cases': 0, 'skipped': 'no 3D in the frame'}
                continue
            res['steps'][name] = {'ok': False, 'error': f'{type(ex).__name__}: {ex}'[:300]}
            log(f'chain {name}: did not run ({type(ex).__name__}: {str(ex)[:160]})')
    json.dump(res, open(os.path.join(out, 'chain.json'), 'w'), indent=1)
    lines = [f'chaincheck {res["frame"]} ({game}): {len(res["cases"])} case(s); steps '
             + ', '.join(f'{k} {"ok" if v["ok"] else "FAILED"}' for k, v in res['steps'].items())]
    lines += [f'  [{c["kind"]}] {c["what"]} - {c["evidence"]}' for c in res['cases']]
    open(os.path.join(out, 'chain.txt'), 'w').write('\n'.join(lines) + '\n')
    log('\n'.join(lines))
    if save:
        keep(game, res)
    return res


def keep(game, res, root=None):
    ""
    d = root or KEEP
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, game + '.json')
    try:
        k = json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        k = {'frames': {}}
    k.setdefault('frames', {})[res['frame']] = {'at': res['at'], 'steps': res['steps'], 'cases': res['cases']}
    json.dump(k, open(p, 'w', encoding='utf-8'), indent=1, sort_keys=True)
    return p


def kept(game, root=None):
    try:
        return json.load(open(os.path.join(root or KEEP, game + '.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {'frames': {}}


def main(a):
    if len(a) >= 4 and a[0] == 'run':
        mi = a.index('--melty') + 1 if '--melty' in a else None
        run(a[1], a[2], a[3], dolphin='--no-dolphin' not in a, render='--no-render' not in a,
            melty_dir=a[mi] if mi and mi < len(a) else None, save='--save' in a)
        return 0
    if len(a) == 2 and a[0] == 'cases':
        for fr, x in sorted(kept(a[1])['frames'].items()):
            print(f'{fr} ({x["at"]}): {len(x["cases"])} case(s)')
            for c in x['cases']:
                print(f'  [{c["kind"]}] {c["what"]} - {c["evidence"]}')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
