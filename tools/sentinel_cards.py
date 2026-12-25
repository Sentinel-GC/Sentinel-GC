#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""






















import glob
import hashlib
import json
import os
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import cardtool as ct

KEEP = 20


def _gdir(games_dir, game):
    ""
    try:
        import libpaths
        return libpaths.game_dir(game, games_dir)
    except ImportError:
        return os.path.join(games_dir, game)


def card_path(games_dir, game):
    ""
    try:
        import safefile
        e = safefile.read_json(os.path.join(_gdir(games_dir, game), 'env.json'))
        if isinstance(e, dict) and e.get('MEMCARD_A'):
            return e['MEMCARD_A']
    except (OSError, ValueError):
        pass
    return os.path.join(_gdir(games_dir, game), 'MemoryCardA.raw')


def backup_dir(prog, game):
    return os.path.join(prog, 'Save backups', game)


def drop_dir(prog):
    return os.path.join(prog, 'Saves drop here')


def backups(prog, game):
    ""

    fs = glob.glob(os.path.join(backup_dir(prog, game), '*.raw'))
    return sorted(fs, key=lambda f: (os.stat(f).st_mtime_ns, f))


def info(games_dir, prog, game):
    p = card_path(games_dir, game)
    out = {'game': game, 'card': p, 'exists': os.path.exists(p), 'saves': [], 'free': None, 'problem': '', 'backups': [],
           'drop': []}
    if out['exists']:
        m = open(p, 'rb').read()
        bad = ct.check_format(m)
        if bad:
            out['problem'] = '; '.join(bad)
        else:
            out['free'] = ct.free_blocks(m)
            for e in ct.entries(m):
                title, desc = ct.comment(m, e)
                out['saves'].append({'n': e['n'], 'code': e['game'] + e['maker'], 'file': e['name'], 'blocks': e['blocks'],
                                     'date': e['date'], 'title': title, 'desc': desc})
    for f in reversed(backups(prog, game)):
        out['backups'].append({'file': os.path.basename(f), 'size': os.path.getsize(f),
                               'when': time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(f)))})
    for f in sorted(glob.glob(os.path.join(drop_dir(prog), '*.gci'))):
        try:
            h = open(f, 'rb').read(64)
            out['drop'].append({'file': os.path.basename(f), 'code': h[0:6].decode('latin-1'),
                                'name': h[8:40].split(b'\0')[0].decode('latin-1'), 'mine': h[0:4].decode('latin-1') == game_code(games_dir, game)[:4]})
        except OSError:
            pass
    return out


def game_code(games_dir, game):
    try:
        return json.load(open(os.path.join(_gdir(games_dir, game), 'game.json'), encoding='utf-8')).get('id', '')
    except (OSError, ValueError):
        return ''


def backup(games_dir, prog, game, reason='manual', only_if_changed=False):
    ""
    p = card_path(games_dir, game)
    if not os.path.exists(p):
        return ''
    bd = backup_dir(prog, game)
    os.makedirs(bd, exist_ok=True)
    data = open(p, 'rb').read()
    h = hashlib.sha1(data).hexdigest()
    last = backups(prog, game)
    if only_if_changed and last and hashlib.sha1(open(last[-1], 'rb').read()).hexdigest() == h:
        return ''
    name = time.strftime('%Y%m%d_%H%M%S') + f'_{reason}.raw'
    n = 1
    while os.path.exists(os.path.join(bd, name)):
        name = time.strftime('%Y%m%d_%H%M%S') + f'_{reason}_{n}.raw'; n += 1
    open(os.path.join(bd, name), 'wb').write(data)
    for old in backups(prog, game)[:-KEEP]:
        os.remove(old)
    return name


def _write(p, m):
    bad = ct.check_format(bytes(m))
    if bad:
        raise ValueError('the changed card would not be valid (' + '; '.join(bad) + ') - nothing was written')
    tmp = p + '.new'
    open(tmp, 'wb').write(bytes(m))
    os.replace(tmp, p)


def _valid(p):
    if not os.path.exists(p):
        raise ValueError('this game has no memory card yet - play it once (it creates the card)')
    m = open(p, 'rb').read()
    bad = ct.check_format(m)
    if bad:
        raise ValueError('the card has a problem (' + '; '.join(bad) + ') - restore a backup or start a fresh card first')
    return m


def restore(games_dir, prog, game, file):
    src = os.path.join(backup_dir(prog, game), os.path.basename(file))
    if not os.path.exists(src):
        raise ValueError('no such backup')
    m = open(src, 'rb').read()
    bad = ct.check_format(m)
    if bad:
        raise ValueError('that backup is not a valid card: ' + '; '.join(bad))
    backup(games_dir, prog, game, 'before-restore')
    _write(card_path(games_dir, game), m)
    return os.path.basename(file)


def fresh(games_dir, prog, game):
    ""
    p = card_path(games_dir, game)
    keep = backup(games_dir, prog, game, 'before-fresh') if os.path.exists(p) else ''
    _write(p, ct.formatted(int((time.time() - 946684800) * 40500000)))
    return keep


def export(games_dir, prog, game, n):
    m = _valid(card_path(games_dir, game))
    e = next((x for x in ct.entries(m) if x['n'] == n), None)
    if not e:
        raise ValueError('no such save')
    out = os.path.join(backup_dir(prog, game), 'exported')
    os.makedirs(out, exist_ok=True)
    safe = ''.join(ch if ch.isalnum() or ch in ' -_.' else '_' for ch in e['name']).strip() or 'save'
    f = os.path.join(out, f'{e["game"]}{e["maker"]}-{safe}.gci')
    open(f, 'wb').write(bytes(e['raw']) + ct.file_data(m, e))
    return f


def delete(games_dir, prog, game, n):
    p = card_path(games_dir, game)
    m = bytearray(_valid(p))
    backup(games_dir, prog, game, 'before-delete')
    e = ct.delete(m, n)
    _write(p, m)
    return e['name']


def import_drop(games_dir, prog, game, file):
    src = os.path.join(drop_dir(prog), os.path.basename(file))
    if not os.path.exists(src):
        raise ValueError('no such file in the drop folder')
    p = card_path(games_dir, game)
    m = bytearray(_valid(p))
    backup(games_dir, prog, game, 'before-import')
    slot = ct.import_gci(m, open(src, 'rb').read())
    _write(p, m)
    return slot


REGIONS = {'E': 'USA', 'P': 'EUR', 'J': 'JAP'}


def dolphin_settings(prog):
    try:
        return json.load(open(os.path.join(prog, 'Save backups', 'dolphin.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def set_dolphin_folder(prog, folder):
    folder = (folder or '').strip().strip('"')
    if folder and not os.path.isdir(folder):
        raise ValueError(f'no such folder: {folder}')
    os.makedirs(os.path.join(prog, 'Save backups'), exist_ok=True)
    d = dolphin_settings(prog); d['folder'] = folder
    json.dump(d, open(os.path.join(prog, 'Save backups', 'dolphin.json'), 'w', encoding='utf-8'), indent=1)
    return folder or 'automatic'


def dolphin_users(prog):
    ""
    env = os.environ.get('SENTINEL_DOLPHIN_DIRS')
    if env is not None:
        cands = [x for x in env.split(os.pathsep) if x]
    else:
        cands = []
        pick = dolphin_settings(prog).get('folder')
        if pick:
            cands += [pick, os.path.join(pick, 'User')]
        for base in (os.environ.get('APPDATA'), os.path.join(os.path.expanduser('~'), 'Documents'),
                     os.path.join(os.path.expanduser('~'), '.local', 'share'), os.path.expanduser('~')):
            if base:
                cands += [os.path.join(base, 'Dolphin Emulator'), os.path.join(base, 'dolphin-emu')]
    out = []
    for c in cands:
        c = os.path.abspath(c)
        if os.path.isdir(os.path.join(c, 'GC')) or os.path.exists(os.path.join(c, 'Config', 'Dolphin.ini')):
            if c not in out:
                out.append(c)
    return out


def _ini(user):
    ""
    out, sec = {}, ''
    try:
        for line in open(os.path.join(user, 'Config', 'Dolphin.ini'), encoding='utf-8', errors='replace'):
            line = line.strip()
            if line.startswith('['):
                sec = line.strip('[]')
            elif sec == 'Core' and '=' in line:
                k, v = line.split('=', 1); out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def dolphin_sources(prog, region):
    ""
    out = []
    for user in dolphin_users(prog):
        ini = _ini(user)
        for slot in 'AB':
            g = ini.get(f'GCIFolder{slot}Path') or os.path.join(user, 'GC', region, f'Card {slot}')
            if os.path.isdir(g):
                out.append({'kind': 'gci', 'path': g, 'slot': slot, 'user': user})
            r = ini.get(f'Memcard{slot}Path') or os.path.join(user, 'GC', f'MemoryCard{slot}.{region}.raw')
            if r and not r.lower().endswith('.raw'):
                r = r + f'.{region}.raw'
            if os.path.isfile(r) and not any(x['path'] == r for x in out):
                out.append({'kind': 'raw', 'path': r, 'slot': slot, 'user': user})
    return out


def _raw_ok(m):
    ""
    return len(m) >= 5 * ct.BLOCK and ct.live(m, 1) is not None and ct.live(m, 3) is not None


def _gci_name(e):
    safe = ''.join(ch if ch.isalnum() or ch in ' -_.' else '_' for ch in e['name']).strip() or 'save'
    return f'{e["game"]}{e["maker"]}-{safe}.gci'


def dolphin_saves(games_dir, prog, game):
    ""
    code = game_code(games_dir, game)
    region = REGIONS.get(code[3:4], 'USA')
    mine = {}
    try:
        m = open(card_path(games_dir, game), 'rb').read()
        if not ct.check_format(m):
            mine = {(e['game'] + e['maker'], e['name']): e for e in ct.entries(m)}
    except OSError:
        pass
    out = {'region': region, 'code': code, 'sources': [], 'users': dolphin_users(prog),
           'folder': dolphin_settings(prog).get('folder', '')}
    for i, src in enumerate(dolphin_sources(prog, region)):
        src = dict(src, id=i, saves=[], problem='')
        if src['kind'] == 'gci':
            for f in sorted(glob.glob(os.path.join(src['path'], '*.gci'))):
                try:
                    h = open(f, 'rb').read(64)
                except OSError:
                    continue
                if len(h) < 64 or h[0:4].decode('latin-1') != code[:4]:
                    continue
                nm = h[8:40].split(b'\0')[0].decode('latin-1')
                src['saves'].append({'id': os.path.basename(f), 'code': h[0:6].decode('latin-1'), 'file': nm,
                                     'blocks': (os.path.getsize(f) - 64) // ct.BLOCK,
                                     'on_card': (h[0:6].decode('latin-1'), nm) in mine})
        else:
            try:
                m = open(src['path'], 'rb').read()
            except OSError as e:
                src['problem'] = str(e); out['sources'].append(src); continue
            if not _raw_ok(m):
                src['problem'] = 'Dolphin\'s card is damaged or not formatted'
            else:
                src['writable'] = len(m) == 2 << 20
                for e in ct.entries(m):
                    if e['game'] != code[:4]:
                        continue
                    title, desc = ct.comment(m, e)
                    src['saves'].append({'id': e['n'], 'code': e['game'] + e['maker'], 'file': e['name'],
                                         'blocks': e['blocks'], 'title': title, 'on_card': (e['game'] + e['maker'], e['name']) in mine})
        out['sources'].append(src)
    return out


def _source(games_dir, prog, game, sid):
    d = dolphin_saves(games_dir, prog, game)
    s = next((x for x in d['sources'] if x['id'] == sid), None)
    if not s:
        raise ValueError('that Dolphin card is not there any more - press Refresh')
    return s


def _dolphin_backup(prog, game, path):
    bd = os.path.join(backup_dir(prog, game), 'dolphin')
    os.makedirs(bd, exist_ok=True)
    dst = os.path.join(bd, time.strftime('%Y%m%d_%H%M%S_') + os.path.basename(path))
    open(dst, 'wb').write(open(path, 'rb').read())
    return dst


def dolphin_import(games_dir, prog, game, sid, save, replace=False):
    ""
    s = _source(games_dir, prog, game, sid)
    if s['kind'] == 'gci':
        f = os.path.join(s['path'], os.path.basename(str(save)))
        if not os.path.isfile(f):
            raise ValueError('no such save in Dolphin\'s folder')
        gci = open(f, 'rb').read()
    else:
        m = open(s['path'], 'rb').read()
        e = next((x for x in ct.entries(m) if x['n'] == int(save)), None)
        if not e:
            raise ValueError('no such save on Dolphin\'s card')
        gci = bytes(e['raw']) + ct.file_data(m, e)
    code = game_code(games_dir, game)
    if gci[0:4].decode('latin-1') != code[:4]:
        raise ValueError(f'that save belongs to another game ({gci[0:6].decode("latin-1")})')
    p = card_path(games_dir, game)
    m = bytearray(_valid(p))
    name = gci[8:40].split(b'\0')[0]
    old = next((e for e in ct.entries(m) if e['raw'][0:6] == gci[0:6] and e['raw'][8:40].split(b'\0')[0] == name), None)
    if old and not replace:
        raise ValueError(f'this game\'s card already has "{old["name"]}" - choose Replace to swap it for Dolphin\'s')
    backup(games_dir, prog, game, 'before-dolphin-import')
    if old:
        ct.delete(m, old['n'])
    slot = ct.import_gci(m, gci)
    _write(p, m)
    return slot


def dolphin_export(games_dir, prog, game, n, sid, replace=False):
    ""

    m = _valid(card_path(games_dir, game))
    e = next((x for x in ct.entries(m) if x['n'] == n), None)
    if not e:
        raise ValueError('no such save')
    gci = bytes(e['raw']) + ct.file_data(m, e)
    s = _source(games_dir, prog, game, sid)
    if s['kind'] == 'gci':
        def head(f):
            with open(f, 'rb') as fh:
                h = fh.read(64)
            return h[0:6], h[8:40].split(b'\0')[0]
        same = [f for f in glob.glob(os.path.join(s['path'], '*.gci')) if head(f) == (gci[0:6], gci[8:40].split(b'\0')[0])]
        if same and not replace:
            raise ValueError(f'Dolphin already has "{e["name"]}" - choose Replace to swap it for this one')
        for f in same:
            _dolphin_backup(prog, game, f); os.remove(f)
        dst = os.path.join(s['path'], _gci_name(e))
        open(dst + '.new', 'wb').write(gci)
        os.replace(dst + '.new', dst)
        return os.path.basename(dst)
    d = bytearray(open(s['path'], 'rb').read())
    if len(d) != 2 << 20:
        raise ValueError(f'Dolphin\'s card is {len(d) // ct.BLOCK - 5} blocks; only the 251-block size can be written here - '
                         'switch Dolphin\'s slot to a GCI Folder, or use Export and Dolphin\'s Memory Card Manager')
    if not _raw_ok(d):
        raise ValueError('Dolphin\'s card is damaged or not formatted')
    old = next((x for x in ct.entries(d) if x['raw'][0:6] == gci[0:6] and x['raw'][8:40].split(b'\0')[0] == gci[8:40].split(b'\0')[0]), None)
    if old and not replace:
        raise ValueError(f'Dolphin already has "{e["name"]}" - choose Replace to swap it for this one')
    _dolphin_backup(prog, game, s['path'])
    if old:
        ct.delete(d, old['n'])
    ct.import_gci(d, gci)
    if ct.live(d, 1) is None or ct.live(d, 3) is None:
        raise ValueError('the changed Dolphin card would not be valid - nothing was written')
    open(s['path'] + '.new', 'wb').write(bytes(d))
    os.replace(s['path'] + '.new', s['path'])
    return os.path.basename(s['path'])


def main():
    a = sys.argv[1:]
    if len(a) < 3 or a[0] != 'list':
        print(__doc__); return 2 if not a or a[0] not in ('-h', '--help') else 0
    import clierr
    clierr.need(a[1])
    i = info(os.path.join(a[1], 'engine', 'games'), a[1], a[2])
    print(json.dumps(i, indent=1))
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
