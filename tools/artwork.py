#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --force --ids --lang env: -"""























import http.client
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import zipfile
import xml.etree.ElementTree as ET

UA = 'SentinelGC/1.0 (GameCube recompiler front end; https://www.gametdb.com credited)'
GAMETDB_DB = 'https://www.gametdb.com/wiitdb.zip?LANG={lang}'
GAMETDB_ART = 'https://art.gametdb.com/wii/{type}/{region}/{id}.png'


LT64_TREE = 'https://api.github.com/repos/libretro-thumbnails/Nintendo_-_Nintendo_64/git/trees/master?recursive=1'
LT64_RAW = 'https://raw.githubusercontent.com/libretro-thumbnails/Nintendo_-_Nintendo_64/master/{dir}/{name}'
N64_REGIONS = {'E': ['USA'], 'P': ['Europe'], 'J': ['Japan'], 'D': ['Germany', 'Europe'], 'F': ['France', 'Europe'], 'U': ['Australia', 'Europe']}
LT_TREE = 'https://api.github.com/repos/libretro-thumbnails/Nintendo_-_GameCube/git/trees/master?recursive=1'
LT_RAW = 'https://raw.githubusercontent.com/libretro-thumbnails/Nintendo_-_GameCube/master/{dir}/{name}'
DB_DAYS = 30
DB_SCHEMA = 2
PAUSE = 0.35

REGIONS = {'E': (['US'], ['USA']), 'P': (['EN', 'FR', 'DE', 'ES', 'IT', 'NL'], ['Europe', 'UK']), 'J': (['JA'], ['Japan']),
           'D': (['DE', 'EN'], ['Germany', 'Europe']), 'F': (['FR', 'EN'], ['France', 'Europe']),
           'S': (['ES', 'EN'], ['Spain', 'Europe']), 'I': (['IT', 'EN'], ['Italy', 'Europe']), 'K': (['KO', 'US'], ['Korea', 'USA']),
           'U': (['EN'], ['Australia', 'Europe']), 'X': (['EN'], ['Europe']), 'Y': (['EN'], ['Europe'])}


def regions(gid):
    return REGIONS.get((gid or '????')[3:4].upper(), (['US', 'EN'], ['USA', 'Europe']))



def norm(s):
    ""
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\([^)]*\)|\[[^]]*\]', ' ', s)
    s = s.replace('&', ' and ').replace('_', ' ')
    m = re.match(r'^(.*), (the|a|an)\b(.*)$', s.strip())
    if m:
        s = f'{m.group(2)} {m.group(1)}{m.group(3)}'
    s = re.sub(r'[^a-z0-9]+', ' ', s)
    return ' '.join(w for w in s.split() if w not in ('the', 'a', 'an'))


ROMAN = {'ii': '2', 'iii': '3', 'iv': '4', 'v': '5', 'vi': '6', 'vii': '7', 'viii': '8', 'ix': '9', 'x': '10'}


def compact(s):
    ""
    return ''.join(ROMAN.get(w, w) for w in norm(s).split())


def match(title, gid, names):
    ""


    for test in (lambda b: norm(b) == norm(title), lambda b: compact(b) == compact(title),
                 lambda b: len(norm(b).split()) >= 2 and set(map(lambda w: ROMAN.get(w, w), norm(b).split()))
                 <= set(map(lambda w: ROMAN.get(w, w), norm(title).split()))):
        r = _best(title, gid, names, test)
        if r:
            return r
    return None


def _best(title, gid, names, test):
    if not norm(title):
        return None
    _, prefer = regions(gid)
    best, bscore = None, 0
    for n in names:
        base = n[:-4] if n.lower().endswith('.png') else n
        if not test(base):
            continue
        tags = re.findall(r'\(([^)]*)\)', base)
        bad = any(t in ('Debug', 'Beta', 'Proto', 'Demo', 'Kiosk', 'Bonus Disc', 'Unl', 'Sample') or t.startswith(('Beta', 'Proto', 'Rev'))
                  for t in tags)
        score = 10 + (0 if bad else 20)
        for i, r in enumerate(prefer):
            if any(r in t for t in tags):
                score += 10 - i
        score -= len(tags)
        if score > bscore:
            best, bscore = n, score
    return best


def nice_name(fname):
    ""


    b = fname[:-4] if fname.lower().endswith('.png') else fname
    b = re.sub(r'\s*\([^)]*\)', '', b).strip()
    parts = [x.strip() for x in b.split(' - ')]
    parts = [re.sub(r'^(.*), (The|A|An)$', r'\2 \1', x) for x in parts]
    return ': '.join(x for x in parts if x)


def lt_name(title):
    ""
    return re.sub(r'[&*/:`<>?\\|"]', '_', title)



def http_get(url, timeout=25):
    ""
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in (403, 404, 410):
            return None
        raise


FETCH = http_get
_last = [0.0]


def get(url):
    wait = PAUSE - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)


    for left in (2, 1, 0):
        try:
            return FETCH(url)
        except http.client.HTTPException as e:
            if not left:
                raise OSError(f'the transfer was cut off ({type(e).__name__})') from None
            time.sleep(PAUSE)
        finally:
            _last[0] = time.time()


def is_image(b):
    return bool(b) and (b[:8] == b'\x89PNG\r\n\x1a\n' or b[:3] == b'\xff\xd8\xff')


def img_size(b):
    ""
    import struct
    if not b:
        return 0, 0
    if b[:8] == b'\x89PNG\r\n\x1a\n' and len(b) >= 24 and b[12:16] == b'IHDR':
        return struct.unpack('>II', b[16:24])
    if b[:3] == b'\xff\xd8\xff':
        i = 2
        while i + 9 < len(b):
            if b[i] != 0xFF:
                i += 1; continue
            m = b[i + 1]
            if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                i += 2; continue
            seg = struct.unpack('>H', b[i + 2:i + 4])[0]
            if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack('>HH', b[i + 5:i + 9])
                return w, h
            i += 2 + seg
    return 0, 0






HQ_TYPES = {'cover': 'coverHQ', 'coverfull': 'coverfullHQ'}



def parse_gametdb(xml_bytes, lang='EN'):
    ""
    out = {}
    for _, el in ET.iterparse(io.BytesIO(xml_bytes), events=('end',)):
        if el.tag != 'game':
            continue
        gid = (el.findtext('id') or '').strip()
        typ = (el.findtext('type') or '').strip()

        if gid and (typ.lower() == 'gamecube' or (not typ and gid[0] in 'GD')):
            loc = {l.get('lang'): l for l in el.findall('locale')}
            L = loc.get(lang) or loc.get('EN') or (next(iter(loc.values())) if loc else None)
            d = el.find('date')
            year = d.get('year') if d is not None else ''
            inp = el.find('input')
            genres = [g.strip() for g in (el.findtext('genre') or '').split(',') if g.strip()]
            rat = el.find('rating')
            ctl = sorted({c.get('type', '') for c in (inp.findall('control') if inp is not None else []) if c.get('type')})
            date = '-'.join(x for x in ((d.get('year') or ''), (d.get('month') or '').zfill(2) if d is not None and d.get('month') else '',
                                        (d.get('day') or '').zfill(2) if d is not None and d.get('day') else '') if x) if d is not None else ''
            extra = {'date': date, 'rating': f"{rat.get('type', '')} {rat.get('value', '')}".strip() if rat is not None else '',
                     'region': (el.findtext('region') or '').strip(), 'languages': (el.findtext('languages') or '').strip(),
                     'controls': ctl}
            out[gid] = {**extra, 'title': (L.findtext('title') if L is not None else '') or el.get('name', ''),
                        'synopsis': ' '.join(((L.findtext('synopsis') if L is not None else '') or '').split()),
                        'developer': (el.findtext('developer') or '').strip(), 'publisher': (el.findtext('publisher') or '').strip(),
                        'year': year or '', 'genres': genres, 'players': int(inp.get('players') or 0) if inp is not None and (inp.get('players') or '').isdigit() else 0}
        el.clear()
    return out


def load_db(art, lang, force=False, log=print):
    p = os.path.join(art, f'gametdb_{lang}.json')
    if os.path.exists(p) and not force and time.time() - os.path.getmtime(p) < DB_DAYS * 86400:
        try:
            db = json.load(open(p, encoding='utf-8'))
            if db.get('_schema', 1) >= DB_SCHEMA:
                return db
        except ValueError:
            pass
    log(f'[artwork] downloading the GameTDB database ({lang})...')
    try:
        z = get(GAMETDB_DB.format(lang=lang))
        if not z:
            raise OSError('not found')
        with zipfile.ZipFile(io.BytesIO(z)) as zf:
            name = next(n for n in zf.namelist() if n.lower().endswith('.xml'))
            db = parse_gametdb(zf.read(name), lang)
        db['_schema'] = DB_SCHEMA
        json.dump(db, open(p, 'w', encoding='utf-8'))
        log(f'[artwork] GameTDB: {len(db)} GameCube games')
        return db
    except (OSError, zipfile.BadZipFile, StopIteration, ET.ParseError) as e:
        log(f'[artwork] GameTDB database not available ({e}) - titles from the discs, no descriptions')
        try:
            return json.load(open(p, encoding='utf-8'))
        except (OSError, ValueError):
            return {}


def load_lt_names(art, force=False, log=print):
    ""
    p = os.path.join(art, 'libretro_gc.json')
    if os.path.exists(p) and not force and time.time() - os.path.getmtime(p) < DB_DAYS * 86400:
        try:
            return json.load(open(p, encoding='utf-8'))
        except ValueError:
            pass
    try:
        b = get(LT_TREE)
        tree = json.loads(b or b'{}').get('tree', [])
        out = {}
        for t in tree:
            path = t.get('path', '')
            if '/' in path and path.lower().endswith('.png'):
                d, n = path.split('/', 1)
                out.setdefault(d, []).append(n)
        if out:
            json.dump(out, open(p, 'w', encoding='utf-8'))
            log(f'[artwork] RetroArch thumbnails: {sum(len(v) for v in out.values())} pictures listed')
        return out
    except (OSError, ValueError) as e:
        log(f'[artwork] RetroArch thumbnail list not available ({e}) - trying names directly')
        try:
            return json.load(open(p, encoding='utf-8'))
        except (OSError, ValueError):
            return {}


def load_lt64_names(art, force=False, log=print):
    ""
    p = os.path.join(art, 'libretro_n64.json')
    if os.path.exists(p) and not force and time.time() - os.path.getmtime(p) < DB_DAYS * 86400:
        try:
            return json.load(open(p, encoding='utf-8'))
        except ValueError:
            pass
    try:
        tree = json.loads(get(LT64_TREE) or b'{}').get('tree', [])
        out = {}
        for t in tree:
            path = t.get('path', '')
            if '/' in path and path.lower().endswith('.png'):
                dd, n = path.split('/', 1)
                out.setdefault(dd, []).append(n)
        if out:
            json.dump(out, open(p, 'w', encoding='utf-8'))
            log(f'[artwork] RetroArch N64 thumbnails: {sum(len(v) for v in out.values())} pictures listed')
        return out
    except (OSError, ValueError) as e:
        log(f'[artwork] RetroArch N64 thumbnail list not available ({e}) - trying names directly')
        return {}


def fetch_n64(art, gid, title, lt, force=False, log=print):
    ""

    d = os.path.join(art, gid)
    os.makedirs(d, exist_ok=True)
    try:
        meta = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))
        meta = meta if isinstance(meta, dict) else {}
    except (OSError, ValueError):
        meta = {}
    meta.setdefault('title', title or gid)
    prefer = N64_REGIONS.get(gid[6:7], ['USA', 'Europe'])
    fake = 'XXX' + {'USA': 'E', 'Europe': 'P', 'Japan': 'J'}.get(prefer[0], 'E') + 'XX'
    got = []
    for folder, out in (('Named_Boxarts', 'cover.png'), ('Named_Snaps', 'background.png'), ('Named_Titles', 'title.png'),
                        ('Named_Logos', 'logo.png'), ('Named_Cartridges', 'cart.png')):
        if not force and os.path.exists(os.path.join(d, out)):
            continue
        names = lt.get(folder) or []
        if folder == 'Named_Cartridges' and not names:
            continue
        cand = [c for c in ([match(title, fake, names)] if names else [f'{lt_name(title)} ({r}).png' for r in prefer]) if c]
        for c in cand[:3]:
            data = get(LT64_RAW.format(dir=folder, name=urllib.parse.quote(c)))
            if data and not is_image(data) and len(data) < 300 and data.strip().lower().endswith(b'.png'):
                data = get(LT64_RAW.format(dir=folder, name=urllib.parse.quote(data.strip().decode('utf-8', 'replace'))))
            if is_image(data):
                open(os.path.join(d, out), 'wb').write(data); got.append(out)
                if out == 'cover.png':
                    meta['lt_title'] = nice_name(c)
                break
    if not os.path.exists(os.path.join(d, 'background.png')) and os.path.exists(os.path.join(d, 'title.png')):
        open(os.path.join(d, 'background.png'), 'wb').write(open(os.path.join(d, 'title.png'), 'rb').read())
    meta['sources'] = ['RetroArch thumbnails']
    meta['platform'] = 'Nintendo 64'
    meta['fetched'] = time.strftime('%Y-%m-%d %H:%M')
    json.dump(meta, open(os.path.join(d, 'meta.json'), 'w', encoding='utf-8'), indent=1)
    log(f'[artwork] {gid} {title}: ' + (', '.join(got) if got else 'nothing new'))
    return got



def fetch_game(art, gid, disc_title, db, lt, force=False, log=print):
    d = os.path.join(art, gid)
    os.makedirs(d, exist_ok=True)
    try:
        old = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))
        old = old if isinstance(old, dict) else {}
    except (OSError, ValueError):
        old = {}
    meta = {**old, **(db.get(gid) or {})}
    title = meta.get('title') or disc_title or gid
    meta.setdefault('title', title)
    src = set(meta.pop('sources', []) or [])
    if db.get(gid):
        src.add('GameTDB')
    got = []

    def save(name, data, source):
        if is_image(data):
            open(os.path.join(d, name), 'wb').write(data)
            src.add(source); got.append(name)
            return True
        return False

    def have(name):
        return not force and os.path.exists(os.path.join(d, name))

    _, prefer = regions(gid)
    bx = [m for m in (match(t, gid, lt.get('Named_Boxarts') or []) for t in (title, disc_title) if t) if m]
    if bx:
        meta['lt_title'] = nice_name(bx[0])
    for folder, out in (('Named_Boxarts', 'cover.png'), ('Named_Snaps', 'background.png'), ('Named_Titles', 'title.png'),
                        ('Named_Logos', 'logo.png')):
        if have(out) or (out == 'logo.png' and meta.get('logo') == 'none' and not force):
            continue
        names = lt.get(folder) or []
        cand = [match(t, gid, names) for t in (title, disc_title) if t] if names else []
        cand = [c for c in cand if c]
        if not names:
            cand = [f'{lt_name(title)} ({r}).png' for r in prefer]
        for c in cand[:3]:
            data = get(LT_RAW.format(dir=folder, name=urllib.parse.quote(c)))
            if data and not is_image(data) and len(data) < 300 and data.strip().lower().endswith(b'.png'):
                data = get(LT_RAW.format(dir=folder, name=urllib.parse.quote(data.strip().decode('utf-8', 'replace'))))
            if save(out, data, 'RetroArch thumbnails'):
                break
        if out == 'logo.png':
            meta['logo'] = 'yes' if os.path.exists(os.path.join(d, out)) else 'none'
    tdb_regions, _ = regions(gid)
    hq = {} if force else dict(meta.get('hq') or {})
    for typ, out in (('cover', 'cover.png'), ('disc', 'disc.png'), ('cover3D', 'cover3d.png'), ('coverfull', 'coverfull.png')):
        if typ in HQ_TYPES and out not in hq:
            p = os.path.join(d, out)
            cur = open(p, 'rb').read() if os.path.exists(p) else b''
            cw, ch = img_size(cur)
            hq[out] = 'none'
            for r in tdb_regions:
                b = get(GAMETDB_ART.format(type=HQ_TYPES[typ], region=r, id=gid))
                if not is_image(b):
                    continue
                hq[out] = 'yes'
                w, h = img_size(b)
                if not cur or w * h > cw * ch:
                    bak = os.path.join(d, out[:-4] + '.before_hq.png')
                    if cur and not os.path.exists(bak):
                        open(bak, 'wb').write(cur)
                    save(out, b, 'GameTDB')
                break
        if have(out):
            continue
        for r in tdb_regions:
            if save(out, get(GAMETDB_ART.format(type=typ, region=r, id=gid)), 'GameTDB'):
                break
    meta['hq'] = hq
    if not os.path.exists(os.path.join(d, 'background.png')) and os.path.exists(os.path.join(d, 'title.png')):
        open(os.path.join(d, 'background.png'), 'wb').write(open(os.path.join(d, 'title.png'), 'rb').read())
    meta['sources'] = sorted(src)
    meta['fetched'] = time.strftime('%Y-%m-%d %H:%M')
    json.dump(meta, open(os.path.join(d, 'meta.json'), 'w', encoding='utf-8'), indent=1)
    log(f'[artwork] {gid} {title}: ' + (', '.join(got) if got else 'nothing new') + (' + description' if meta.get('synopsis') else ''))
    return got


def restore(art, ids=None):
    ""
    n = 0
    for gid in sorted(os.listdir(art)) if os.path.isdir(art) else []:
        d = os.path.join(art, gid)
        if not os.path.isdir(d) or (ids and gid not in ids):
            continue
        mp = os.path.join(d, 'meta.json')
        try:
            meta = json.load(open(mp, encoding='utf-8'))
        except (OSError, ValueError):
            meta = {}
        for f in os.listdir(d):
            if f.endswith('.before_hq.png'):
                out = f[:-len('.before_hq.png')] + '.png'
                os.replace(os.path.join(d, f), os.path.join(d, out))
                meta.setdefault('hq', {})[out] = 'restored'; n += 1
        if meta:
            json.dump(meta, open(mp, 'w', encoding='utf-8'), indent=1)
    return n


def status(art):
    rows = []
    for gid in sorted(os.listdir(art)) if os.path.isdir(art) else []:
        d = os.path.join(art, gid)
        if os.path.isdir(d):
            have = [n for n in ('cover.png', 'background.png', 'disc.png') if os.path.exists(os.path.join(d, n))]
            try:
                m = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))
            except (OSError, ValueError):
                m = {}
            rows.append(f'{gid}  {m.get("title", "?")[:40]:40s} {" ".join(have) or "-"}{"  +description" if m.get("synopsis") else ""}')
    return rows


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'match' and len(a) >= 4:
        import clierr
        clierr.need(a[3])
        print(match(a[1], a[2], [l.strip() for l in open(a[3], encoding='utf-8') if l.strip()]) or '(no match)')
        return 0
    if a[0] not in ('fetch', 'status', 'restore') or len(a) < 2:
        print(__doc__); return 2
    import clierr
    clierr.need(a[1])
    art = os.path.join(a[1], 'cache', 'art')
    os.makedirs(art, exist_ok=True)
    if a[0] == 'status':
        print('\n'.join(status(art)) or 'no artwork yet')
        return 0
    if a[0] == 'restore':
        want = {x.partition(':')[0] for x in a[a.index('--ids') + 1].split(',')} if '--ids' in a else None
        n = restore(art, want)
        print(f'[artwork] restored {n} picture(s) from before the HQ upgrade')
        return 0
    lang = a[a.index('--lang') + 1] if '--lang' in a else 'EN'
    force = '--force' in a
    ids = []
    if '--ids' in a:
        for x in a[a.index('--ids') + 1].split(','):
            gid, _, t = x.partition(':')
            if re.match(r'^[A-Z0-9]{6}$', gid.strip()) or re.match(r'^N64[A-Z0-9]{4}$', gid.strip()):
                ids.append((gid.strip(), urllib.parse.unquote(t)))
    if not ids:
        print('artwork: no disc IDs given (--ids)'); return 2
    gc = [x for x in ids if not re.match(r'^N64[A-Z0-9]{4}$', x[0])]
    db = load_db(art, lang, force) if gc else {}
    lt = load_lt_names(art, force) if gc else {}
    lt64 = load_lt64_names(art, force) if len(gc) < len(ids) else {}
    n = 0
    for i, (gid, t) in enumerate(ids):
        print(f'[artwork] {i + 1}/{len(ids)}', flush=True)
        try:
            if re.match(r'^N64[A-Z0-9]{4}$', gid):
                n += bool(fetch_n64(art, gid, t, lt64, force))
                continue
            n += bool(fetch_game(art, gid, t, db, lt, force))
        except OSError as e:
            print(f'[artwork] {gid}: network trouble ({e}) - try again later', flush=True)
    print(f'[artwork] done: new pictures for {n} of {len(ids)} games. Data from GameTDB (gametdb.com) and libretro-thumbnails.')
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
