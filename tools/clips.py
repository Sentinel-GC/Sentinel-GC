#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""












import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json
import re
import os
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SLOTS = 10
QUALITY = {'game': ('', 0), '720': ('2', 720), '1080': ('3', 1080), '1440': ('3', 1440)}


def prefs():
    ""

    try:
        sys.path.insert(0, HERE)
        import libpaths
        s = libpaths.settings()
    except Exception:
        s = {}
    sl = s.get('clip_slots', 10)
    q = s.get('clip_quality', '1080')
    return {'slots': sl if sl in (5, 10, 25, 0) else 10, 'quality': q if q in QUALITY else '1080'}


LEADINS = (0, 3, 5, 10, 15, 20)
LEADIN_DEFAULT = 10


def leadin_secs():
    try:
        sys.path.insert(0, HERE)
        import libpaths
        v = libpaths.settings().get('jump_leadin', LEADIN_DEFAULT)
    except Exception:
        v = LEADIN_DEFAULT
    return v if v in LEADINS else LEADIN_DEFAULT


def jumpin_env(gd, f, sec, base_env, lead=None):
    ""



    src = meta(gd)['src'].get(f)
    if not src:
        raise ValueError('Sentinel does not know where this clip came from - use one of its Jump back in spots')
    if not os.path.exists(src['rec']):
        raise ValueError("this clip's session recording is gone - use one of its Jump back in spots")
    fld = max(1, vid_field(src, float(sec)))
    lead = leadin_secs() if lead is None or lead not in LEADINS else lead
    return {**session_settings(src['rec']), 'REPLAY': part_for(src['rec'], fld), 'REPLAY_CHAIN': '1' if chain_on(base_env) else '0',
            'REPLAY_CONTINUE': '1', 'REPLAY_LIVE_AT': str(fld), 'LEADIN_FIELDS': str(int(round(lead * FIELDS)))}, fld


def slots():
    n = prefs()['slots']
    return n if n else 10 ** 9


def clip_dir(gd):
    return os.path.join(gd, 'clips')


def locked(gd):
    try:
        return {l.strip() for l in open(os.path.join(clip_dir(gd), 'locked.txt'), encoding='utf-8') if l.strip()}
    except OSError:
        return set()


def list_clips(gd):
    d = clip_dir(gd)
    if not os.path.isdir(d):
        return []
    lk = locked(gd)
    out = []
    for f in sorted(os.listdir(d), reverse=True):
        if f.startswith('clip_') and f.endswith('.mp4'):
            p = os.path.join(d, f)
            thumb = p[:-4] + '.jpg'
            out.append({'file': f, 'path': p, 'bytes': os.path.getsize(p), 'locked': f in lk,
                        'thumb': thumb if os.path.exists(thumb) else ''})
    return out


def kind_of(f):
    ""
    return 'latest' if f.startswith('clip_latest') else 'dashcam' if f.startswith('clip_dashcam_') else 'clip'


def auto_label(f):
    ""
    k = kind_of(f)
    if k == 'latest':
        return 'Latest replay'
    if k == 'dashcam':
        n = f[len('clip_dashcam_'):-4]
        return f'Dash cam {n}' if n.isdigit() else 'Dash cam'
    return ''


def prune(gd, log=print):
    ""




    cl = [c for c in list_clips(gd) if kind_of(c['file']) == 'clip']
    favs = set(meta(gd)['favs'])
    free = [c for c in cl if not c['locked'] and c['file'] not in favs]
    SLOTS = slots()
    gone = []
    for c in free[SLOTS:]:
        for p in [c['path']] + sides(c['path']):
            try:
                os.remove(p)
            except OSError:
                pass
        gone.append(c['file'])
    return gone


NAME = __import__('re').compile(r'^clip_[\w-]+\.(mp4|jpg)$')
JUMP_SECS = 60


def jumps_of(mp4):
    ""
    out, k = [], 1
    try:
        secs = [int(x) for x in open(mp4[:-4] + '.jumps.txt', encoding='utf-8').read().split()]
    except (OSError, ValueError):
        secs = None
    while os.path.exists(mp4[:-4] + f'.j{k}.state'):
        out.append((k, secs[k - 1] if secs and k <= len(secs) else k * JUMP_SECS)); k += 1
    return out


def sides(mp4):
    ""
    return [mp4[:-4] + '.jpg', mp4[:-4] + '.state', mp4[:-4] + '.jumps.txt'] + [mp4[:-4] + f'.j{k}.state' for k, _ in jumps_of(mp4)]


def meta(gd):
    ""

    try:
        m = json.load(open(os.path.join(clip_dir(gd), 'meta.json'), encoding='utf-8'))
        out = {'names': dict(m.get('names') or {}), 'favourite': m.get('favourite') or '', 'src': dict(m.get('src') or {})}


        fv = [f for f in (m.get('favs') if isinstance(m.get('favs'), list) else [out['favourite']]) if isinstance(f, str) and f]
        out['favs'] = list(dict.fromkeys(fv))
        out['favourite'] = out['favs'][0] if out['favs'] else ''
        if isinstance(m.get('dashcam_next'), int):
            out['dashcam_next'] = m['dashcam_next']
        if isinstance(m.get('reels'), list):
            out['reels'] = m['reels']
        return out
    except (OSError, ValueError):
        return {'names': {}, 'favourite': '', 'favs': [], 'src': {}}


REEL_FX = ('cut', 'fade', 'black')


def reels(gd):
    ""



    have = {c['file'] for c in list_clips(gd)}
    out = []
    for r in meta(gd).get('reels') or []:
        fs = [f for f in r.get('files') or [] if f in have]
        if r.get('name') and fs:
            out.append({'name': r['name'], 'files': fs, 'fx': r.get('fx') if r.get('fx') in REEL_FX else 'cut'})
    return out


def save_meta(gd, m):
    if 'favs' in m:
        m['favourite'] = m['favs'][0] if m['favs'] else ''
    os.makedirs(clip_dir(gd), exist_ok=True)
    p = os.path.join(clip_dir(gd), 'meta.json')
    with open(p + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(m, f, indent=1, ensure_ascii=False)
    os.replace(p + '.tmp', p)


def clean_name(n):
    ""

    n = ' '.join(str(n or '').split())[:80]
    return ''.join(c for c in n if c not in '<>:"/\\|?*' and ord(c) >= 32).strip(' .')


def export_dir():
    ""
    home = os.environ.get('USERPROFILE') or os.path.expanduser('~')
    return os.path.join(home, 'Videos', 'Sentinel')


def export(gd, f, game_title, dest=None):
    ""
    import shutil
    src = os.path.join(clip_dir(gd), f)
    if not NAME.match(f) or not f.endswith('.mp4') or not os.path.exists(src):
        raise ValueError('no such clip')
    nm = meta(gd)['names'].get(f) or ''
    base = clean_name(f'{nm} - {game_title}' if nm else f'{game_title} {f[5:20]}') or f[:-4]
    dest = dest or export_dir()
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, base + '.mp4'); k = 2
    while os.path.exists(out):
        out = os.path.join(dest, f'{base} ({k}).mp4'); k += 1
    shutil.copyfile(src, out)
    return out


def change(gd, body):
    ""

    d = clip_dir(gd)
    m = meta(gd)
    if body.get('rename') and NAME.match(body['rename']):
        nm = clean_name(body.get('name'))
        if nm:
            m['names'][body['rename']] = nm
        else:
            m['names'].pop(body['rename'], None)
        save_meta(gd, m)
    if 'favourite' in body and (body['favourite'] == '' or NAME.match(body['favourite'] or '')):

        fs = m['favs']
        if body['favourite']:
            fs = [body['favourite']] + [f for f in fs if f != body['favourite']]
            set_lock(gd, body['favourite'], True)
        else:
            fs = fs[1:]
        m['favs'] = fs[:FAVS_MAX]; save_meta(gd, m)





    if body.get('star') and NAME.match(body['star']):
        fs = [f for f in m['favs'] if f != body['star']]
        rp = body.get('replace')
        if rp and rp in fs:
            fs[fs.index(rp)] = body['star']
        else:
            fs.append(body['star'])
        m['favs'] = fs[:FAVS_MAX]; save_meta(gd, m)
        set_lock(gd, body['star'], True)
    if body.get('unstar') and NAME.match(body['unstar']):
        m['favs'] = [f for f in m['favs'] if f != body['unstar']]; save_meta(gd, m)
    if body.get('top') and body['top'] in m['favs']:
        m['favs'] = [body['top']] + [f for f in m['favs'] if f != body['top']]; save_meta(gd, m)
    if isinstance(body.get('favorder'), list):
        want = [f for f in body['favorder'] if f in m['favs']]
        m['favs'] = list(dict.fromkeys(want + m['favs'])); save_meta(gd, m)
    if isinstance(body.get('reel'), dict):
        r = body['reel']; nm = clean_name(r.get('name')); fs = [f for f in r.get('files') or [] if isinstance(f, str) and NAME.match(f)]
        if not nm or len(fs) < 2:
            raise ValueError('a highlight reel needs a name and at least two clips')
        m = meta(gd)
        m['reels'] = [x for x in m.get('reels') or [] if x.get('name') != nm] + [{'name': nm, 'files': fs, 'fx': r.get('fx') if r.get('fx') in REEL_FX else 'cut'}]
        save_meta(gd, m)
    if body.get('reel_delete'):
        m = meta(gd); m['reels'] = [x for x in m.get('reels') or [] if x.get('name') != body['reel_delete']]; save_meta(gd, m)
    if body.get('join') and NAME.match(body['join']):
        join(gd, session_clips(gd, body['join'], nxt=body.get('how') == 'next'))
    if body.get('cut') and NAME.match(body['cut']):
        cut(gd, body['cut'], body.get('a'), body.get('b'))
    if body.get('remake') and NAME.match(body['remake']):
        remake(gd, body['remake'], body.get('before', 0), body.get('after', 0))
    if body.get('lock') and NAME.match(body['lock']):
        set_lock(gd, body['lock'], bool(body.get('on')))
    if body.get('delete') and NAME.match(body['delete']) and body['delete'].endswith('.mp4'):
        for p in [os.path.join(d, body['delete'])] + sides(os.path.join(d, body['delete'])):
            try:
                os.remove(p)
            except OSError:
                pass
        m = meta(gd)
        m['names'].pop(body['delete'], None); m['src'].pop(body['delete'], None)
        m['favs'] = [f for f in m['favs'] if f != body['delete']]
        save_meta(gd, m)
    return listing(gd)


FAVS_MAX = 8


def set_lock(gd, f, on):
    lk = locked(gd)
    (lk.add if on else lk.discard)(f)
    os.makedirs(clip_dir(gd), exist_ok=True)
    with open(os.path.join(clip_dir(gd), 'locked.txt'), 'w', encoding='utf-8') as fh:
        fh.write(''.join(x + '\n' for x in sorted(lk)))


FIELDS = 59.94
MAX_SECONDS = 10 * 60


def remake(gd, f, before=0, after=0):
    ""


    src = meta(gd)['src'].get(f)
    if not src:
        raise ValueError('this clip was made before Sentinel kept where clips come from - it cannot be made longer')
    if not os.path.exists(src['rec']):
        raise ValueError('the recording this clip came from is gone (Sentinel keeps the last few sessions)')



    try:
        before, after = max(-JOIN_MAX_SECONDS, min(MAX_SECONDS, float(before))), max(-JOIN_MAX_SECONDS, min(MAX_SECONDS, float(after)))
    except (TypeError, ValueError):
        raise ValueError('before / after must be seconds')
    cuts = [tuple(x) for x in src.get('cuts') or []]
    fr = vid_field(src, -before) if before < 0 else max(0, int(src['from'] - before * FIELDS))
    to = vid_field(src, vid_len(src) + after) if after < 0 else int(src['to'] + after * FIELDS)
    cuts = [(a, b) for a, b in cuts if a >= fr and b <= to]
    if to - fr - sum(b - a for a, b in cuts) < 2 * FIELDS:
        raise ValueError('a trimmed clip must keep at least 2 seconds')
    if to - fr > MAX_SECONDS * FIELDS:
        raise ValueError(f'at most {MAX_SECONDS // 60} minutes a clip')
    old = meta(gd)['names'].get(f, '')
    if not old:
        try:
            old = time.strftime('%d %b %H:%M', time.strptime(f[5:20], '%Y%m%d_%H%M%S'))
        except ValueError:
            old = f[:-4]



    trim = before < 0 or after < 0
    more = before > 0 or after > 0
    nm = clean_name(f"{old} ({'edited' if trim and more else 'trimmed' if trim else 'longer' if more else 'again'})")
    os.makedirs(clip_dir(gd), exist_ok=True)
    with open(os.path.join(clip_dir(gd), 'requests.txt'), 'a', encoding='utf-8') as fh:
        fh.write(_req_line({'rec': src['rec'], 'from': fr, 'to': to, 'when': int(time.time()), 'name': nm, 'kind': 'trim' if trim else '', 'cuts': cuts}))
    return {'rec': src['rec'], 'from': fr, 'to': to, 'name': nm, 'kind': 'trim' if trim else '', 'cuts': cuts}






def parse_cuts(t):
    out = []
    for x in (t or '').split(','):
        a, _, b = x.partition(':')
        if a.isdigit() and b.isdigit() and int(b) > int(a):
            out.append((int(a), int(b)))
    return sorted(out)[:8]


def cuts_str(cuts):
    return ','.join(f'{a}:{b}' for a, b in cuts)


def vid_len(src):
    ""
    return (src['to'] - src['from'] - sum(b - a for a, b in src.get('cuts') or [])) / FIELDS


def vid_field(src, sec):
    ""
    f = src['from'] + max(0.0, sec) * FIELDS
    for a, b in sorted(src.get('cuts') or []):
        if f >= a:
            f += b - a
    return int(min(f, src['to']))


def cut(gd, f, a, b):
    ""
    src = meta(gd)['src'].get(f)
    if not src:
        raise ValueError('this clip was made before Sentinel kept where clips come from - a part cannot be cut out of it')
    if not os.path.exists(src['rec']):
        raise ValueError('the recording this clip came from is gone (Sentinel keeps the last few sessions)')
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        raise ValueError('the part to cut out must be seconds')
    n = vid_len(src)
    if not (0.5 <= a < b <= n - 0.5):
        raise ValueError('the part to cut out must lie inside the clip (to cut the start or the end, use Keep)')
    if b - a < 1:
        raise ValueError('mark at least one second to cut out')
    ca, cb = vid_field(src, a), vid_field(src, b)
    cuts = sorted([tuple(x) for x in src.get('cuts') or []] + [(ca, cb)])
    merged = []
    for x, y in cuts:
        if merged and x <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], y))
        else:
            merged.append((x, y))
    if len(merged) > 8:
        raise ValueError('at most 8 parts cut out of one clip')
    old = meta(gd)['names'].get(f, '') or auto_label(f)
    nm = clean_name(f'{old} (cut)')
    req = {'rec': src['rec'], 'from': src['from'], 'to': src['to'], 'when': int(time.time()), 'name': nm, 'kind': 'trim', 'cuts': merged}
    os.makedirs(clip_dir(gd), exist_ok=True)
    with open(os.path.join(clip_dir(gd), 'requests.txt'), 'a', encoding='utf-8') as fh:
        fh.write(_req_line(req))
    return req


JOIN_MAX_SECONDS = 30 * 60


def part_start(path):
    ""
    try:
        with open(path, 'rb') as f:
            if f.read(7) != b'NFREC3\n':
                return 0
            f.readline()
            if f.read(1) not in (b'S', b's'):
                return 0
            v = s = 0
            while True:
                b = f.read(1)
                if not b:
                    return 0
                v |= (b[0] & 0x7F) << s; s += 7
                if not b[0] & 0x80:
                    return v
    except OSError:
        return 0


def parts_of(rec):
    ""
    base = rec.split('.rec')[0] + '.rec'
    out, k = [base] if os.path.exists(base) else [], 2
    d = os.path.dirname(base) or '.'
    try:
        segs = sorted((int(m.group(1)), f) for f in os.listdir(d)
                      for m in [__import__('re').fullmatch(__import__('re').escape(os.path.basename(base)) + r'\.seg(\d+)', f)] if m)
    except OSError:
        segs = []
    return out + [os.path.join(d, f) for _, f in segs]


def chain_on(env):
    ""

    return str(env.get('DASH_SNAP') or '') == '1'


def part_for(rec, frm):
    ""

    if part_start(rec) <= frm:
        return rec
    ps = parts_of(rec)
    earlier = ps[:ps.index(rec)] if rec in ps else ps
    for p in reversed(earlier):
        if part_start(p) <= frm:
            return p
    return rec


def join(gd, files):
    ""



    m = meta(gd)
    srcs = [m['src'].get(f) for f in files]
    if len(files) < 2 or any(not x for x in srcs):
        raise ValueError('pick two or more clips Sentinel knows the session of')
    bases = {x['rec'].split('.rec')[0] for x in srcs}
    if len(bases) != 1:
        raise ValueError('these clips come from different sessions - only clips of one session can be joined')
    fr, to = min(x['from'] for x in srcs), max(x['to'] for x in srcs)
    if to - fr > JOIN_MAX_SECONDS * FIELDS:
        raise ValueError(f'at most {JOIN_MAX_SECONDS // 60} minutes a joined clip')
    rec = part_for(srcs[0]['rec'], fr)
    if not os.path.exists(rec):
        raise ValueError('the recording these clips came from is gone (Sentinel keeps the last few sessions)')
    first = sorted(zip(srcs, files), key=lambda t: t[0]['from'])[0][1]
    nm = clean_name(f"{m['names'].get(first) or auto_label(first)} + {len(files) - 1} more (joined)")
    os.makedirs(clip_dir(gd), exist_ok=True)
    with open(os.path.join(clip_dir(gd), 'requests.txt'), 'a', encoding='utf-8') as fh:
        fh.write(f"{rec}\t{fr}\t{to}\t{int(time.time())}\t{nm}\tjoin\n")
    return {'rec': rec, 'from': fr, 'to': to, 'name': nm}


def jumps_from_parts(req, out):
    ""


    secs, k = [], 0
    for p in parts_of(req['rec']):
        st = part_start(p)
        if not os.path.exists(p + '.state') or st < req['from'] or st + 600 > req['to']:
            continue
        import shutil
        if st - req['from'] < 30:
            shutil.copy2(p + '.state', out[:-4] + '.state'); continue
        k += 1
        shutil.copy2(p + '.state', out[:-4] + f'.j{k}.state')
        secs.append(round((st - req['from']) / FIELDS))
    if secs:
        with open(out[:-4] + '.jumps.txt', 'w', encoding='utf-8') as f:
            f.write(' '.join(map(str, secs)) + '\n')
    return secs


def moment_time(rec, field):
    ""


    best = None
    for p in parts_of(rec):
        if not os.path.exists(p + '.state'):
            continue
        st = part_start(p)
        if best is None or abs(st - field) < abs(best[0] - field):
            best = (st, os.path.getmtime(p + '.state'))
    return best[1] + (field - best[0]) / FIELDS if best else None


def stamp_moments(mp4, rec, frm, cuts=None):
    ""



    secs = {0: 0}
    secs.update(dict(jumps_of(mp4)))
    for k, sec in secs.items():
        p = mp4[:-4] + (f'.j{k}.state' if k else '.state')
        t = moment_time(rec, vid_field({'from': frm, 'to': 1 << 40, 'cuts': cuts or []}, sec))
        if t and os.path.exists(p):
            try:
                os.utime(p, (t, t))
            except OSError:
                pass


TAIL_SECONDS = 120


def session_end(gd, src):
    ""

    base = src['rec'].split('.rec')[0]
    return max((x['to'] for x in meta(gd)['src'].values() if x['rec'].split('.rec')[0] == base), default=0)


def edit_room(gd, f):
    ""

    m = meta(gd)
    src = m['src'].get(f)
    if not src or not os.path.exists(src['rec']):
        return None
    base = src['rec'].split('.rec')[0]
    end = session_end(gd, src)
    room_after = (end - src['to']) / FIELDS if end > src['to'] else TAIL_SECONDS
    sess = sorted((x['from'], x['to'], k) for k, x in m['src'].items() if k != f and x['rec'].split('.rec')[0] == base
                  and not x.get('cuts') and os.path.exists(os.path.join(clip_dir(gd), k)))
    room = MAX_SECONDS - vid_len(src)
    return {'before': round(min(src['from'] / FIELDS, room), 1), 'after': round(min(room_after, room), 1),
            'from': src['from'], 'to': src['to'], 'sess': [{'file': k, 'from': a, 'to': b} for a, b, k in sess]}


def session_clips(gd, f, nxt=False):
    ""
    m = meta(gd)
    src = m['src'].get(f)
    if not src:
        raise ValueError('Sentinel does not know where this clip came from - it cannot be joined')
    base = src['rec'].split('.rec')[0]
    same = sorted((x['from'], k) for k, x in m['src'].items() if x['rec'].split('.rec')[0] == base
                  and os.path.exists(os.path.join(clip_dir(gd), k)))
    ks = [k for _, k in same]
    if nxt:
        i = ks.index(f) if f in ks else -1
        ks = ks[i:i + 2] if i >= 0 else []
    if len(ks) < 2:
        raise ValueError('no other clip of this session to join with' if not nxt else 'this is the last clip of its session')
    return ks


def played_at(c):
    ""





    st = c['path'][:-4] + '.state'
    if os.path.exists(st):
        return os.path.getmtime(st)
    js = jumps_of(c['path'])
    if js:
        k, sec = js[0]
        return os.path.getmtime(c['path'][:-4] + f'.j{k}.state') - sec
    try:
        return time.mktime(time.strptime(c['file'][5:20], '%Y%m%d_%H%M%S'))
    except ValueError:
        return os.path.getmtime(c['path'])


def listing(gd):
    ""

    out = []
    m = meta(gd)
    for c in sorted(list_clips(gd), key=lambda c: (played_at(c), c['file'])):
        when = time.strftime('%a %d %b %Y, %H:%M', time.localtime(played_at(c)))
        out.append({'file': c['file'], 'kind': kind_of(c['file']), 'thumb': os.path.basename(c['thumb']) if c['thumb'] else '', 'locked': c['locked'],
                    'mb': round(c['bytes'] / 2 ** 20, 1), 'when': when, 'name': m['names'].get(c['file'], '') or auto_label(c['file']),
                    'fav': c['file'] in m['favs'], 'favrank': m['favs'].index(c['file']) if c['file'] in m['favs'] else -1, 'state': os.path.exists(c['path'][:-4] + '.state'), 'jumps': [sec for _, sec in jumps_of(c['path'])],
                    'remake': c['file'] in m['src'] and os.path.exists(m['src'][c['file']]['rec']),
                    'why_no_edit': '' if c['file'] in m['src'] and os.path.exists(m['src'][c['file']]['rec']) else
                    ('made before Sentinel kept where clips come from' if c['file'] not in m['src'] else
                     "the session it was made from is gone (clips made from 2.01d on keep theirs)"),
                    'secs': round((m['src'][c['file']]['to'] - m['src'][c['file']]['from']) / FIELDS) if c['file'] in m['src'] else 0,
                    'room': edit_room(gd, c['file'])})
    return out


def pending(gd, p=None):
    p = p or os.path.join(clip_dir(gd), 'requests.txt')
    out = []
    try:
        for l in open(p, encoding='utf-8', errors='replace'):
            f = l.rstrip('\n').split('\t')
            if len(f) >= 4 and f[1].isdigit() and f[2].isdigit():
                out.append({'rec': f[0], 'from': int(f[1]), 'to': int(f[2]), 'when': int(f[3]) if f[3].lstrip('-').isdigit() else 0,
                            'name': f[4] if len(f) > 4 else '', 'kind': f[5] if len(f) > 5 else '',
                            'cuts': parse_cuts(f[6]) if len(f) > 6 else []})
    except OSError:
        pass
    return out


def left_recording(text, log, logp=None):
    ""



    l = next((l for l in text.splitlines() if l.startswith('[clip] NOT YOUR PLAY')), None)
    if l:
        log('  this session could not be replayed to its end (the hidden replay went its own way - Sentinel keeps what was still '
            'your play, nothing made up; the log is for the developer' + (f': {logp}' if logp else '') + '): the instant replay is shorter than asked')
    return bool(l)


def log_times(text, log):
    ""

    for l in text.splitlines():
        if l.startswith('[clip] time:'):
            log('  clip ' + l[len('[clip] '):])








CLIP_TURBO = 6


def turbo_of(env):
    try:
        t = int((env or {}).get('CLIP_TURBO') or os.environ.get('CLIP_TURBO') or CLIP_TURBO)
    except ValueError:
        t = CLIP_TURBO
    return max(1, min(t, 16))












RIDE_QUIET, RIDE_MAX = 5, 150


def ride_state(gd):
    try:
        st = json.load(open(os.path.join(gd, 'discovery.json'), encoding='utf-8'))
    except (OSError, ValueError):
        st = {}
    r = st.get('ridealong') if isinstance(st.get('ridealong'), dict) else {}
    return st, {'quiet': int(r.get('quiet') or 0), 'complete': bool(r.get('complete')), 'runs': int(r.get('runs') or 0),
                'textures': int(r.get('textures') or 0), 'streams': int(r.get('streams') or 0)}


def ride_env(gd, base_env):
    ""
    if str(base_env.get('DISCOVER_IN_REPLAYS', '')).strip() == '0':
        return {}, None
    _, r = ride_state(gd)
    ad = os.path.join(gd, 'hdauto', 'answers')
    try:
        os.makedirs(ad, exist_ok=True)
    except OSError:
        return {}, None
    return {'HDLEARN': ad, 'HDLEARN_MAX': '1' if r['complete'] else str(RIDE_MAX)}, {'streams': stream_count(gd), 'complete': r['complete']}


def stream_count(gd):
    try:
        return sum(1 for l in open(os.path.join(gd, 'streams.txt'), encoding='utf-8', errors='replace') if l.strip() and not l.startswith('#'))
    except OSError:
        return 0


RIDE_LINE = __import__('re').compile(r'^\[hdtex\] answers: (\d+) new texture\(s\) written, (\d+) already known', __import__('re').M)


RIDE_LOCK = threading.Lock()


def ride_after(gd, before, text, log=print):
    ""
    if before is None:
        return None
    with RIDE_LOCK:
        return _ride_after(gd, before, text, log)


def _ride_after(gd, before, text, log):
    newt = sum(int(m.group(1)) for m in RIDE_LINE.finditer(text or ''))
    news = max(0, stream_count(gd) - before['streams'])
    st, r = ride_state(gd)
    r['runs'] += 1; r['textures'] += newt; r['streams'] += news
    if newt or news:
        if r['complete']:
            log(f'  discovery: something new in this replay ({newt} texture(s), {news} stream(s)) - collecting again')
        r['quiet'] = 0; r['complete'] = False
    else:
        r['quiet'] += 1
        if r['quiet'] >= RIDE_QUIET and not r['complete']:
            r['complete'] = True
            log(f'  discovery: {RIDE_QUIET} replays in a row found nothing new - this game looks complete (only a quick check from now on)')
    st['ridealong'] = dict(r, when=time.strftime('%Y-%m-%d %H:%M'))
    try:
        tmp = os.path.join(gd, 'discovery.json.tmp')
        json.dump(st, open(tmp, 'w', encoding='utf-8'), indent=1); os.replace(tmp, os.path.join(gd, 'discovery.json'))
    except OSError:
        pass
    return r


def session_settings(rec):
    ""





    try:
        import replay as _rp
        base = re.sub(r'(\.rec)(\.seg\d+)?$', r'\1', rec or '')
        return _rp.recorded_settings(base)[0] if base.endswith('.rec') else {}
    except Exception:
        return {}


def render_one(j, base_env, req, out, log=print, timeout=900):
    ""
    env = dict(base_env)
    for k in ('REC', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE', 'STATE_LOAD', 'TEXMARK_DIR', 'HDLEARN', 'PAD_SCRIPT'):
        env.pop(k, None)
    env.update(session_settings(req.get('rec', '')))


    env.update(REPLAY=part_for(req['rec'], req['from']), REPLAY_CHAIN='1' if chain_on(base_env) else '0',
               CLIP_OUT=out, CLIP_FROM=str(req['from']), CLIP_TO=str(req['to']), HIDDENWINDOW='1',
               CLIP_JUMP_EVERY=str(int(JUMP_SECS * FIELDS)),
               VOLUME='0', REPLAY_CONTINUE='1', AUTO_RECORD='0')
    if turbo_of(base_env) > 1:
        env['TURBO'] = str(turbo_of(base_env))
    if req.get('cuts'):
        env['CLIP_CUT'] = cuts_str(req['cuts'])
    else:
        env.pop('CLIP_CUT', None)
    if req.get('kind') == 'join':
        env['CLIP_STATE'] = '0'; env.pop('CLIP_JUMP_EVERY', None)
    scale, height = QUALITY[prefs()['quality']]
    if scale:
        env['GPU_SCALE'] = scale
    env['CLIP_HEIGHT'] = str(height)
    logp = out[:-4] + '_log.txt'
    gdir_ = os.path.dirname(os.path.dirname(out))
    radd, rbefore = ride_env(gdir_, base_env)
    env.update(radd)

    def run(env):
        rc, text, hung = call_watched([j['exe']] + j['args'], j.get('cwd'), env, logp, timeout, 1, log)
        if hung:
            rc, keep[0] = 0, True
        return rc, (text if rc is not None else '')
    keep = [False]
    rc, text = run(env)
    passes = text or ''
    if rc is None:
        log(f'  clip: the replay took longer than {timeout // 60} min - stopped'); return False
    mem, div = memory_then_diverged(text, req['from'])
    if mem and div:
        log('  clip: its memory (Jump back in) is saved; the video is made once more without it (the save moved the replay)')
        rc, text = run(dict(env, CLIP_STATE='0'))
        passes += '\n' + (text or '')
        if rc is None:
            log(f'  clip: the replay took longer than {timeout // 60} min - stopped'); return False
    ride_after(gdir_, rbefore, passes, log)
    ok = '[clip] SAVED' in text and os.path.exists(out) and os.path.getsize(out) > 1000
    line = next((l for l in text.splitlines() if l.startswith('[clip] SAVED') or l.startswith('[clip] FAILED')
                 or l.startswith('[clip] could not')), '')
    if not ok:
        log(f'  clip NOT saved (exit {rc}): {line or "the replay did not reach the moment"} - log: {logp}')
        return False
    if '[replay] DIVERGED' in text or '[replay] STALLED' in text:
        log('  clip: note - the replay went its own way part of the way (the clip may differ a little from what you saw)')
    log_times(text, log)
    left = left_recording(text, log, logp)
    if req.get('kind') == 'join':
        jumps_from_parts(req, out)
    stamp_moments(out, req['rec'], req['from'], req.get('cuts'))
    if not os.path.exists(out[:-4] + '.jpg'):
        thumb(out)
    if not keep[0] and not left:
        try:
            os.remove(logp)
        except OSError:
            pass
    return True


FIELD = __import__('re').compile(r'VI field (\d+)')


def memory_then_diverged(text, frm):
    ""



    saved = memory_saved(text)
    div = left_at(text)
    return saved, saved and div is not None and div >= frm


def second_pass_wanted(text, mems):
    ""


    div = left_at(text)
    return div is not None and (div >= min(mems.values()) if mems else memory_saved(text))


def memory_saved(text):
    ""

    return any(l.startswith('[clip] memory saved') or (l.startswith('[state] state ') and l.rstrip().endswith('saved'))
               for l in text.splitlines())


LEFT = ('[replay] DIVERGED', '[replay] STALLED', '[clip] NOT YOUR PLAY')


def left_at(text):
    ""





    return next((int(m.group(1)) if m else 0 for l in text.splitlines() if l.startswith(LEFT) for m in [FIELD.search(l)]), None)


def thumb(mp4):
    ""

    jpg = mp4[:-4] + '.jpg'
    try:
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-ss', '1', '-i', mp4, '-frames:v', '1', '-vf', 'scale=320:-2', jpg],
                       timeout=60, capture_output=True)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return jpg if os.path.exists(jpg) else ''


STALE_SECS = 600
BEAT_SECS = 30


def adopt_stale(gd, log=None, now=None):
    ""



    d, now, n = clip_dir(gd), now or time.time(), 0
    try:
        names = [x for x in os.listdir(d) if x.startswith('requests.') and x.endswith('.working')]
    except OSError:
        return 0
    for x in names:
        p = os.path.join(d, x)
        try:
            if now - os.path.getmtime(p) < STALE_SECS:
                continue
            mine = p + '.adopt'
            os.replace(p, mine)
            body = open(mine, encoding='utf-8', errors='replace').read()
            if body:
                with open(os.path.join(d, 'requests.txt'), 'a', encoding='utf-8') as f:
                    f.write(body if body.endswith('\n') else body + '\n')
            os.remove(mine)
            n += sum(1 for l in body.splitlines() if l.strip())
        except OSError:
            continue
    if n and log:
        log(f'  {n} clip request(s) from a session that was cut off (shut down / closed) are waiting again')
    return n


class _Beat:
    ""
    def __init__(self, path):
        self.path, self.stop = path, threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while not self.stop.wait(BEAT_SECS):
            try:
                os.utime(self.path)
            except OSError:
                return


PROG = {'done': 0, 'total': 0}
_PROG_LOCK = threading.Lock()


def progress(log, add=0, total=None):
    ""
    with _PROG_LOCK:
        if total is not None:
            PROG.update(done=0, total=total)
        PROG['done'] += add
        d, t = PROG['done'], PROG['total']
    if t:
        log(f'[clips] making {min(d, t)} of {t}')


def waiting(gd):
    ""
    adopt_stale(gd)
    reqs = pending(gd)
    return sum(1 for r in reqs if r.get('kind') not in ('auto', 'movie', 'movie-partial')) + len({r['when'] for r in reqs if r.get('kind') == 'auto'})




def referenced_sessions(gd):
    ""




    out = set()
    for r in pending(gd):
        b = os.path.basename(r['rec'])
        out.add(b.split('.rec')[0])
    m = meta(gd)
    for c in list_clips(gd):
        src = m['src'].get(c['file'])
        if src and os.path.exists(src['rec']):
            out.add(os.path.basename(src['rec']).split('.rec')[0])
    return out


def auto_plan(autos, base_env):
    ""



    dash, latest = auto_prefs(base_env)
    split = int(AUTO_SECS * FIELDS)
    groups = [[r for r in autos if r['when'] == w] for w in sorted({r['when'] for r in autos})]
    need = dash if dash else (1 if latest else 0)
    out = []
    for gi in range(len(groups) - 1, -1, -1):
        if need <= 0:
            break
        keep = []
        for r in reversed(groups[gi]):
            if need <= 0:
                break
            ps = minutes_of(r['from'], r['to'], split)
            take = ps[-need:]
            keep.insert(0, dict(r, **{'from': take[0][0]}))
            need -= len(take)
        env_g = dict(base_env)
        if gi != len(groups) - 1:
            env_g['CLIP_LATEST'] = ''
        if not dash and gi != len(groups) - 1:
            continue
        out.insert(0, (keep, env_g))
    return out


def wait_while_playing(gd, log=print, poll=5.0, max_wait=12 * 3600):
    ""

    p = os.path.join(os.path.dirname(gd), '.playing')
    said, t0 = False, time.time()
    while os.path.exists(p) and time.time() - t0 < max_wait:
        try:
            pid = int(open(p).read().split()[0])
        except (OSError, ValueError, IndexError):
            return
        if pid == os.getpid() or not _alive(pid):
            return
        if not said:
            log('  a game is being played - the clips wait until it closes'); said = True
        time.sleep(poll)


def _alive(pid):
    if os.name == 'nt':
        try:
            out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, timeout=10).stdout
            return str(pid) in out
        except (OSError, subprocess.TimeoutExpired):
            return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def retry_name(names, nm):
    ""

    if not nm.endswith(' - retry'):
        return nm
    used = [int(x.rsplit(' ', 1)[1]) for x in names.values() if x.startswith(nm + ' ') and x.rsplit(' ', 1)[1].isdigit()]
    return f'{nm} {max(used, default=0) + 1}'


def render_requests(game, gd, j, base_env, log=print, when='close'):
    ""




    if when == 'close' and base_env.get('CLIP_WHEN', '') in ('', 'ask') and any(r.get('kind') == 'auto' for r in pending(gd)):
        when = 'ask'
    if when == 'close' and base_env.get('CLIP_WHEN') == 'later':
        n = waiting(gd)
        if n:
            log(f'  {n} clip(s) waiting - make them whenever you like with "Make waiting clips" (Library) or the game card')
        return []



    adopt_stale(gd, log)
    req_path = os.path.join(clip_dir(gd), f'requests.{os.getpid()}.{time.time_ns()}.working')
    try:
        os.replace(os.path.join(clip_dir(gd), 'requests.txt'), req_path)
    except OSError:
        return []
    reqs = pending(gd, req_path)
    if not reqs:
        try:
            os.remove(req_path)
        except OSError:
            pass
        return []
    beat = _Beat(req_path)
    try:
        return _render_claimed(game, gd, j, base_env, log, when, req_path, reqs)
    finally:
        beat.stop.set()


def _req_line(r):
    return (f'{r["rec"]}\t{r["from"]}\t{r["to"]}\t{r["when"]}\t{r.get("name", "")}\t{r.get("kind", "")}'
            + (f'\t{cuts_str(r["cuts"])}' if r.get('cuts') else '') + '\n')


def hold(gd, reqs):
    ""
    with open(os.path.join(clip_dir(gd), 'requests.txt'), 'a', encoding='utf-8') as f:
        for r in reqs:
            f.write(_req_line(r))


def ask_minutes(autos, base_env):
    ""
    split = int(AUTO_SECS * FIELDS)
    return sum(len(minutes_of(r['from'], r['to'], split)) for grp, _ in auto_plan(autos, base_env) for r in grp)


def ask_line(game, autos, base_env, log):
    ""




    n = ask_minutes(autos, base_env)
    log(f'  your instant replays ({n} minute(s)) wait for your answer - Sentinel asks whether to make them')
    log(f'[clipask] {game} {n}')


def drop_autos(gd):
    ""

    p = os.path.join(clip_dir(gd), 'requests.txt')
    tmp = p + f'.{os.getpid()}.drop'
    try:
        os.replace(p, tmp)
    except OSError:
        return 0
    reqs = pending(gd, tmp)
    keep = [r for r in reqs if r.get('kind') != 'auto']
    hold(gd, keep)
    try:
        os.remove(tmp)
    except OSError:
        pass
    return len(reqs) - len(keep)


def trim_autos(gd, minutes):
    ""


    p = os.path.join(clip_dir(gd), 'requests.txt')
    tmp = p + f'.{os.getpid()}.trim'
    try:
        os.replace(p, tmp)
    except OSError:
        return 0
    reqs = pending(gd, tmp)
    autos = [r for r in reqs if r.get('kind') == 'auto']
    split = int(AUTO_SECS * FIELDS)
    need, keep = max(0, int(minutes)), []
    for w in sorted({r['when'] for r in autos}, reverse=True):
        for r in reversed([r for r in autos if r['when'] == w]):
            if need <= 0:
                break
            take = minutes_of(r['from'], r['to'], split)[-need:]
            keep.insert(0, dict(r, **{'from': take[0][0]}))
            need -= len(take)
    hold(gd, [r for r in reqs if r.get('kind') != 'auto'] + keep)
    try:
        os.remove(tmp)
    except OSError:
        pass
    return max(0, int(minutes)) - max(0, need)


def _render_claimed(game, gd, j, base_env, log, when, req_path, reqs):
    made = []
    movies = [r for r in reqs if r.get('kind') in ('movie', 'movie-partial')]
    reqs = [r for r in reqs if r.get('kind') not in ('movie', 'movie-partial')]
    autos = [r for r in reqs if r.get('kind') == 'auto']
    reqs = [r for r in reqs if r.get('kind') != 'auto']
    if when == 'ask' and autos:
        ask_line(game, autos, base_env, log)
        hold(gd, autos + movies)
        autos = []; movies = []
        if not reqs:
            try:
                os.remove(req_path)
            except OSError:
                pass
            return made
    if reqs:
        log(f'  saving {len(reqs)} clip(s) you requested (F4 / "Save a clip") - the moment is replayed hidden, a minute or two each')
    left = []
    plan = list(auto_plan(autos, base_env))
    progress(log, total=sum(len(g) if isinstance(g, list) else 1 for g, _ in plan) + len(reqs))
    for grp, env_g in plan:
        if when == 'now':
            wait_while_playing(gd, log)
        try:
            made += render_auto(gd, j, env_g, grp, log)
        except Exception as e:
            log(f'  dash cam / latest not made: {e}')
    for r in reqs:
        if when == 'now':
            wait_while_playing(gd, log)
        stamp = time.strftime('%Y%m%d_%H%M%S', time.localtime(r['when'] or time.time()))
        out = os.path.join(clip_dir(gd), f'clip_{stamp}.mp4')
        k = 2
        while os.path.exists(out):
            out = os.path.join(clip_dir(gd), f'clip_{stamp}_{k}.mp4'); k += 1
        if not os.path.exists(r['rec']):
            log(f'  clip skipped: its recording {os.path.basename(r["rec"])} is gone'); progress(log, 1); continue
        if render_one(j, base_env, r, out, log):
            made.append(os.path.basename(out))
            m = meta(gd)
            m['src'][os.path.basename(out)] = {'rec': r['rec'], 'from': r['from'], 'to': r['to'], **({'cuts': r['cuts']} if r.get('cuts') else {})}
            if r.get('name'):
                m['names'][os.path.basename(out)] = retry_name(m['names'], clean_name(r['name']))
            save_meta(gd, m)
            if r.get('kind') == 'trim':
                change(gd, {'lock': os.path.basename(out), 'on': True})
            log(f'  clip saved: {os.path.basename(out)} ({(r["to"] - r["from"]) / 59.94:.0f} s)')
        else:
            left.append(r)
        progress(log, 1)
    for r in movies:
        try:
            capture_movie(gd, j, base_env, r, log)
        except Exception as e:
            log(f'  movie not kept: {e}')
    progress(log, max(0, PROG['total'] - PROG['done']))
    log('[clips] all done')
    try:
        if left:
            with open(os.path.join(clip_dir(gd), 'requests_failed.txt'), 'a', encoding='utf-8') as f:
                for r in left:
                    f.write(f'{r["rec"]}\t{r["from"]}\t{r["to"]}\t{r["when"]}\n')
        os.remove(req_path)
    except OSError:
        pass
    gone = prune(gd, log)
    if gone:
        log(f'  older clips removed to keep {slots()}: {", ".join(gone)}')
    return made






GLOW_W, GLOW_H, GLOW_FPS, GLOW_ROWS = 16, 10, 8, 2400
GLOW_LOCK = threading.Lock()


def glow_strip(mp4, cache_dir):
    ""





    import hashlib
    import struct
    import zlib
    try:
        st = os.stat(mp4)
    except OSError:
        return None
    key = hashlib.sha1(f'{os.path.abspath(mp4)}|{st.st_size}|{int(st.st_mtime)}|{GLOW_FPS}|{GLOW_ROWS}'.encode()).hexdigest()[:20]
    out = os.path.join(cache_dir, key + '.png')
    if os.path.exists(out):
        return out
    with GLOW_LOCK:
        if os.path.exists(out):
            return out
        try:
            r = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', mp4, '-an', '-vf',
                                f'fps={GLOW_FPS},scale={GLOW_W}:{GLOW_H}:flags=area', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                               capture_output=True, timeout=300, creationflags=(0x08000000 | 0x4000 if sys.platform == 'win32' else 0))
        except (OSError, subprocess.TimeoutExpired):
            return None
        cell = GLOW_W * GLOW_H * 3
        cells = [r.stdout[i:i + cell] for i in range(0, len(r.stdout) - cell + 1, cell)]
        if not cells:
            return None
        if len(cells) > GLOW_ROWS:
            cells = [cells[i * len(cells) // GLOW_ROWS] for i in range(GLOW_ROWS)]
        rows = []
        for c in cells:
            mx = max(1, max(c)); k = min(2.2, 200 / mx)
            px = bytes(min(255, int(v * k)) for v in c) if k > 1.05 else c
            for y in range(GLOW_H):
                rows.append(b'\0' + px[y * GLOW_W * 3:(y + 1) * GLOW_W * 3])
        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
        png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', GLOW_W, GLOW_H * len(cells), 8, 2, 0, 0, 0))
               + chunk(b'IDAT', zlib.compress(b''.join(rows), 6)) + chunk(b'IEND', b''))
        os.makedirs(cache_dir, exist_ok=True)
        tmp = out + f'.{os.getpid()}.tmp'
        open(tmp, 'wb').write(png); os.replace(tmp, out)
        return out


def movies_dir(gd):
    return os.path.join(gd, 'movies')


def captured(gd):
    try:
        m = json.load(open(os.path.join(movies_dir(gd), 'captured.json'), encoding='utf-8'))
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError):
        return {}


def movie_wanted(gd, r):
    ""
    name = re.sub(r'[^\w.-]+', '_', os.path.splitext(r.get('name') or 'movie')[0])[:80] or 'movie'
    have = captured(gd).get(name)
    partial = r.get('kind') == 'movie-partial'
    if have and os.path.exists(os.path.join(movies_dir(gd), have.get('file', ''))):
        if not have.get('partial'):
            return None
        if partial and (r['to'] - r['from']) / FIELDS <= have.get('secs', 0) + 1:
            return None
    return name


def capture_movie(gd, j, base_env, r, log=print):
    name = movie_wanted(gd, r)
    if not name:
        return None
    if not os.path.exists(r['rec']):
        log(f'  movie {r.get("name")}: its recording is gone'); return None
    os.makedirs(movies_dir(gd), exist_ok=True)
    work = os.path.join(movies_dir(gd), f'{name}.part.mp4')
    log(f'  keeping the movie {r.get("name")} ({(r["to"] - r["from"]) / FIELDS:.0f} s{", partly - it was skipped" if r.get("kind") == "movie-partial" else ""}) in the Movies card')
    if not render_one(j, dict(base_env, DISCOVER_IN_REPLAYS='0'), dict(r, kind=''), work, log):
        for p in (work, work[:-4] + '.jpg', work[:-4] + '.state', work[:-4] + '.jumps.txt'):
            try:
                os.remove(p)
            except OSError:
                pass
        return None
    out = os.path.join(movies_dir(gd), name + '.mp4')
    os.replace(work, out)
    if os.path.exists(work[:-4] + '.jpg'):
        os.replace(work[:-4] + '.jpg', out[:-4] + '.jpg')
    for p in [work[:-4] + '.state', work[:-4] + '.jumps.txt'] + [work[:-4] + f'.j{k}.state' for k in range(64)]:
        try:
            os.remove(p)
        except OSError:
            pass
    m = captured(gd)
    m[name] = {'file': name + '.mp4', 'disc_file': r.get('name') or name, 'partial': r.get('kind') == 'movie-partial',
               'secs': round((r['to'] - r['from']) / FIELDS, 1), 'when': int(time.time())}
    tmp = os.path.join(movies_dir(gd), 'captured.json.tmp')
    json.dump(m, open(tmp, 'w', encoding='utf-8'), indent=1); os.replace(tmp, os.path.join(movies_dir(gd), 'captured.json'))
    log(f'  movie kept: {name}.mp4')
    return out


AUTO_SECS = 60
DASH_SLOTS = (2, 3, 5, 10, 15, 20)
PIECE = __import__('re').compile(r'^\[clip\] SAVED (.+?): (\d+) video frames')

CLOSE_GRACE = 45
def call_watched(cmd, cwd, env, logp, timeout, pieces=1, log=print, grace=None):
    ""




    import subprocess, time
    grace = CLOSE_GRACE if grace is None else grace
    t0, done_at, rc = time.time(), None, None
    with open(logp, 'w', encoding='utf-8', errors='replace') as f:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT)
        while True:
            try:
                rc = p.wait(timeout=1.0); break
            except subprocess.TimeoutExpired:
                pass
            if done_at is None:
                try:
                    t = open(logp, encoding='utf-8', errors='replace').read()
                except OSError:
                    t = ''
                if sum(1 for l in t.splitlines() if PIECE.match(l)) >= pieces or '\n[clip] FAILED' in '\n' + t:
                    done_at = time.time()
            if (done_at is not None and time.time() - done_at > grace) or time.time() - t0 > timeout:
                p.kill()
                try:
                    p.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    pass
                rc = None if done_at is None else -9
                break
    text = open(logp, encoding='utf-8', errors='replace').read()
    hung = int(time.time() - done_at) if done_at is not None and rc == -9 else 0
    if hung:
        log(f'  clip: the hidden replay did not close by itself after its video was written - stopped after {hung} s (its log kept for the developer: {logp})')
    return rc, text, hung
MEMLINE = __import__('re').compile(r'^\[clip\] memory saved at VI field (\d+): (.+)$')


def auto_prefs(env):
    ""
    try:
        d = int(env.get('DASHCAM') or 0)
    except ValueError:
        d = 0
    return (d if d in DASH_SLOTS else 0), env.get('CLIP_LATEST', '') == '1'


def clip_auto(env):
    ""
    d, latest = auto_prefs(env)
    return max(d, 1 if latest else 0)


def minutes_of(frm, to, split):
    ""



    ps = pieces_of(frm, to, split)
    if len(ps) > 1 and ps[0][1] - ps[0][0] < split * 0.05:
        ps = [(ps[0][0], ps[1][1])] + ps[2:]
    return ps


def pieces_of(frm, to, split):
    ""
    n = max(1, -(-(to - frm) // split))
    out, end = [], to
    for _ in range(n):
        out.append((max(frm, end - split), end)); end -= split
    return out[::-1]


def _move(src, dst):
    for a, b in [(src, dst)] + [(x, dst[:-4] + x[len(src) - 4:]) for x in sides(src)]:
        try:
            if os.path.exists(b):
                os.remove(b)
            if os.path.exists(a):
                os.replace(a, b)
        except OSError:
            pass


def render_auto(gd, j, base_env, parts, log=print, timeout=3600):
    ""







    dash, latest = auto_prefs(base_env)
    if not dash and not latest:
        return []
    if isinstance(parts, dict):
        parts = [parts]
    parts = [r for r in parts if os.path.exists(r['rec']) or log(f'  dash cam / latest: a recording part is gone ({os.path.basename(r["rec"])})')]
    if not parts:
        return []
    rname = next((p.get('name') for p in parts if p.get('name')), '')
    split = int(AUTO_SECS * FIELDS)
    os.makedirs(clip_dir(gd), exist_ok=True)
    saved, rng = [], {}
    groups = snap_groups(parts, base_env)
    if groups:
        width = parallel_of(base_env, len(groups))
        log(f'  dash cam / latest: {len(parts)} snapshot minute(s) in {len(groups)} replay(s) of {piece_min(base_env)} min'
            + (f', {width} at once' if width > 1 else ''))
        def one(ng):
            return _ticked(_render_group(gd, j, base_env, ng[1], ng[0], log, timeout), log, len(ng[1]))
        if width > 1:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=width) as ex:
                res = list(ex.map(one, enumerate(groups)))
        else:
            res = [one(ng) for ng in enumerate(groups)]
        for s_, g_ in res:
            saved += s_; rng.update(g_)
        if not saved:
            log('  dash cam / latest: the replay did not reach the session\'s end - no automatic clip'); return []
        return _hand_out(gd, saved, rng, dash_slots(dash, base_env), latest, log, rname)



    width = parallel_of(base_env, len(parts))
    if width > 1:
        log(f'  dash cam / latest: {len(parts)} recording parts, {width} replayed at once')
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=width) as ex:
            res = list(ex.map(lambda nr: _ticked(_render_part(gd, j, base_env, nr[1], split, nr[0], log, timeout), log),
                              enumerate(parts)))
    else:
        res = [_ticked(_render_part(gd, j, base_env, r, split, n, log, timeout), log) for n, r in enumerate(parts)]
    for s_, g_ in res:
        saved += s_; rng.update(g_)
    if not saved:
        log('  dash cam / latest: the replay did not reach the session\'s end - no automatic clip'); return []
    return _hand_out(gd, saved, rng, dash, latest, log, rname)


def _ticked(res, log, k=1):
    progress(log, k)
    return res


def piece_min(env):
    ""
    try:
        return max(1, min(5, int(env.get('DASH_PIECE_MIN') or 1)))
    except ValueError:
        return 1


def dash_slots(dash, env):
    ""
    return -(-dash // piece_min(env)) if dash else 0


def snap_groups(parts, env):
    ""





    try:
        snap = float(env.get('DASH_SNAP_SECS') or 60) * FIELDS
    except ValueError:
        snap = 60 * FIELDS
    if not chain_on(env) or not any(os.path.exists(r['rec'] + '.state') for r in parts):
        return []
    for i, r in enumerate(parts):
        if i and (abs(part_start(r['rec']) - r['from']) > 2 or not os.path.exists(r['rec'] + '.state')):
            return []
        if r['to'] - r['from'] > 1.5 * snap:
            return []
        if i and r['from'] != parts[i - 1]['to'] and abs(r['from'] - parts[i - 1]['to']) > 2:
            return []
    k, out, cur = piece_min(env), [], []
    for r in reversed(parts):
        cur.insert(0, r)
        if len(cur) == k:
            out.insert(0, cur); cur = []
    if cur:
        out.insert(0, cur)
    return out


def _render_group(gd, j, base_env, grp, n, log, timeout):
    ""
    work = os.path.join(clip_dir(gd), f'clip_autowork_{os.getpid()}_{n}.mp4')
    env = {k: v for k, v in base_env.items() if k not in ('CLIP_AUTO', 'CLIP_SPLIT')}
    req = {'rec': grp[0]['rec'], 'from': grp[0]['from'], 'to': grp[-1]['to'], 'kind': 'join'}
    if not render_one(j, env, req, work, log, timeout):
        return [], {}
    return [work], {work: (req['rec'], req['from'], req['to'])}


def parallel_of(env, nparts):
    ""
    v = (env or {}).get('CLIP_PARALLEL', '')
    try:
        w = int(v) if v else max(1, min(4, (os.cpu_count() or 4) // 4))
    except ValueError:
        w = 1
    return max(1, min(w, 8, nparts))


def _render_part(gd, j, base_env, r, split, n, log, timeout):
    ""
    work = os.path.join(clip_dir(gd), f'clip_autowork_{os.getpid()}_{n}.mp4')
    env = dict(base_env)
    for k in ('REC', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE', 'STATE_LOAD', 'TEXMARK_DIR', 'HDLEARN', 'PAD_SCRIPT', 'CLIP_AUTO'):
        env.pop(k, None)
    env.update(session_settings(r['rec']))
    env.update(REPLAY=r['rec'], CLIP_OUT=work, CLIP_FROM=str(r['from']), CLIP_TO=str(r['to']), CLIP_SPLIT=str(split),
               CLIP_JUMP_EVERY=str(int(JUMP_SECS * FIELDS)),
               HIDDENWINDOW='1', VOLUME='0', REPLAY_CONTINUE='1', AUTO_RECORD='0')
    if turbo_of(base_env) > 1:
        env['TURBO'] = str(turbo_of(base_env))
    scale, height = QUALITY[prefs()['quality']]
    if scale:
        env['GPU_SCALE'] = scale
    env['CLIP_HEIGHT'] = str(height)
    logp = work[:-4] + '_log.txt'
    radd, rbefore = ride_env(gd, base_env)
    env.update(radd)
    plan = pieces_of(r['from'], r['to'], split)
    log(f'  dash cam / latest: {(r["to"] - r["from"]) / FIELDS / 60:.1f} min of {os.path.basename(r["rec"])} in {len(plan)} piece(s) - replayed hidden from its start state')

    keep = [False]
    def run(env):
        rc, text, hung = call_watched([j['exe']] + j['args'], j.get('cwd'), env, logp, timeout, len(plan), log)
        keep[0] = keep[0] or bool(hung)
        return text
    text = run(env)
    passes = text or ''
    mems = {m.group(2).strip(): int(m.group(1)) for m in (MEMLINE.match(l) for l in text.splitlines()) if m}
    div = left_at(text)
    if second_pass_wanted(text, mems):


        for p, fld in mems.items():
            if fld >= div:
                try:
                    os.remove(p)
                except OSError:
                    pass
        log('  dash cam / latest: a memory save moved the replay - the videos are made once more without saves')
        text = run(dict(env, CLIP_STATE='0'))
        passes += '\n' + (text or '')
    ride_after(gd, rbefore, passes, log)
    saved = [m.group(1).strip() for m in (PIECE.match(l) for l in text.splitlines()) if m]
    saved = [p for p in saved if os.path.exists(p) and os.path.getsize(p) > 1000]
    log_times(text, log)
    left = left_recording(text, log, logp)
    if not keep[0] and not left and left_at(text) is None:
        try:
            os.remove(logp)
        except OSError:
            pass
    rng = {p: (r['rec'],) + plan[i] for i, p in enumerate(saved)} if len(saved) == len(plan) else {}
    return saved, rng


def _hand_out(gd, saved, rng, dash, latest, log, rname=''):
    ""


    for p in saved:
        if p in rng:
            stamp_moments(p, rng[p][0], rng[p][1])
    made = []
    m = meta(gd)
    lk = locked(gd)
    if latest and 'clip_latest.mp4' in lk:
        log('  latest replay: clip_latest.mp4 is locked - kept, not replaced (unlock it on its card)')
        latest = False
        if not dash:
            for p in saved:
                for q in [p] + sides(p):
                    try:
                        os.remove(q)
                    except OSError:
                        pass
    if latest:
        last = saved[-1]
        dst = os.path.join(clip_dir(gd), 'clip_latest.mp4')
        if dash:
            import shutil
            for a, b in [(last, dst)] + [(x, dst[:-4] + x[len(last) - 4:]) for x in sides(last)]:
                if os.path.exists(a):
                    shutil.copy2(a, b)
                elif os.path.exists(b):
                    os.remove(b)
        else:
            _move(last, dst)
        if last in rng:
            m['src']['clip_latest.mp4'] = {'rec': rng[last][0], 'from': rng[last][1], 'to': rng[last][2]}
        made.append('clip_latest.mp4')
        log('  latest replay saved: clip_latest.mp4 (the last minute; Jump back in from its start)')
    if dash:




        held = sum(1 for f in lk if re.fullmatch(r'clip_dashcam_\d+\.mp4', f))
        ring = dash + held
        nxt = m.get('dashcam_next', 1) if isinstance(m.get('dashcam_next'), int) else 1
        for p in saved:
            if not os.path.exists(p):
                continue
            slot = None
            for k in range(ring):
                cand = (nxt - 1 + k) % ring + 1
                if f'clip_dashcam_{cand}.mp4' not in lk:
                    slot = cand; break
            if slot is None:
                log(f'  dash cam: all {dash} slots are locked - this piece is not kept (unlock one to make room)')
                for q in [p] + sides(p):
                    try:
                        os.remove(q)
                    except OSError:
                        pass
                continue
            name = f'clip_dashcam_{slot}.mp4'
            _move(p, os.path.join(clip_dir(gd), name))
            m['names'].pop(name, None)
            if p in rng:
                m['src'][name] = {'rec': rng[p][0], 'from': rng[p][1], 'to': rng[p][2]}
            made.append(name)
            nxt = slot % ring + 1
        m['dashcam_next'] = nxt
        for f in list_clips(gd):
            mm = re.fullmatch(r'clip_dashcam_(\d+)\.mp4', f['file'])
            if mm and int(mm.group(1)) > ring and f['file'] not in lk:
                for q in [f['path']] + sides(f['path']):
                    try:
                        os.remove(q)
                    except OSError:
                        pass
                m['names'].pop(f['file'], None); m['src'].pop(f['file'], None)
                log(f'  dash cam: {f["file"]} (unlocked, past the {ring} slots) removed')
        log(f'  dash cam: {sum(1 for x in made if x.startswith("clip_dashcam_"))} piece(s) saved in its {dash} slots'
            + (f' (+ {held} locked, kept beside them)' if held else ''))
    if rname:
        for f in made:
            m['names'][f] = retry_name(m['names'], clean_name(rname))
    elif re.search(r' - retry \d+$', m['names'].get('clip_latest.mp4', '')) and 'clip_latest.mp4' in made:
        m['names'].pop('clip_latest.mp4')
    save_meta(gd, m)
    for p in saved:
        for q in [p] + sides(p):
            try:
                if os.path.exists(q) and os.path.basename(q).startswith('clip_autowork_'):
                    os.remove(q)
            except OSError:
                pass
    return made


def main(argv):
    if len(argv) >= 2 and argv[1] == 'renderall':
        sys.path.insert(0, HERE)
        import sentinel_cli
        gs = [g for g in sorted(os.listdir(sentinel_cli.GAMES)) if os.path.isfile(os.path.join(sentinel_cli.GD(g), 'launch.json'))
              and waiting(sentinel_cli.GD(g))]
        print(f'[clipsall] {len(gs)} game(s) with clips waiting', flush=True)
        for i, g in enumerate(gs, 1):
            print(f'[clipsall] {i}/{len(gs)} {g}', flush=True)
            j = json.load(open(os.path.join(sentinel_cli.GD(g), 'launch.json'), encoding='utf-8'))
            made = render_requests(g, sentinel_cli.GD(g), j, sentinel_cli.launch_env(g), when='now')
            print(f'[clipsall] {g}: {len(made)} clip(s) made', flush=True)
        print('[clipsall] done', flush=True)
        return 0
    if len(argv) < 3 or argv[1] not in ('list', 'render', 'drop'):
        print(__doc__); return 0 if len(argv) > 1 and argv[1] in ('-h', '--help') else 2
    sys.path.insert(0, HERE)
    import sentinel_cli
    gd = sentinel_cli.GD(argv[2])
    if argv[1] == 'list':
        for c in list_clips(gd):
            print(f'{c["file"]}  {c["bytes"] // 1024} KB' + ('  LOCKED' if c['locked'] else ''))
        return 0
    if argv[1] == 'drop':
        print(f'{drop_autos(gd)} waiting instant replay part(s) forgotten')
        return 0
    j = json.load(open(os.path.join(gd, 'launch.json'), encoding='utf-8'))
    render_requests(argv[2], gd, j, sentinel_cli.launch_env(argv[2]), when='now')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
