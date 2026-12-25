#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""












import json
import os
import re
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.path.join(ROOT, 'games')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths
KEEP = 31
EVERY = 3600
NAME = re.compile(r'^\d{8}_\d{6}_\d+\.jpg$')


def folder(game, games=None):
    return os.path.join(libpaths.game_dir(game, games or GAMES), 'playshots')


def session_env(game, games=None):
    ""
    d = os.path.join(folder(game, games), '_new')
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return {'SHOTS_DIR': d, 'SHOTS_EVERY': str(EVERY), 'SHOTS_FORMAT': 'jpg', 'SHOTS_MAX': '1000'}


def load(game, games=None):
    try:
        j = json.load(open(os.path.join(folder(game, games), 'shots.json'), encoding='utf-8'))
        j = j if isinstance(j, dict) else {}
    except (OSError, ValueError):
        j = {}
    have = {f for f in os.listdir(folder(game, games)) if NAME.match(f)} if os.path.isdir(folder(game, games)) else set()
    order = [f for f in j.get('order', []) if f in have]
    order += sorted(have - set(order), reverse=True)
    return {'order': order, 'locked': [f for f in j.get('locked', []) if f in have], 'wide': [f for f in j.get('wide', []) if f in have],
            'fav': [f for f in j.get('fav', []) if f in have], 'full': [f for f in j.get('full', []) if f in have]}


def save(game, j, games=None):
    p = os.path.join(folder(game, games), 'shots.json')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    json.dump(j, open(tmp, 'w', encoding='utf-8'), indent=1)
    os.replace(tmp, p)


def prune(j, game, games=None, keep=KEEP):
    ""

    free = sorted((f for f in j['order'] if f not in j['locked'] and f not in j.get('fav', [])), reverse=True)
    for f in free[keep:]:
        try:
            os.remove(os.path.join(folder(game, games), f))
        except OSError:
            pass
        j['order'].remove(f)
        if f in j['wide']:
            j['wide'].remove(f)
    return j


def collect(game, games=None, wide=False, keep=KEEP, ask=False):
    ""







    d = folder(game, games)
    new = os.path.join(d, '_new')
    if not os.path.isdir(new):
        return 0
    j = load(game, games)
    added = []
    fields = {}
    try:
        for l in open(os.path.join(new, 'shots.txt'), encoding='utf-8', errors='replace'):
            p = l.split()
            if len(p) >= 3 and p[0].isdigit() and p[1].isdigit() and p[2] == 'timer':
                fields[int(p[0])] = int(p[1])
    except OSError:
        pass
    global LAST_FIELDS
    LAST_FIELDS = {}
    for f in sorted(os.listdir(new)):
        m = re.match(r'^shot_(\d+)\.jpg$', f)
        if not m:
            continue
        src = os.path.join(new, f)
        name = time.strftime('%Y%m%d_%H%M%S', time.localtime(os.path.getmtime(src))) + f'_{int(m.group(1))}.jpg'
        os.replace(src, os.path.join(d, name))
        added.append(name)
        if int(m.group(1)) in fields:
            LAST_FIELDS[name] = (int(m.group(1)), fields[int(m.group(1))])
    shutil.rmtree(new, ignore_errors=True)
    added.sort(reverse=True)
    for f in added[keep:]:
        try:
            os.remove(os.path.join(d, f))
        except OSError:
            pass
        LAST_FIELDS.pop(f, None)
    added = added[:keep]
    favs = [f for f in j['order'] if f in j['fav']]
    j['order'] = favs + added + [f for f in j['order'] if f not in added and f not in favs]
    if wide:
        j['wide'] = sorted(set(j['wide']) | set(added))
    save(game, prune(j, game, games, keep + len(added) if ask else keep), games)
    return len(added)


LAST_FIELDS = {}


def fullsize(game, rec, launch, base_env, games=None, log=print, fields=None):
    ""





    import subprocess
    fields = dict(LAST_FIELDS if fields is None else fields)
    if not fields or not rec or not os.path.exists(rec) or str(base_env.get('FULL_SHOTS', '1')) == '0':
        return 0
    d = folder(game, games)
    try:
        import clips
        parts = clips.parts_of(rec) or [rec]
        starts = [clips.part_start(p) for p in parts]
    except Exception:
        parts, starts = [rec], [0]
    work = os.path.join(d, '_full'); shutil.rmtree(work, ignore_errors=True); os.makedirs(work, exist_ok=True)
    done = 0
    redrawn = set()
    try:
        for i, p in enumerate(parts):
            lo, hi = starts[i], starts[i + 1] if i + 1 < len(parts) else 1 << 40
            want = sorted({fr for fr, fl in fields.values() if lo <= fl < hi})
            if not want:
                continue
            env = dict(base_env)
            for k in ('REC', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE', 'STATE_LOAD', 'TEXMARK_DIR', 'HDLEARN', 'PAD_SCRIPT', 'CLIP_OUT',
                      'REPLAY_LIVE_AT', 'LEADIN_FIELDS', 'CLIP_AUTO'):
                env.pop(k, None)
            import clips as _cl; env.update(_cl.session_settings(p))
            env.update(REPLAY=p, REPLAY_CHAIN='0', HIDDENWINDOW='1', VOLUME='0', AUTO_RECORD='0',
                       SHOTS_FULL=','.join(str(x) for x in want), SHOTS_FULL_DIR=work)
            logp = os.path.join(work, 'replay_log.txt')
            span = (max(fl for fr, fl in fields.values() if lo <= fl < hi) - lo) / 59.94
            try:
                with open(logp, 'w', encoding='utf-8', errors='replace') as f:
                    subprocess.call([launch['exe']] + launch['args'], cwd=launch.get('cwd'), env=env, stdout=f,
                                    stderr=subprocess.STDOUT, timeout=int(span * 3 + 300))
            except subprocess.TimeoutExpired:
                log('  full-size snapshots: the replay took too long - stopped')
        for name, (fr, fl) in fields.items():
            src = os.path.join(work, f'full_{fr}.jpg')
            dst = os.path.join(d, name)
            if os.path.exists(src) and os.path.getsize(src) > 1000 and os.path.exists(dst):
                os.replace(src, dst); done += 1; redrawn.add(name)
        if done:
            j = load(game, games)

            j['full'] = sorted(set(j.get('full', [])) | redrawn)
            save(game, j, games)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if done:
        log(f'  {done} of {len(fields)} play snapshot(s) redrawn at full size (a hidden replay of the session)')
    elif fields:
        log(f'  full-size snapshots: none of {len(fields)} could be drawn again (the replay went its own way first?) - the small ones stay')
    return done








def pending_path(game, games=None):
    return os.path.join(folder(game, games), '_pending.json')


def ask_later(game, rec, fields, games=None):
    ""
    tmp = pending_path(game, games) + '.tmp'
    json.dump({'rec': rec, 'fields': {n: list(v) for n, v in fields.items()}}, open(tmp, 'w', encoding='utf-8'))
    os.replace(tmp, pending_path(game, games))
    return len(fields), max(1, -(-max((fl for _, fl in fields.values()), default=0) // 3596))


def session_pick(game, choice, games=None, log=print):
    ""


    try:
        pj = json.load(open(pending_path(game, games), encoding='utf-8'))
        fields = {n: (int(v[0]), int(v[1])) for n, v in pj['fields'].items()}
        rec = pj.get('rec')
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None, {}
    choice = str(choice)
    if choice == 'none':
        drop = set(fields)
    elif choice.isdigit():
        cut = max((fl for _, fl in fields.values()), default=0) - int(choice) * 3596
        drop = {n for n, (_, fl) in fields.items() if fl <= cut}
    else:
        drop = set()
    j = load(game, games)
    drop -= set(j['locked']) | set(j.get('fav', []))
    for f in drop:
        try:
            os.remove(os.path.join(folder(game, games), f))
        except OSError:
            pass
        for k in ('order', 'wide', 'full'):
            if f in j.get(k, []):
                j[k].remove(f)
    if drop:
        log(f'  {len(drop)} of this session\'s {len(fields)} snapshot(s) not kept')
    j = prune(j, game, games)
    save(game, j, games)
    try:
        os.remove(pending_path(game, games))
    except OSError:
        pass
    d = folder(game, games)
    return rec, {n: v for n, v in fields.items() if n not in drop and os.path.exists(os.path.join(d, n))}


def when(f):
    m = re.match(r'^(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)_', f)
    return f'{m.group(1)}-{m.group(2)}-{m.group(3)} {m.group(4)}:{m.group(5)}' if m else ''


def listing(game, games=None):
    j = load(game, games)
    return [{'file': f, 'when': when(f), 'locked': f in j['locked'], 'wide': f in j['wide'], 'fav': f in j['fav']} for f in j['order']]


def change(game, body, games=None):
    ""



    j = load(game, games)
    if 'fav' in body:
        f = body['fav']
        if f not in j['order']:
            raise ValueError('no such snapshot')
        if body.get('on', True):
            j['fav'] = [f] + [x for x in j['fav'] if x != f]
            j['order'] = [f] + [x for x in j['order'] if x != f]
        else:
            j['fav'] = [x for x in j['fav'] if x != f]
    if 'lock' in body:
        f = body['lock']
        if f not in j['order']:
            raise ValueError('no such snapshot')
        j['locked'] = sorted(set(j['locked']) | {f}) if body.get('on', True) else [x for x in j['locked'] if x != f]
    if 'order' in body:
        o = body['order']
        if not isinstance(o, list) or sorted(o) != sorted(j['order']):
            raise ValueError('order must list every snapshot once')
        j['order'] = o
    if 'add' in body:


        import base64
        raw = body['add'] or ''
        raw = raw.split(',', 1)[1] if raw.startswith('data:') else raw
        try:
            data = base64.b64decode(raw, validate=True)
        except (ValueError, TypeError):
            raise ValueError('not a picture')
        if not data.startswith(b'\xff\xd8\xff') or len(data) > 15 * 2 ** 20:
            raise ValueError('not a JPEG picture (or larger than 15 MB)')
        d = folder(game, games)
        os.makedirs(d, exist_ok=True)
        stamp, k = time.strftime('%Y%m%d_%H%M%S'), 900000
        while os.path.exists(os.path.join(d, f'{stamp}_{k}.jpg')):
            k += 1
        name = f'{stamp}_{k}.jpg'
        open(os.path.join(d, name), 'wb').write(data)
        favs = [x for x in j['order'] if x in j['fav']]
        j['order'] = favs + [name] + [x for x in j['order'] if x != name and x not in favs]
    if 'reject' in body:




        f = body['reject']
        if f in j['order'] and f not in j['fav'] and f not in j['locked'] and NAME.match(f):
            try:
                os.remove(os.path.join(folder(game, games), f))
            except OSError:
                pass
            for k in ('order', 'locked', 'wide', 'fav'):
                j[k] = [x for x in j[k] if x != f]
    if 'delete' in body:
        f = body['delete']
        if f not in j['order']:
            raise ValueError('no such snapshot')
        os.remove(os.path.join(folder(game, games), f))
        for k in ('order', 'locked', 'wide', 'fav'):
            j[k] = [x for x in j[k] if x != f]
    save(game, j, games)
    return listing(game, games)


def main():
    a = sys.argv[1:]
    if len(a) != 2 or a[0] not in ('list', 'collect'):
        print(__doc__); return 2
    import clierr
    clierr.need(libpaths.game_dir(a[1], GAMES))
    if a[0] == 'collect':
        print(f'playshots: {collect(a[1])} snapshot(s) filed')
    for s in listing(a[1]):
        print(f'{s["file"]}  {s["when"]}{"  locked" if s["locked"] else ""}{"  16:9" if s["wide"] else ""}')
    return 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
