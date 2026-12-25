#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""















import json
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import sentinel_cards as sc

GAMES = os.path.join(ENGINE, 'games')
PROG = os.environ.get('SENTINEL_PROGRAM') or os.path.dirname(ENGINE)


def _say(m):
    print(f'[dolphin] {m}', flush=True)


def dolphin_codes(prog=None):
    ""
    import cardtool as ct
    import glob
    seen = {}
    for region in ('USA', 'EUR', 'JAP'):
        for src in sc.dolphin_sources(prog or PROG, region):
            try:
                if src['kind'] == 'gci':
                    for f in glob.glob(os.path.join(src['path'], '*.gci')):
                        h = open(f, 'rb').read(64)
                        if len(h) == 64:
                            seen.setdefault(h[0:4].decode('latin-1'), set()).add((h[0:6], h[8:40].split(b'\0')[0]))
                else:
                    m = open(src['path'], 'rb').read()
                    if sc._raw_ok(m):
                        for e in ct.entries(m):
                            seen.setdefault(e['game'], set()).add(((e['game'] + e['maker']).encode('latin-1'), e['name'].encode('latin-1')))
            except (OSError, ValueError, KeyError):
                continue
    return {k: len(v) for k, v in seen.items()}


def _pack_layer(game):
    try:
        import hdtex
        return bool((hdtex.status(game).get('layers') or {}).get('pack'))
    except Exception:
        return False


def inventory(library, games_dir=None, prog=None):
    ""

    games_dir, prog = games_dir or GAMES, prog or PROG
    users = sc.dolphin_users(prog)
    try:
        import hdtex
        tex = {k.upper(): v for k, v in hdtex.dolphin_folders().items()}
    except Exception:
        tex = {}
    codes = dolphin_codes(prog) if users else {}
    out = []
    for it in library or []:
        gid = (it.get('id') or '').upper()
        if len(gid) < 4:
            continue
        built = it.get('state') == 'built' and bool(it.get('game'))
        saves = codes.get(gid[:4], 0)
        if built and saves:
            try:
                d = sc.dolphin_saves(games_dir, prog, it['game'])
                new = {(s['code'], s['file']) for src in d['sources'] for s in src['saves'] if not s.get('on_card')}
                saves = len(new)
            except Exception:
                pass
        t = tex.get(gid, '')
        if t and built and _pack_layer(it['game']):
            t = ''
        if saves or t:
            out.append({'path': it.get('path', ''), 'title': it.get('title', gid), 'id': gid, 'game': it.get('game', ''),
                        'built': built, 'saves': saves, 'textures': t})
    return {'found': bool(users or tex), 'users': users, 'games': out,
            'saves_games': sum(1 for g in out if g['saves']), 'texture_games': sum(1 for g in out if g['textures'])}


def bring_saves(game, games_dir=None, prog=None):
    ""
    games_dir, prog = games_dir or GAMES, prog or PROG
    d = sc.dolphin_saves(games_dir, prog, game)
    todo, seen = [], set()
    for src in d['sources']:
        for s in src['saves']:
            k = (s['code'], s['file'])
            if s.get('on_card') or k in seen:
                continue
            seen.add(k); todo.append((src['id'], s['id'], s['file']))
    if not todo:
        return 0, 0
    if not os.path.exists(sc.card_path(games_dir, game)):
        sc.fresh(games_dir, prog, game)
        _say(f'{game}: made its memory card')
    n = skip = 0
    for sid, save, name in todo:
        try:
            sc.dolphin_import(games_dir, prog, game, sid, save)
            n += 1; _say(f'{game}: save "{name}" brought in from Dolphin')
        except ValueError as e:
            skip += 1; _say(f'{game}: save "{name}" left out ({e})')
    return n, skip


def bring_textures(game, games_dir=None):
    ""
    import hdtex
    gid = (hdtex.game_id(game) or '').upper()
    folder = {k.upper(): v for k, v in hdtex.dolphin_folders().items()}.get(gid, '')
    if not folder or _pack_layer(game):
        return ''
    _say(f'{game}: HD textures from Dolphin ({folder}) - converting, this can take a few minutes')
    hdtex.import_pack(game, folder)
    return folder


def bring(games, games_dir=None, prog=None):
    total = {'saves': 0, 'skipped': 0, 'textures': 0, 'failed': 0}
    for g in games:
        try:
            n, sk = bring_saves(g, games_dir, prog)
            total['saves'] += n; total['skipped'] += sk
        except Exception as e:
            total['failed'] += 1; _say(f'{g}: saves not brought in ({e})')
        try:
            if bring_textures(g, games_dir):
                total['textures'] += 1
        except Exception as e:
            total['failed'] += 1; _say(f'{g}: HD textures not brought in ({e})')
    _say(f'done: {total["saves"]} save(s), HD textures for {total["textures"]} game(s)'
         + (f', {total["failed"]} problem(s) above' if total['failed'] else ''))
    return total


def main():
    a = sys.argv[1:]
    if a and a[0] == 'inventory':
        lib = []
        for g in sorted(os.listdir(GAMES)) if os.path.isdir(GAMES) else []:
            try:
                j = json.load(open(os.path.join(GAMES, g, 'game.json'), encoding='utf-8'))
                lib.append({'path': g, 'title': j.get('title', g), 'id': j.get('id', ''), 'game': g, 'state': 'built'})
            except (OSError, ValueError):
                pass
        print(json.dumps(inventory(lib), indent=1)); return 0
    if a and a[0] == 'bring' and len(a) > 1:
        t = bring(a[1:])
        return 1 if t['failed'] and not (t['saves'] or t['textures']) else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main())
