#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --force --kinds env: -"""

































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import collections, hashlib, json, os, re, struct, sys, tempfile, time, traceback
import libpaths

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
GAMES = os.environ.get('SENTINEL_GAMES') or os.path.join(ROOT, 'games')
PROG = os.environ.get('SENTINEL_PROGRAM') or os.path.dirname(ROOT)
KINDS = ('textures', 'soundtrack', 'movies', 'models', 'moves', 'sfx', 'layers')
SOURCES = {'textures': ['texlearn.py', 'hdtexconv.c', 'hdauto.py'], 'soundtrack': ['menumusic.py', 'discmusic.py', 'eamusic.py', 'dtkmusic.py'],
           'movies': ['discmovies.py', 'discovery.py'], 'models': ['discmodel.py', 'j3dmodel.py', 'haldat.py', 'gmamodel.py', 'hunterjam.py', 'eaglmodel.py', 'nfsumodel.py', 'edbmodel.py', 'rlmodel.py', 'nudmodel.py', 'hsfmodel.py', 'pikminmod.py', 'ttydmodel.py', 'sc2model.py', 'discovery.py'],
           'moves': ['halanim.py', 'haldat.py', 'discovery.py'], 'sfx': ['melsnd.py', 'jaudiowaves.py', 'discovery.py'],
           'layers': ['jaudiowaves.py', 'musyxscan.py', 'discovery.py']}
GOOD_COVER = 0.8


def gdir(game):
    return libpaths.game_dir(game, GAMES)


def disc_dirs(game):
    ""
    try:
        L = json.load(open(os.path.join(gdir(game), 'launch.json'), encoding='utf-8'))
    except (OSError, ValueError):
        try:
            gj = json.load(open(os.path.join(gdir(game), 'game.json'), encoding='utf-8'))
            f = os.path.join(gj.get('import_dir') or '', 'files')
            return [f] if gj.get('reader_only') and os.path.isdir(f) else []
        except (OSError, ValueError):
            return []
    files = next((a for a in L.get('args', []) if isinstance(a, str) and os.path.isdir(a)
                  and os.path.basename(os.path.normpath(a)).lower() == 'files'), None)
    if not files:
        return []
    out = [files]
    try:
        import gcport
        d2 = gcport.disc2_import(os.path.dirname(os.path.normpath(files)))
        if d2 and os.path.isdir(os.path.join(d2, 'files')):
            out.append(os.path.join(d2, 'files'))
    except Exception:
        pass
    return out


def sig(kind):
    ""
    h = hashlib.sha1(kind.encode())
    for f in SOURCES[kind]:
        try:
            h.update(open(os.path.join(TOOLS, f), 'rb').read())
        except OSError:
            pass
    if kind == 'textures':
        try:
            import texlearn
            for k, v in sorted(texlearn.library().items()):
                h.update(k.encode()); h.update(v.encode('utf-8', 'replace') if isinstance(v, str) else bytes(v))
        except Exception:
            pass
    return h.hexdigest()[:16]


def formats_seen(dirs, top=12):
    ""


    c = collections.defaultdict(lambda: [0, 0]); have = set()
    for d in dirs:
        for dp, dn, fn in os.walk(d):
            for f in fn:
                e = os.path.splitext(f)[1].lower() or '(none)'
                try:
                    sz = os.path.getsize(os.path.join(dp, f))
                except OSError:
                    continue
                k = (os.path.relpath(os.path.join(dp, f), d).replace(os.sep, '/').lower(), sz)
                if k in have:
                    continue
                have.add(k); c[e][0] += 1; c[e][1] += sz
    return {e: [n, round(b / 1048576, 1)] for e, (n, b) in sorted(c.items(), key=lambda x: -x[1][1])[:top]}


MOVIE_EXT = {'.thp', '.mad', '.vid', '.h4m', '.bik', '.mov', '.str', '.mpg', '.mpeg', '.m2v', '.sfd', '.mo', '.mobi', '.mvd', '.vp6', '.avi'}
AUDIO_EXT = {'.adp', '.ast', '.hps', '.adx', '.afs', '.dsp', '.str', '.ssd', '.smf', '.asf', '.sch', '.zsd', '.dtk', '.brstm', '.mus',
             '.bgm', '.sad', '.wav', '.ogg', '.msf', '.sng', '.xa', '.ss2', '.mib'}


def find_movies(game, dirs):
    import discmovies
    movies = []
    for d in dirs:
        try:
            movies += [m for m in discmovies.playlist(d) if (m['file'].lower(), m['frames']) not in {(x['file'].lower(), x['frames']) for x in movies}]
        except Exception as e:
            return {'status': 'failed', 'count': 0, 'reason': f'the movie finder stopped: {e}'}
    seen = {e: v for e, v in formats_seen(dirs, 40).items() if e in MOVIE_EXT}
    unread = {e: v for e, v in seen.items() if e != '.thp'}
    if movies:
        return {'status': 'partial' if unread else 'found', 'count': len(movies), 'formats': seen, 'files': names(movies),
                'reason': f'also on the disc in a format Sentinel cannot read yet: {fmt(unread)}' if unread else ''}
    if unread:
        return {'status': 'none', 'count': 0, 'formats': seen, 'reason': f'movies in a format Sentinel cannot read yet: {fmt(unread)}'}
    return {'status': 'none', 'count': 0, 'formats': seen, 'reason': 'no movie files on this disc'}







MODEL_EXT = {'.bmd': 'J3D models (Nintendo .bmd)', '.bdl': 'J3D models (Nintendo .bdl)', '.dff': 'RenderWare models (.dff)',
             '.hsf': 'Hudson models (.hsf)', '.mdl': 'models (.mdl)', '.nod': 'models (.nod)', '.geo': 'models (.geo)',
             '.bmd3': 'J3D models', '.cmdl': 'Retro models (.cmdl)', '.gma': 'Amusement Vision models (.gma)'}
J3D_MAGIC = (b'J3D2bmd', b'J3D2bdl')
ARC_EXT = ('.arc', '.szs', '.rarc', '.carc')


def yaz0_head(b, need):
    ""

    if b[:4] != b'Yaz0':
        return b[:need]
    out = bytearray(); i = 16; n = min(need, int.from_bytes(b[4:8], 'big'))
    while len(out) < n and i < len(b):
        code = b[i]; i += 1
        for k in range(8):
            if len(out) >= n or i >= len(b):
                break
            if code & (0x80 >> k):
                out.append(b[i]); i += 1
            else:
                b1, b2 = b[i], b[i + 1]; i += 2
                dist = ((b1 & 15) << 8 | b2) + 1
                cnt = b1 >> 4
                if cnt == 0:
                    cnt = b[i] + 0x12; i += 1
                else:
                    cnt += 2
                for _ in range(cnt):
                    out.append(out[-dist])
    return bytes(out)


def arc_names(path):
    ""
    try:
        with open(path, 'rb') as fh:
            raw = fh.read(1 << 20)
    except OSError:
        return []
    h = yaz0_head(raw, 0x40)
    if h[:4] != b'RARC' or len(h) < 0x38:
        return []
    st_size, st_off = int.from_bytes(h[0x30:0x34], 'big'), int.from_bytes(h[0x34:0x38], 'big')
    end = 0x20 + st_off + st_size
    if end > (8 << 20):
        return []
    h = yaz0_head(raw, end)
    return [x.decode('latin-1') for x in h[0x20 + st_off:end].split(b'\0') if x]


def find_models(game, dirs):
    import discmodel
    named, paks = 0, 0
    for d in dirs:
        for pk in discmodel.paks(d):
            k = sum(1 for t, _r in pk.names.values() if t == 'CMDL')
            if k:
                named += k; paks += 1
    seen = {}
    for d in dirs:
        for dp, _dn, fn in os.walk(d):
            for f in fn:
                e = os.path.splitext(f)[1].lower()
                what = MODEL_EXT.get(e)
                if e in ARC_EXT:
                    for nm in arc_names(os.path.join(dp, f)):
                        w2 = MODEL_EXT.get(os.path.splitext(nm)[1].lower())
                        if w2:
                            v = seen.setdefault(w2 + ' in archives', [0, 0.0]); v[0] += 1
                    continue
                if what is None and f == 'data.dat' and os.path.isfile(os.path.join(dp, 'data.dir')):
                    what = "Factor 5 data.dat (Rogue Leader)"
                if what is None and re.fullmatch(r'nud_pack_\d+\.pac', f):
                    what = "Namco NUD packs (Star Fox Assault)"
                if what is None and e == '.dat':
                    try:
                        with open(os.path.join(dp, f), 'rb') as fh:
                            hd = fh.read(32)
                        if len(hd) == 32 and int.from_bytes(hd[:4], 'big') == os.path.getsize(os.path.join(dp, f)):
                            what = 'HAL DAT archives (.dat)'
                    except OSError:
                        pass
                    if what is None:
                        continue
                if what is None and e in ('.viv', '.o'):
                    try:
                        with open(os.path.join(dp, f), 'rb') as fh:
                            hd = fh.read(1 << 16)
                        if (hd[:4] == b'\x7fELF' if e == '.o' else hd[:4] == b'BIGF' and b'.o\0' in hd):
                            what = 'EA EAGL models (.o objects, .viv archives)'
                    except OSError:
                        pass
                    if what is None:
                        continue
                if what is None and e == '.jam':
                    try:
                        with open(os.path.join(dp, f), 'rb') as fh:
                            what = 'High Voltage JAM archives (.jam)' if fh.read(4) == b'LJAM' else None
                    except OSError:
                        what = None
                    if what is None:
                        continue
                if what is None and e == '.bin' and re.fullmatch(r'07000[0-9a-fA-F]{3}\.bin', f):
                    try:
                        with open(os.path.join(dp, f), 'rb') as fh:
                            what = 'Eurocom level files (EDL-packed .bin)' if fh.read(3) == b'EDL' else None
                    except OSError:
                        what = None
                if what is None and e == '.bin' and os.path.basename(dp).lower() == 'data':
                    import hsfmodel
                    what = 'Hudson HSF models (data/*.bin)' if hsfmodel.is_archive(os.path.join(dp, f)) else None
                if what is None and e == '' and os.path.basename(dp).lower() == 'a':
                    try:
                        import ttydmodel
                        with open(os.path.join(dp, f), 'rb') as fh:
                            h = fh.read(0x1b0)
                        what = 'TTYD models (files/a)' if ttydmodel.is_model(h + b'\0' * max(0, int.from_bytes(h[:4], 'big') - len(h))) else None
                    except (OSError, ValueError):
                        what = None
                if what is None and f.lower() == 'root.olk':
                    try:
                        with open(os.path.join(dp, f), 'rb') as fh:
                            what = 'Soul Calibur II olnk tree (root.olk)' if fh.read(8)[4:8] == b'olnk' else None
                    except OSError:
                        what = None
                if what is None and e == '.mod':
                    try:
                        import pikminmod
                        with open(os.path.join(dp, f), 'rb') as fh:
                            what = 'Pikmin MOD models (.mod)' if pikminmod.is_mod(fh.read()) else None
                    except OSError:
                        what = None
                if what is None and e == '.bin' and f.upper() == 'GEOMETRY.BIN':
                    try:
                        with open(os.path.join(dp, f), 'rb') as fh:
                            what = 'EA bChunk geometry (GEOMETRY.BIN)' if fh.read(4) == b'\x00\x40\x13\x80' else None
                    except OSError:
                        what = None
                if what is None and e == '.bin':
                    continue
                if what is None:
                    try:
                        with open(os.path.join(dp, f), 'rb') as fh:
                            what = 'J3D models (Nintendo)' if fh.read(8).startswith(J3D_MAGIC) else None
                    except OSError:
                        what = None
                if what:
                    v = seen.setdefault(what, [0, 0.0]); v[0] += 1
                    try:
                        v[1] = round(v[1] + os.path.getsize(os.path.join(dp, f)) / 1048576, 1)
                    except OSError:
                        pass
    snaps = 'any moment of an instant replay can still be taken as a 3D scene'
    j3d = 0
    if any('J3D' in f for f in seen):
        import j3dmodel
        j3d = sum(len(j3dmodel.models(d)) for d in dirs)
    if j3d:
        return {'status': 'found', 'count': j3d + named, 'formats': seen, 'reader': 'j3d', 'reason': ''}
    if any('EAGL' in f for f in seen):
        import eaglmodel
        ea = sum(len(eaglmodel.models(d)) for d in dirs)
        if ea and any('Eurocom' in f for f in seen):
            import edbmodel
            ea += sum(len(edbmodel.models(d)) for d in dirs)
        if ea:
            return {'status': 'found', 'count': ea, 'formats': seen, 'reader': 'eagl', 'reason': ''}
    if any('bChunk' in f for f in seen):
        import nfsumodel
        nf = sum(len(nfsumodel.models(d)) for d in dirs)
        if nf:
            return {'status': 'found', 'count': nf, 'formats': seen, 'reader': 'nfsu', 'reason': ''}
    if any('High Voltage' in f for f in seen):
        import hunterjam
        hv = sum(len(hunterjam.models(d)) for d in dirs)
        if hv:
            return {'status': 'found', 'count': hv, 'formats': seen, 'reader': 'hvs', 'reason': ''}
    if any('Amusement Vision' in f for f in seen):
        import gmamodel
        gm = sum(len(gmamodel.models(d)) for d in dirs)
        if gm:
            return {'status': 'found', 'count': gm, 'formats': seen, 'reader': 'gma', 'reason': ''}
    if any('Namco NUD' in f for f in seen):
        import nudmodel
        nu = sum(len(nudmodel.models(d)) for d in dirs)
        if nu:
            return {'status': 'found', 'count': nu, 'formats': seen, 'reader': 'nud', 'reason': ''}
    if any('Factor 5' in f for f in seen):
        import rlmodel
        rl = sum(len(rlmodel.models(d)) for d in dirs)
        if rl:
            return {'status': 'found', 'count': rl, 'formats': seen, 'reader': 'rl', 'reason': ''}
    if any('Hudson HSF' in f for f in seen):
        import hsfmodel
        hs = sum(len(hsfmodel.models(d)) for d in dirs)
        if hs:
            return {'status': 'found', 'count': hs, 'formats': seen, 'reader': 'hsf', 'reason': ''}
    if any('TTYD models' in f for f in seen):
        import ttydmodel
        tm = sum(len(ttydmodel.models(d)) for d in dirs)
        if tm:
            return {'status': 'found', 'count': tm, 'formats': seen, 'reader': 'ttyd', 'reason': ''}
    if any('Soul Calibur II olnk' in f for f in seen):
        import sc2model
        sc = sum(len(sc2model.models(d)) for d in dirs)
        if sc:
            return {'status': 'found', 'count': sc, 'formats': seen, 'reader': 'sc2', 'reason': ''}
    if any('Pikmin MOD' in f for f in seen):
        import pikminmod
        pk = sum(len(pikminmod.models(d)) for d in dirs)
        if pk:
            return {'status': 'found', 'count': pk, 'formats': seen, 'reader': 'pkm', 'reason': ''}
    if any('HAL DAT' in f for f in seen):
        import haldat
        hal = sum(len(haldat.models(d)) for d in dirs)
        if hal:
            return {'status': 'found', 'count': hal, 'formats': seen, 'reader': 'hal', 'reason': ''}
    if named:
        return {'status': 'found', 'count': named, 'formats': {f"Retro PAK archives ({paks})": [named, 0]}, 'reader': 'retro-pak',
                'reason': ''}
    if seen:
        return {'status': 'none', 'count': 0, 'formats': seen, 'reader': '',
                'reason': f'models on the disc in a format Sentinel cannot read yet: {fmt(seen)}; {snaps}'}
    return {'status': 'none', 'count': 0, 'formats': {}, 'reader': '', 'reason': f'no model files Sentinel recognises (they may be inside archives); {snaps}'}


def names(items):
    ""
    return sorted({os.path.basename(str(x.get('file', ''))).lower() for x in items if isinstance(x, dict) and x.get('file')})


ANIM_EXT = {'.bck': 'J3D joint animations (.bck)', '.bca': 'J3D joint animations (.bca)', '.anim': 'animations (.anim)'}
SFX_EXT = {'.ssm': 'HAL sound banks (.ssm)', '.sem': 'HAL sound scripts (.sem)', '.aw': 'JAudio wave banks (.aw)',
           '.baa': 'JAudio sound archives (.baa)', '.bnk': 'sound banks (.bnk)', '.pool': 'MusyX sample pools (.pool)',
           '.sdir': 'MusyX sample lists (.sdir)', '.samp': 'MusyX samples (.samp)', '.proj': 'MusyX projects (.proj)'}


def _seen(dirs, table):
    seen = {}
    for d in dirs:
        for dp, _dn, fn in os.walk(d):
            for f in fn:
                w = table.get(os.path.splitext(f)[1].lower())
                if w:
                    v = seen.setdefault(w, [0, 0.0]); v[0] += 1
                    try:
                        v[1] = round(v[1] + os.path.getsize(os.path.join(dp, f)) / 1048576, 1)
                    except OSError:
                        pass
    return seen


def find_moves(game, dirs):
    ""
    import glob as _g
    import halanim, haldat
    seen, n, who = _seen(dirs, ANIM_EXT), 0, 0
    for d in dirs:
        for p in sorted(_g.glob(os.path.join(d, 'Pl??AJ.dat'))):
            k = len(halanim.bank(p))
            if k:
                n += k; who += 1
                v = seen.setdefault('HAL fighter moves (Pl..AJ.dat)', [0, 0.0]); v[0] += k
        ic = os.path.join(d, 'ItCo.dat')
        if os.path.isfile(ic):
            try:
                dat = haldat.Dat(open(ic, 'rb').read())
                for name, trees in haldat.model_sources(dat):
                    if name.startswith('item'):
                        order = {}
                        haldat.skeleton(dat, trees[0], order)
                        k = len(halanim.item_moves(dat, name, len(order)))
                        if k:
                            n += k; who += 1
                            v = seen.setdefault('HAL item animations (ItCo.dat)', [0, 0.0]); v[0] += k
            except (ValueError, OSError):
                pass
    if n:
        return {'status': 'found', 'count': n, 'models': who, 'formats': seen, 'reader': 'hal', 'reason': ''}
    return {'status': 'none', 'count': 0, 'formats': seen, 'reader': '',
            'reason': (f'animations on the disc in a format Sentinel cannot read yet: {fmt(seen)}' if seen else
                       'no animation files Sentinel recognises (they may be inside archives)')}


def find_sfx(game, dirs):
    ""
    import melsnd
    seen = _seen(dirs, SFX_EXT)
    for d in dirs:
        if os.path.isfile(os.path.join(d, 'audio', 'smash2.sem')):
            try:
                B = melsnd.banks(d)
                ends, _o, _b = melsnd.sem(d)
                return {'status': 'found', 'count': sum(c for _f, c, _p in B.values()), 'scripts': ends[-1], 'banks': len(B),
                        'formats': seen, 'reader': 'hal-ssm', 'reason': ''}
            except (OSError, ValueError, IndexError) as ex:
                return {'status': 'none', 'count': 0, 'formats': seen, 'reader': '', 'reason': f'HAL sound banks unreadable: {ex}'}
    for d in dirs:
        try:
            import jaudiowaves
            S = jaudiowaves.summary(d)
        except (OSError, ValueError, struct.error) as ex:
            return {'status': 'none', 'count': 0, 'formats': seen, 'reader': '', 'reason': f'Nintendo wave archives unreadable: {ex}'}
        if S['count']:
            have = [r for r in S['archives'] if r['on_disc']]
            n = sum(r['waves'] for r in have)
            return {'status': 'found' if len(have) == len(S['archives']) else 'partial' if have else 'none', 'count': n, 'banks': len(have),
                    'by_class': {k: sum(r['waves'] for r in have if r['class'] == k) for k in sorted({r['class'] for r in have})},
                    'formats': seen, 'reader': 'jaudio-waves',
                    'reason': '' if len(have) == len(S['archives']) else
                    f'{len(S["archives"]) - len(have)} of {len(S["archives"])} wave archives named by the sound archive are not on the disc'}
    return {'status': 'none', 'count': 0, 'formats': seen, 'reader': '',
            'reason': (f'sound effects on the disc in a format Sentinel cannot read yet: {fmt(seen)}' if seen else
                       'no sound-effect banks Sentinel recognises')}


LAYER_NAMES = ('music', 'voices', 'effects')


def find_layers(game, dirs):
    ""

    seen = _seen(dirs, SFX_EXT)
    for d in dirs:
        import jaudiowaves
        S = jaudiowaves.summary(d)
        if S['count']:
            by = S['by_class']; known = [k for k in LAYER_NAMES if by.get(k)]; un = by.get('unknown', 0)
            share = un / S['count']
            st = 'found' if known and share <= 0.02 else 'partial' if known else 'none'
            return {'status': st, 'count': len(known), 'system': 'Nintendo JSystem', 'method': 'the disc file each recording is in',
                    'layers': known, 'by_class': by, 'unknown_archives': [r['archive'] for r in S['archives'] if r['cls'] < 0][:12],
                    'formats': seen, 'reader': 'jaudio-origin',
                    'reason': '' if st == 'found' else f'{un:,} of {S["count"]:,} recordings are in archives whose names do not say what they hold'
                    + (' (the old rule stays for those)' if known else ' - the sound layers follow the old rule')}
    hit = False; built = False
    try:
        with open(os.path.join(gdir(game), 'src', 'table.c'), encoding='utf-8', errors='replace') as f:
            hit = 'const u32 g_musyx_fx_off' in f.read(); built = True
    except OSError:
        pass
    if hit:
        return {'status': 'found', 'count': 2, 'system': 'MusyX', 'method': 'the flag the game keeps per voice', 'layers': ['music', 'effects'],
                'formats': seen, 'reader': 'musyx-flag', 'reason': ''}
    if any(k.startswith('JAudio wave') for k in seen):
        return {'status': 'none', 'count': 0, 'system': 'Nintendo JSystem', 'method': '', 'layers': [], 'formats': seen, 'reader': '',
                'reason': 'wave archives on the disc, but the tables that say what is in them were not found'}
    if any(k.startswith('MusyX') for k in seen):
        return {'status': 'none', 'count': 0, 'system': 'MusyX', 'method': '', 'layers': [], 'formats': seen, 'reader': '',
                'reason': ('MusyX on the disc; the flag it keeps per voice was not found in this game\'s code' if built else
                           'MusyX on the disc; the flag it keeps per voice is looked for when the game is built')}
    if any(k.startswith('HAL') for k in seen):
        return {'status': 'none', 'count': 0, 'system': 'HAL', 'method': '', 'layers': [], 'formats': seen, 'reader': '',
                'reason': 'HAL\'s sound system: its sounds are not told apart by origin yet'}
    return {'status': 'none', 'count': 0, 'system': '', 'method': '', 'layers': [], 'formats': seen, 'reader': '',
            'reason': 'the game\'s sound system is not one Sentinel knows; the sound layers follow the general rule'}


def find_soundtrack(game, dirs):
    songs, how, files = 0, [], []
    try:
        import menumusic
        menumusic.gdir = gdir
        dp = menumusic.disc_playlist(game)
        if dp and dp[2] != 'wav':
            songs += len(dp[1]); how.append(dp[2]); files += names(dp[1])
    except Exception as e:
        how.append(f'(the EA / DTK finder stopped: {e})')
    if not songs:
        try:
            import discmusic
            for d in dirs:
                pl = discmusic.playlist(d)
                if pl:
                    songs += len(pl); how.append('disc'); files += names(pl)
        except Exception as e:
            return {'status': 'failed', 'count': 0, 'reason': f'the song finder stopped: {e}'}
    seen = {e: v for e, v in formats_seen(dirs, 40).items() if e in AUDIO_EXT}
    if songs:
        return {'status': 'found', 'count': songs, 'formats': seen, 'reason': '', 'files': sorted(set(files))}
    big = {e: v for e, v in seen.items() if v[1] >= 1}
    return {'status': 'none', 'count': 0, 'formats': seen,
            'reason': (f'sound files in a format Sentinel cannot read as songs yet: {fmt(big)}' if big else
                       'no song files on this disc (the music may be played from notes: collected from play)')}


def find_textures(game, dirs, learn=True):
    import texlearn
    work = tempfile.mkdtemp(prefix='disco_tex_')
    try:
        names = set()
        for d in dirs:
            names |= texlearn.extract_names(d, work)
        stopped = texlearn.LAST_EXTRACT.get('stopped')
        ans = texlearn.answers(texlearn.answers_dir(game))
        hit = sum(1 for s in ans if s['name'] in names)
        cov = hit / len(ans) if ans else None
        learned = ''
        if learn and ans and cov is not None and cov < GOOD_COVER and len(ans) >= getattr(texlearn, 'MIN_SAMPLES', 3):
            try:
                texlearn.auto(game, force=True)
                learned = 'learned from the test run, then read again'
                names = set()
                for d in dirs:
                    names |= texlearn.extract_names(d, work)
                hit = sum(1 for s in ans if s['name'] in names); cov = hit / len(ans)
            except Exception as e:
                learned = f'learning stopped: {e}'
        r = {'count': len(names), 'seen': len(ans), 'hit': hit, 'coverage': round(cov, 3) if cov is not None else None, 'learned': learned}
        try:
            rt = texlearn.routes(texlearn.answers_dir(game), dirs[0], ans)
            if rt:
                c = collections.Counter(os.path.basename(p) for p, o in rt.values())
                r['routes'] = {'direct': len(rt), 'files': dict(c.most_common(8))}
        except Exception:
            pass
        if stopped:
            r.update(status='failed', reason='the recipes read more than a disc holds (noise) - nothing counted')
        elif not ans:
            r.update(status='found' if len(names) >= 50 else 'partial' if names else 'none',
                     reason='' if names else 'no textures readable yet and no test run to learn from (play once: Collect new textures)')
        elif cov >= GOOD_COVER:
            r.update(status='found', reason='')
        else:
            r.update(status='partial' if names else 'none',
                     reason=f'{hit} of the {len(ans)} textures the test run used are readable from the disc' + (f' ({learned})' if learned else ''))
        return r
    finally:
        import shutil
        shutil.rmtree(work, ignore_errors=True)


FIND = {'textures': find_textures, 'soundtrack': find_soundtrack, 'movies': find_movies, 'models': find_models,
        'moves': find_moves, 'sfx': find_sfx, 'layers': find_layers}


def fmt(d):
    return ', '.join(f'{n} {e} ({mb} MB)' for e, (n, mb) in d.items()) or 'none'


def state_path(game):
    return os.path.join(gdir(game), 'discovery.json')


def load(game):
    try:
        return json.load(open(state_path(game), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def due(game, kind, st=None, force=None):
    ""
    if force in (kind, 'all'):
        return True
    st = load(game) if st is None else st
    k = st.get(kind)
    if not k or k.get('status') == 'failed':
        return True
    if kind in ('soundtrack', 'movies') and k.get('status') in ('found', 'partial') and 'files' not in k:
        return True
    return k.get('status') != 'found' and k.get('sig') != sig(kind)


STREAM_SECS, STREAM_READS, STREAM_SEQ = 8, 16, 60


def played(game, st):
    ""



    p = os.path.join(gdir(game), 'streams.txt')
    if not os.path.exists(p):
        return None
    rows = []
    for l in open(p, encoding='utf-8', errors='replace'):
        f = l.rstrip('\n').split('\t')
        if l.startswith('#') or len(f) < 7:
            continue
        try:
            rows.append({'file': f[0], 'bytes': int(f[1]), 'secs': int(f[2]), 'reads': int(f[3]), 'music': int(f[4]) != 0, 'seq': int(f[6])})
        except ValueError:
            continue
    songs = set((st.get('soundtrack') or {}).get('files') or []); movies = set((st.get('movies') or {}).get('files') or [])
    listed = {k: 'files' in (st.get(k) or {}) or (st.get(k) or {}).get('status') in ('none', None) for k in ('soundtrack', 'movies')}
    out = {'streams': 0, 'songs': [], 'movies': [], 'missed': []}
    for r in rows:
        if not (r['music'] or (r['secs'] >= STREAM_SECS and r['reads'] >= STREAM_READS and r['seq'] >= STREAM_SEQ)):
            continue
        out['streams'] += 1
        base, ext = os.path.basename(r['file']).lower(), os.path.splitext(r['file'])[1].lower()
        if base in movies:
            out['movies'].append(r['file'])
        elif base in songs:
            out['songs'].append(r['file'])
        else:
            kind = 'movie' if ext in MOVIE_EXT and ext != '.str' else 'song' if r['music'] or ext in AUDIO_EXT else 'unknown'
            if listed['movies' if kind == 'movie' else 'soundtrack']:
                out['missed'].append({'file': r['file'], 'kind': kind, 'secs': r['secs']})
    return out


def played_line(pl):
    if not pl or not pl['streams']:
        return ''
    seen = [f'{len(pl["movies"])} movie{"s" if len(pl["movies"]) != 1 else ""}' if pl['movies'] else '',
            f'{len(pl["songs"])} song{"s" if len(pl["songs"]) != 1 else ""}' if pl['songs'] else '']
    s = 'Seen playing: ' + (' and '.join(x for x in seen if x) or 'nothing from the lists yet')
    return s + (f' - {len(pl["missed"])} more the game played that Sentinel will learn' if pl['missed'] else '')


def run(game, force=None, kinds=KINDS, say=print):
    dirs = disc_dirs(game)
    if not dirs:
        say(f'discovery: {game}: no imported disc'); return None
    st = load(game)
    for kind in kinds:
        if not due(game, kind, st, force):
            say(f'discovery: {game} {kind}: {st[kind]["status"]} (nothing new to try)'); continue
        t0 = time.time()
        try:
            r = FIND[kind](game, dirs)
        except Exception as e:
            r = {'status': 'failed', 'count': 0, 'reason': f'{type(e).__name__}: {e}', 'trace': traceback.format_exc()[-1500:]}
        r.update(sig=sig(kind), when=time.strftime('%Y-%m-%d %H:%M'), secs=round(time.time() - t0, 1), discs=len(dirs))
        st[kind] = r
        say(f'discovery: {game} {kind}: {r["status"]} - {line(kind, r)}')
    pl = played(game, st)
    if pl is not None:
        st['played'] = pl
        say(f'discovery: {game} played: {played_line(pl) or "no streams yet"}')
    os.makedirs(gdir(game), exist_ok=True)
    tmp = state_path(game) + '.tmp'
    json.dump(st, open(tmp, 'w', encoding='utf-8'), indent=1); os.replace(tmp, state_path(game))
    report(game, st, dirs)
    return st


def line(kind, r):
    if kind == 'textures':
        cov = f', {round(100 * r["coverage"])} % of the {r["seen"]} the test run used' if r.get('coverage') is not None else ''
        what = f'{r.get("count", 0)} readable from the disc{cov}'
    else:
        what = f'{r.get("count", 0)} {"songs" if kind == "soundtrack" else "models" if kind == "models" else "moves" if kind == "moves" else "sound recordings" if kind == "sfx" else "sound layers told apart" if kind == "layers" else "movies"}'
    return what + (f' - {r["reason"]}' if r.get('reason') else '')


def _movie_test(game):
    ""
    try:
        import movietest
        return movietest.entry(game, seen=True) is not None
    except Exception:
        return False


def text(game, st=None):
    ""
    st = load(game) if st is None else st
    out = []
    for kind in KINDS:
        r = st.get(kind)
        if not r:
            out.append(f'{kind.capitalize()}: not looked for yet'); continue
        n = r.get('count', 0)
        if kind == 'textures':
            s = (f'Textures: {n:,} read from the disc' + (f', including {r["hit"]} of the {r["seen"]} seen in the test run' if r.get('seen') else '')
                 if n else 'Textures: not readable yet - Sentinel keeps looking on Update')
        elif kind == 'soundtrack':
            s = f'Soundtrack: {n} songs' if n else 'Soundtrack: not found yet - Sentinel keeps looking on Update'
        elif kind == 'moves':
            s = (f'Moves: {n:,} animations of {r.get("models", 0)} models read from the disc' if n else
                 f'Moves: on the disc as {", ".join(sorted(r.get("formats") or {}))} - Sentinel cannot read those yet'
                 if r.get('formats') else 'Moves: none Sentinel recognises on the disc')
        elif kind == 'sfx':
            s = (f'Sound effects: {n:,} recordings in {r.get("banks", 0)} banks read from the disc' if n else
                 f'Sound effects: on the disc as {", ".join(sorted(r.get("formats") or {}))} - Sentinel cannot read those yet'
                 if r.get('formats') else 'Sound effects: none Sentinel recognises on the disc')
        elif kind == 'layers':
            s = (f'Sound layers: {", ".join(r.get("layers", []))} told apart by {r.get("method", "origin")} ({r.get("system", "")})'
                 + ('' if r.get('status') == 'found' else ' - some sounds follow the general rule') if n else
                 f'Sound layers: {r.get("system")} - not told apart by origin yet' if r.get('system') else
                 'Sound layers: the general rule (this sound system is not known yet)')
        elif kind == 'models':
            un = ', '.join(sorted(r.get('formats') or {}))
            s = (f'3D models: {n} named models read from the disc' if n else
                 f'3D models: on the disc as {un} - Sentinel cannot read those yet; the instant replay player\'s cube button '
                 'takes any moment as a 3D scene' if un else
                 '3D models: none Sentinel recognises on the disc; the instant replay player\'s cube button takes any moment as a 3D scene')
        else:


            un = {e: v for e, v in (r.get('formats') or {}).items() if e != '.thp'}
            k = sum(v[0] for v in un.values())
            s = (f'Movies: {n} found on the disc' if n else 'Movies: none on this disc' if 'no movie files' in r.get('reason', '')
                 else f'Movies: {k} on the disc ({", ".join(sorted(un))}) - Sentinel cannot read them by itself' + (
                      '; "Get the game\'s movies" on the Movies card plays them through the game' if _movie_test(game) else
                      ' yet; it keeps looking on Update') if k
                 else 'Movies: not readable yet - Sentinel keeps looking on Update')
        out.append(s)
    if played_line(st.get('played')):
        out.append(played_line(st.get('played')))
    return out


def chips(game, st=None):
    ""

    st = load(game) if st is None else st
    lines = text(game, st)
    labels = {'textures': 'textures', 'soundtrack': 'songs', 'movies': 'movies', 'models': 'models', 'moves': 'moves', 'sfx': 'sound effects', 'layers': 'sound layers'}
    out = []
    for i, kind in enumerate(KINDS):
        r = st.get(kind)
        n = r.get('count', 0) if r else None
        if kind == 'movies' and r and not n:
            n = sum(v[0] for e, v in (r.get('formats') or {}).items() if e != '.thp') or 0
        if kind == 'models' and r and not n:
            n = sum(v[0] for v in (r.get('formats') or {}).values()) or 0
        out.append({'n': n, 'label': labels[kind], 'tip': lines[i] if i < len(lines) else '', 'dim': not n})
    pl = st.get('played')
    if played_line(pl):
        out.append({'n': len(pl['movies']) + len(pl['songs']), 'label': 'seen playing', 'tip': played_line(pl), 'dim': True})
    return out


def report(game, st, dirs):
    ""
    d = os.path.join(gdir(game), 'discovery'); os.makedirs(d, exist_ok=True)
    gid = ''
    try:
        gid = json.load(open(os.path.join(gdir(game), 'game.json'), encoding='utf-8')).get('id', '')
    except (OSError, ValueError):
        pass
    rows = [f'Discovery report: {game} [{gid}], {time.strftime("%Y-%m-%d %H:%M")}, {len(dirs)} disc(s)',
            f'formats on the disc: {fmt(formats_seen(dirs))}', '']
    for kind in KINDS:
        r = st.get(kind) or {}
        rows.append(f'{kind}: {r.get("status", "not run")} - {line(kind, r) if r else ""}')
        if r.get('formats'):
            rows.append(f'  seen: {fmt(r["formats"])}')
        if r.get('learned'):
            rows.append(f'  {r["learned"]}')
        if r.get('routes'):
            rows.append(f'  read straight from the disc (route tracking): {r["routes"]["direct"]} of the test run\'s textures, from ' + ', '.join(f'{f} ({n})' for f, n in r['routes']['files'].items()))
        if r.get('trace'):
            rows.append('  error: ' + r['trace'].replace('\n', '\n  '))
    pl = st.get('played')
    if pl:
        rows += ['', f'played (route tracking: the files the game streamed while it ran): {pl["streams"]}']
        rows += [f'  in the movie list: {f}' for f in pl['movies']] + [f'  in the soundtrack: {f}' for f in pl['songs']]
        rows += [f'  NOT IN THE LISTS ({m["kind"]}, streamed over {m["secs"]} s): {m["file"]}' for m in pl['missed']]
    open(os.path.join(d, 'report.txt'), 'w', encoding='utf-8').write('\n'.join(rows) + '\n')
    try:
        cd = os.path.join(PROG, 'support'); os.makedirs(cd, exist_ok=True); p = os.path.join(cd, 'discovery.txt')
        keep = [l for l in (open(p, encoding='utf-8').read().splitlines() if os.path.exists(p) else []) if l and not l.startswith(game + ' ')]
        for kind in KINDS:
            r = st.get(kind)
            if r:
                keep.append(f'{game} [{gid}] {kind} {r.get("status")}: {line(kind, r)}' + (f' | seen: {fmt(r["formats"])}' if r.get('formats') and r.get('status') != 'found' else ''))
        for m in (st.get('played') or {}).get('missed') or []:
            keep.append(f'{game} [{gid}] played-missed {m["kind"]}: {m["file"]} (streamed {m["secs"]} s)')
        open(p, 'w', encoding='utf-8').write('\n'.join(sorted(keep)) + '\n')
    except OSError:
        pass


def main(a):
    if len(a) < 2 or a[0] not in ('run', 'status', 'text'):
        print(__doc__); return 2
    game = a[1]
    if not os.path.isdir(gdir(game)):
        print(f'discovery: no game {game}'); return 1
    if a[0] == 'status':
        print(json.dumps(load(game), indent=1)); return 0
    if a[0] == 'text':
        print('\n'.join(text(game))); return 0
    force = a[a.index('--force') + 1] if '--force' in a else None
    kinds = tuple(a[a.index('--kinds') + 1].split(',')) if '--kinds' in a else KINDS
    return 0 if run(game, force, kinds) is not None else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
