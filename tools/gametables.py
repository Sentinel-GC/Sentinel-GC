#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json env: -"""
























import json
import os
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
COMPAT = os.path.join(ROOT, 'config', 'compat.json')
RATINGS = ['great', 'playable', 'starts', 'problems', 'untested']
RATING_TEXT = {'great': 'Great', 'playable': 'Playable', 'starts': 'Starts', 'problems': 'Has problems', 'untested': 'Not tested'}
RATING_HELP = {'great': "played past its menus in the developer's checks, with no known problem",
               'playable': 'plays, with the known problems listed',
               'starts': 'reaches its menus; play past them not checked yet',
               'problems': 'a known problem stops or spoils play',
               'untested': 'not tried with Sentinel yet'}
KINDS = [('textures', 'Textures'), ('models', '3D models'), ('soundtrack', 'Songs'), ('movies', 'Movies'), ('moves', 'Moves'),
         ('sfx', 'Sound effects')]
STREET_READERS = {'eagl'}


def _games_dir(games=None):
    if games:
        return games
    sys.path.insert(0, TOOLS)
    try:
        import libpaths
        return libpaths.GAMES if hasattr(libpaths, 'GAMES') else os.path.join(ROOT, 'games')
    except Exception:
        return os.path.join(ROOT, 'games')


def _json(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return default


def assembled_readers():
    ""
    sys.path.insert(0, TOOLS)
    try:
        import readercheck
        return {r for r in readercheck.READERS if readercheck.checklist(r).get('assembled')}
    except Exception:
        return set()


def coverage_row(gd, whole=None):
    ""
    d = _json(os.path.join(gd, 'discovery.json'))
    g = _json(os.path.join(gd, 'game.json'), {}) or {}
    if not isinstance(d, dict):
        return None
    whole = assembled_readers() if whole is None else whole
    row = {'game': os.path.basename(gd.rstrip('/\\')), 'id': g.get('id', ''), 'title': g.get('title') or os.path.basename(gd), 'kinds': {}}
    for k, _ in KINDS:
        v = d.get(k) if isinstance(d.get(k), dict) else {}
        st = v.get('status') or 'not searched'
        row['kinds'][k] = {'status': st, 'count': v.get('count') or 0, 'why': (v.get('reason') or '').strip()}
    mv = d.get('models') if isinstance(d.get('models'), dict) else {}
    reader = mv.get('reader') or ''
    row['reader'] = reader
    has_models = row['kinds']['models']['status'] in ('found', 'partial')
    row['whole'] = bool(has_models and reader in whole)
    row['street'] = bool(row['whole'] and reader in STREET_READERS)
    played = d.get('played') if isinstance(d.get('played'), dict) else {}
    row['seen_playing'] = played.get('count') or 0
    return row


def coverage(games=None, gds=None):
    ""

    if gds is None:
        G = _games_dir(games)
        gds = [os.path.join(G, n) for n in sorted(os.listdir(G))] if os.path.isdir(G) else []
    whole = assembled_readers()
    out = [r for r in (coverage_row(gd, whole) for gd in gds) if r]
    return sorted(out, key=lambda r: (r.get('title') or '').lower())


def load_compat(path=None):
    j = _json(path or COMPAT, {}) or {}
    return j.get('games', {}) if isinstance(j, dict) else {}


def bench_evidence(path=None):
    ""


    path = path or os.path.join(os.path.dirname(ROOT), 'support', 'bench_all.txt')
    try:
        text = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return {}
    sys.path.insert(0, TOOLS)
    import re
    import benchsurvey
    games = benchsurvey.parse(text)[0]
    when = dict(re.findall(r'=== Speed test: (\S+), (\d{4}-\d\d-\d\d)', text))
    out = {}
    for g, v in games.items():
        r = (v.get('rows') or {}).get('your settings') or {}
        if r:
            out[g] = {'runs': (r.get('runs') or '').split()[0] if r.get('runs') else '', 'play_fps': r.get('play') or 0.0, 'when': when.get(g, '')}
    return out


def compat(games=None, path=None, entries=None, bench=None):
    ""

    known = load_compat(path)
    rows = {gid: dict(v, id=gid) for gid, v in known.items()}
    if entries is None:
        G = _games_dir(games)
        entries = []
        for n in sorted(os.listdir(G)) if os.path.isdir(G) else []:
            g = _json(os.path.join(G, n, 'game.json'), {}) or {}
            pt = _json(os.path.join(G, n, 'playtime.json'), {}) or {}
            if g.get('id'):
                entries.append({'game': n, 'id': g['id'], 'title': g.get('title') or n, 'played_secs': int(pt.get('total_secs') or 0)})
    bench = bench_evidence() if bench is None else bench
    for e in entries:
        gid = e.get('id')
        if not gid:
            continue
        r = rows.setdefault(gid, {'id': gid, 'title': e.get('title') or e.get('game'), 'rating': 'untested', 'issues': []})
        r['game'] = e.get('game') or r.get('game', '')
        if e.get('played_secs'):
            r['played_secs'] = e['played_secs']
        b = bench.get(r['game'])
        if b:
            r['speedtest'] = b
            if r.get('rating', 'untested') == 'untested' and b['runs'] in ('LIVE', 'END') and b['play_fps'] > 1:
                r['rating'] = 'starts'; r['rating_note'] = f'ran in your speed test ({b["when"]}, {b["play_fps"]:.0f} frames a second)'
    for r in rows.values():
        r['rating'] = r.get('rating') if r.get('rating') in RATINGS else 'untested'
        r['rating_text'] = RATING_TEXT[r['rating']]
        r['rating_help'] = RATING_HELP[r['rating']]
        r.setdefault('issues', [])
    return sorted(rows.values(), key=lambda r: (RATINGS.index(r['rating']), (r.get('title') or '').lower()))


def update(path=None, build=None, games=None, now=None):
    ""

    path, build = path or COMPAT, build or os.path.join(ROOT, 'build')
    G = _games_dir(games)
    j = _json(path, {}) or {}
    j.setdefault('_doc', 'Sentinel\'s compatibility list (tools/gametables.py): rating great / playable / starts / problems / '
                 'untested, the known problems in plain words (each with the note it comes from), and the evidence the developer\'s '
                 'checks gave: "starts" = the release\'s game check built and started it, "plays" = the deep run played past its menus.')
    games_ = j.setdefault('games', {})
    gc, dc = _json(os.path.join(build, 'gamecheck.json'), {}) or {}, _json(os.path.join(build, 'deepcheck.json'), {}) or {}
    day = lambda t: (t or '')[:10]
    boots = {r[1]: r[2] for r in gc.get('results', []) if len(r) >= 3 and r[0] == 'boot' and gc.get('ok') is not None}
    deep = {r[0]: r[1] for r in dc.get('results', []) if len(r) >= 2}
    changed = []
    nice = {x.get('pc'): x.get('title') for x in (_json(os.path.join(ROOT, 'config', 'games.json'), {}) or {}).get('games', [])}
    nice['nf_sentinel'] = nice.get('nightfire') or nice.get('nf_sentinel')
    nice['melee'] = nice.get('supersmashbrosme') or nice.get('melee')
    for name in sorted(set(boots) | set(deep)):
        g = _json(os.path.join(G, name, 'game.json'), {}) or {}
        gid = g.get('id')
        if not gid:
            continue
        e = games_.setdefault(gid, {'title': nice.get(name) or g.get('title') or name, 'rating': 'untested', 'issues': []})
        if nice.get(name) and e.get('title') == g.get('title'):
            e['title'] = nice[name]
        e['game'] = name
        ev = e.setdefault('evidence', {})
        if boots.get(name) is True:
            ev['starts'] = day(gc.get('time'))
            if e.get('rating') == 'untested':
                e['rating'] = 'starts'
        if deep.get(name) is True:
            ev['plays'] = day(dc.get('time'))
            if e.get('rating') in ('untested', 'starts'):
                e['rating'] = 'playable' if e.get('issues') else 'great'
        if boots.get(name) is False and not e.get('issues'):
            e['rating'] = 'problems'; e['issues'] = [{'text': 'stopped in the developer\'s game check', 'note': f'build/gamecheck.json {day(gc.get("time"))}'}]
        changed.append(gid)
    j['updated'] = now or time.strftime('%Y-%m-%d')
    tmp = path + '.tmp'
    json.dump(j, open(tmp, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    os.replace(tmp, path)
    return changed


def _print_coverage(rows):
    for r in rows:
        bits = []
        for k, label in KINDS:
            v = r['kinds'][k]
            bits.append(f'{label} {v["count"]}' if v['status'] in ('found', 'partial') else f'{label} -')
        print(f'{r["title"][:28]:28s} ' + ', '.join(bits) + (', whole levels' if r['whole'] else '') + (', Street view' if r['street'] else ''))
        for k, label in KINDS:
            v = r['kinds'][k]
            if v['status'] not in ('found', 'partial') and v['why']:
                print(f'    {label}: {v["why"][:140]}')


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ('coverage', 'compat', 'update'):
        print(__doc__); return 0 if not a or a[0] in ('-h', '--help') else 2
    if a[0] == 'update':
        ch = update(); print(f'gametables: {len(ch)} game(s) updated in config/compat.json'); return 0
    rows = coverage() if a[0] == 'coverage' else compat()
    if '--json' in a:
        print(json.dumps(rows, indent=1)); return 0
    if a[0] == 'coverage':
        _print_coverage(rows)
    else:
        for r in rows:
            print(f'{r.get("title", "")[:30]:30s} {r["rating_text"]:12s} ' + '; '.join(i.get('text', '') for i in r.get('issues', [])))
    return 0


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
