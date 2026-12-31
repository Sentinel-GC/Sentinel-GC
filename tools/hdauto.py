#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --all --force --judge --max-scale --shpg env: -"""





































import http.client
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
GAMES = os.path.join(ROOT, 'games')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths
sys.path.insert(0, TOOLS)
IS_WIN = platform.system() == 'Windows'
OURS = 'made by Sentinel'
JUDGED = 'judged'
MODEL = 'realesrgan-x4plus'
JUDGE_V = 2
RESR = 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-'
RESR_ZIP = {'Windows': 'windows.zip', 'Linux': 'ubuntu.zip', 'Darwin': 'macos.zip'}
BUNDLE = 'Sentinel AI upscaler.7z'



def program_dir():
    return (os.environ.get('SENTINEL_PROGRAM') or os.environ.get('SENTINEL_PROG') or os.path.dirname(ROOT))


def write_bundle(src, out, volume_mb=24):
    ""

    import sevenzip
    entries = []
    for dp, dn, fn in sorted(os.walk(src)):
        for f in sorted(fn):
            full = os.path.join(dp, f)
            entries.append((os.path.relpath(full, src).replace(os.sep, '/'), open(full, 'rb').read()))
    if not any(n.endswith('realesrgan-ncnn-vulkan.exe') for n, _ in entries):
        raise RuntimeError(f'{src} has no realesrgan-ncnn-vulkan.exe')
    os.makedirs(out, exist_ok=True)
    for old in os.listdir(out):
        if old.startswith(BUNDLE + '.'):
            os.remove(os.path.join(out, old))
    sevenzip.write_test_archive(os.path.join(out, BUNDLE), entries, 'copy', int(volume_mb * 2**20))
    parts = sorted(os.path.join(out, f) for f in os.listdir(out) if f.startswith(BUNDLE + '.'))
    say(f'AI upscaler bundle: {len(parts)} pieces, {sum(os.path.getsize(p) for p in parts) / 2**20:.0f} MB -> {out}')
    return parts


def from_bundle(d):
    ""
    first = os.path.join(program_dir(), BUNDLE + '.001')
    if not os.path.exists(first):
        return False
    import sevenzip
    say('unpacking the AI upscaler that came with Sentinel (Real-ESRGAN, once) ...')
    os.makedirs(d, exist_ok=True)
    sevenzip.extract_all(first, d)
    return True


def say(msg):
    print(f'[hdauto] {msg}', flush=True)


def lib_extract(game, files, orig):
    ""

    import texlearn
    try:
        n = texlearn.extract(files, orig, os.path.join(work_dir(game), 'texlearn'))
    except texlearn.DiskLow as e:
        say(f'textures not read from the disc: {e}')
        return len(pngs(orig)) if os.path.isdir(orig) else 0
    if texlearn.LAST_EXTRACT['stopped']:
        say('the texture recipes read more than a disc holds (noise) - nothing of that run was kept')
    return n


def work_dir(game):
    return os.path.join(libpaths.game_dir(game, GAMES), 'hdauto')


def disc_files(game):
    ""
    try:
        L = json.load(open(os.path.join(libpaths.game_dir(game, GAMES), 'launch.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None
    for a in L.get('args', []):
        if os.path.isdir(a) and os.path.basename(os.path.normpath(a)).lower() == 'files':
            return a
    return None


def pngs(d):
    try:
        return sorted(f for f in os.listdir(d) if f.startswith('tex1_') and f.endswith('.png'))
    except OSError:
        return []


def new_dir(game):
    ""
    return os.path.join(work_dir(game), 'new')


def merge_new(game, orig):
    ""
    nd = new_dir(game)
    have = set(pngs(orig)); n = 0; played = []
    for f in pngs(nd):
        src = os.path.join(nd, f)
        if f in have:
            os.remove(src)
        else:
            os.replace(src, os.path.join(orig, f)); n += 1; played.append(f)
    nm = os.path.join(nd, 'texmips.txt')
    if os.path.isfile(nm) and os.path.isdir(orig):
        with open(nm, encoding='utf-8', errors='replace') as fi, open(os.path.join(orig, 'texmips.txt'), 'a', encoding='utf-8') as fo:
            fo.write(fi.read())
        os.remove(nm)
    if played:
        with open(os.path.join(work_dir(game), 'played.txt'), 'a', encoding='utf-8') as fh:
            fh.write(''.join(f + '\n' for f in played))
    return n






READERS = 'retro2+edb1'


def builtin_read(files, orig, work):
    ""

    import hdtex
    tmp = os.path.join(work, 'disc_builtin')
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        r = subprocess.run([hdtex.converter(), '--retro', files, tmp], capture_output=True, text=True, timeout=3600)
    except (OSError, subprocess.TimeoutExpired, RuntimeError):
        shutil.rmtree(tmp, ignore_errors=True)
        return set()
    names = set(pngs(tmp))
    if not names:
        try:
            import edbmodel
            if edbmodel.level_files(files) and edbmodel.cache_dir(files)[1]:
                names = edbmodel.disc_textures(files, tmp)
        except Exception as e:
            say(f'(Eurocom\'s level files: {e})'); names = set()
    if names:
        say(next((l[8:] for l in r.stdout.splitlines() if l.startswith('[retro]') and 'different' in l), f'{len(names)} textures read from the disc archives'))
        os.makedirs(orig, exist_ok=True)
        for f in names:
            dst = os.path.join(orig, f)
            if os.path.exists(dst):
                os.remove(os.path.join(tmp, f))
            else:
                os.replace(os.path.join(tmp, f), dst)
        with open(os.path.join(work, 'disc_names.txt'), 'w', encoding='utf-8') as fh:
            fh.write(''.join(f + '\n' for f in sorted(names)))
    shutil.rmtree(tmp, ignore_errors=True)
    return names


SEEDED = 'orig_from_gallery.txt'
def model_reader_modules():
    ""



    import readercheck
    return sorted({m for r, m in readercheck.READERS.items() if r != 'retro'})


def model_readers_sig():
    ""
    out = []
    for m in model_reader_modules():
        try:
            out.append(f"{m}{getattr(__import__(m), 'RV', 0)}")
        except Exception:
            out.append(m)
    return 'models7:' + ','.join(out)


MODEL_READERS_OLD = 'models6'


def model_textures(files, orig, work, log=None, limit=None):
    ""




    sigp = os.path.join(work, 'models.sig')
    MR = model_readers_sig()
    if os.path.exists(sigp) and open(sigp).read() == MR:
        return 0
    import struct
    import tempfile
    import gxtex
    say = log or globals()['say']
    readers = []
    ans = os.path.join(work, 'answers')
    for mod in model_reader_modules():
        try:
            readers.append((mod, __import__(mod)))
        except Exception:
            continue
    os.makedirs(orig, exist_ok=True)
    have, new = set(pngs(orig)), 0
    for mod, R in readers:
        try:
            L = R.models(files)
        except Exception:
            continue
        if not L:
            continue
        L = L[:limit] if limit else L
        say(f'reading the textures of {len(L)} models ({mod}) ...')
        L = [m for m in L if not (len(m) > 2 and m[2] == '*route')]
        for i, m in enumerate(L):
            ident = m[0]
            d = tempfile.mkdtemp(prefix='sentinel_mtex_')
            gxtex.CAPTURE = {}
            try:
                r = R.extract(files, ident, d, log=lambda *a: None)
                for tid, k in (r.get('tex_keys') or {}).items():
                    nm = (f"tex1_{k['w']}x{k['h']}_{k['tex']}_{k['tlut']}_{k['fmt']}.png" if k['fmt'] in (8, 9, 10)
                          else f"tex1_{k['w']}x{k['h']}_{k['tex']}_{k['fmt']}.png")
                    src = os.path.join(d, f'tex_{tid}.png')
                    if nm not in have and os.path.exists(src):
                        shutil.copyfile(src, os.path.join(orig, nm)); have.add(nm); new += 1
                    raw = gxtex.CAPTURE.get(int(k['tex'], 16)) if k['fmt'] not in (8, 9, 10) else None
                    if raw and len(raw) >= 64:
                        os.makedirs(ans, exist_ok=True)
                        ap = os.path.join(ans, nm[:-4] + '.raw')
                        if not os.path.exists(ap):
                            open(ap, 'wb').write(b'SRAW' + struct.pack('<HHBBII', k['w'], k['h'], k['fmt'], 0, len(raw), 0) + raw)
            except Exception:
                pass
            finally:
                gxtex.CAPTURE = None
                shutil.rmtree(d, ignore_errors=True)
            if i % 100 == 99:
                say(f'  {i + 1}/{len(L)} models, {new} new textures')
    open(sigp, 'w').write(MR)
    if new:
        say(f'+ {new} textures from the models on the disc')
    return new


def drop_off_disc(game, orig, disc):
    ""


    work = work_dir(game)
    try:
        played = {l.strip() for l in open(os.path.join(work, 'played.txt'), encoding='utf-8')}
    except OSError:
        played = set()
    off = [f for f in pngs(orig) if f not in disc and f not in played]
    if not off:
        return 0
    nd = os.path.join(work, 'noise')
    os.makedirs(nd, exist_ok=True)
    for f in off:
        try:
            os.replace(os.path.join(orig, f), os.path.join(nd, f))
        except OSError:
            continue
        for d in (os.path.join(work, 'hd'), os.path.join(work, JUDGED), os.path.join(work, 'alpha_hd'), os.path.join(work, 'hd_art')):
            try:
                os.remove(os.path.join(d, f))
            except OSError:
                pass
    say(f'{len(off)} earlier textures are not on the disc (data read as a picture) - set aside in hdauto/noise')
    return len(off)


def new_count(game):
    orig = set(pngs(os.path.join(work_dir(game), 'orig')))
    return len([f for f in pngs(new_dir(game)) if f not in orig])


def noise_left(game, orig):
    ""



    try:
        st = json.load(open(os.path.join(work_dir(game), 'texlearn', 'auto_state.json'), encoding='utf-8')).get('result') or {}
    except (OSError, ValueError):
        return False
    if not st.get('rejected'):
        return False
    try:
        n = sum(1 for f in os.listdir(orig) if f.endswith('.png'))
    except OSError:
        return False
    real = int(st.get('read') or 0) + int(st.get('answers') or 0)
    return n > max(5000, 10 * real)


def source(game, orig):
    ""

    import hdtex
    import texlearn
    if noise_left(game, orig):
        aside = os.path.join(work_dir(game), 'noise_' + time.strftime('%Y%m%d_%H%M%S'))
        shutil.move(orig, aside)
        say(f'the textures read by recipes that were later found to read noise are set aside in {aside} (you can delete that '
            'folder) - reading the disc again')
    if texlearn.drop_bad_recipes(game) and os.path.isdir(orig):
        say('the textures read with them were noise - reading the disc again without them')
        shutil.rmtree(orig, ignore_errors=True)
    os.makedirs(orig, exist_ok=True)
    seeded = os.path.join(work_dir(game), SEEDED)
    if pngs(orig) and not os.path.exists(seeded):
        n = merge_new(game, orig)
        files = disc_files(game)
        rs = os.path.join(work_dir(game), 'readers.sig')
        disc = set()
        if files and (not os.path.exists(rs) or open(rs).read() != READERS):
            before = len(pngs(orig))
            disc = builtin_read(files, orig, work_dir(game))
            if disc:
                say(f'+ {len(pngs(orig)) - before} textures from the disc archives (read by Sentinel itself)')
                drop_off_disc(game, orig, disc)
            open(rs, 'w').write(READERS)
        elif os.path.exists(os.path.join(work_dir(game), 'disc_names.txt')):
            disc = {l.strip() for l in open(os.path.join(work_dir(game), 'disc_names.txt'), encoding='utf-8')}
        if files:
            model_textures(files, orig, work_dir(game))
        if files and not disc and not os.path.exists(os.path.join(work_dir(game), 'model_read.txt')):


            import hashlib
            import texlearn
            sig = hashlib.sha1(''.join(sorted(texlearn.library().values())).encode()).hexdigest()
            sp = os.path.join(work_dir(game), 'library.sig')
            if os.path.exists(sp) and open(sp).read() != sig:
                before = len(pngs(orig))
                lib_extract(game, files, orig)
                if len(pngs(orig)) > before:
                    say(f'+ {len(pngs(orig)) - before} textures from texture formats learned since the last run')
            open(sp, 'w').write(sig)
        say(f'{len(pngs(orig))} textures known' + (f', {n} of them new from your play' if n else ''))
        return len(pngs(orig))
    try:
        os.remove(seeded)
    except OSError:
        pass
    files = disc_files(game)
    if files:
        say('reading the textures straight from the disc files ...')
        subprocess.run([hdtex.converter(), '--shpg', files, orig])
        disc = builtin_read(files, orig, work_dir(game))
        open(os.path.join(work_dir(game), 'readers.sig'), 'w').write(READERS)
        try:
            os.remove(os.path.join(work_dir(game), 'models.sig'))
        except OSError:
            pass
        n_mod = model_textures(files, orig, work_dir(game))
        import texlearn




        if n_mod and not disc:
            open(os.path.join(work_dir(game), 'model_read.txt'), 'w').write(str(n_mod))
            say('read by Sentinel\'s own model reader - no guessing of formats needed')
        n_lib = lib_extract(game, files, orig) if not disc and not n_mod else len(pngs(orig))
        if len(pngs(orig)) < 50 and len(texlearn.answers(texlearn.answers_dir(game))) >= texlearn.MIN_SAMPLES:
            say('few textures readable - learning this game\'s texture format from what its test runs showed ...')
            texlearn.auto(game, force=True)
            lib_extract(game, files, orig)
        if pngs(orig):
            import hashlib
            open(os.path.join(work_dir(game), 'library.sig'), 'w').write(
                hashlib.sha1(''.join(sorted(texlearn.library().values())).encode()).hexdigest())
            say(f'{len(pngs(orig))} textures read from the disc' + (f' ({n_lib} through learned formats)' if n_lib else ''))
            n = merge_new(game, orig)
            if n:
                say(f'+ {n} textures collected while playing')
            return len(pngs(orig))
        say('the disc files use a texture format Sentinel cannot read (yet) - playing the recordings instead')
    import sentinel_cli
    import hdmake
    recs = sentinel_cli.bench_recordings(game)
    if recs:
        say(f'collecting textures while {len(recs)} recording(s) replay (the game runs hidden) ...')
        hdmake.dump(game, orig, recs)
    n = merge_new(game, orig)
    if n:
        say(f'+ {n} textures collected while playing')
    if not pngs(orig):
        raise RuntimeError('no textures to work on yet: switch on "Collect new textures for the AI" in the HD textures '
                           'section and play, or record a session (the more places you visit, the more textures get an '
                           'HD version), then press the button again')
    return len(pngs(orig))


def upscaler():
    ""
    if os.environ.get('HDAUTO_UPSCALER'):
        return shlex.split(os.environ['HDAUTO_UPSCALER'], posix=not IS_WIN)
    d = os.path.join(ROOT, 'build', 'realesrgan')
    exe = os.path.join(d, 'realesrgan-ncnn-vulkan' + ('.exe' if IS_WIN else ''))
    if not os.path.exists(exe) and IS_WIN:
        try:
            from_bundle(d)
        except Exception as e:
            say(f'(the bundled upscaler could not be unpacked: {e} - downloading it instead)')
    if not os.path.exists(exe):
        url = os.environ.get('HDAUTO_URL') or RESR + RESR_ZIP.get(platform.system(), 'windows.zip')
        os.makedirs(d, exist_ok=True)
        z = os.path.join(d, 'download.zip')
        say(f'downloading the AI upscaler (Real-ESRGAN, about 45 MB, once) from {url}')
        try:
            with urllib.request.urlopen(url, timeout=60) as r, open(z, 'wb') as f:
                total, got, last = int(r.headers.get('Content-Length') or 0), 0, 0
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b); got += len(b)
                    if total and got * 10 // total != last:
                        last = got * 10 // total; say(f'download {got * 100 // total}%')
        except (OSError, http.client.HTTPException) as e:
            raise RuntimeError(f'could not download the upscaler ({e}) and "{BUNDLE}.001" is not in the Project Sentinel '
                               'folder - check the internet connection, or put the AI upscaler pieces that came with '
                               'Sentinel back into its folder')
        with zipfile.ZipFile(z) as zf:
            for m in zf.infolist():
                name = m.filename.replace('\\', '/')
                if m.is_dir() or '..' in name.split('/'):
                    continue
                parts = name.split('/')
                rel = '/'.join(parts[1:]) if len(parts) > 1 and parts[0].startswith('realesrgan') else name
                dst = os.path.join(d, *rel.split('/'))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with zf.open(m) as s, open(dst, 'wb') as o:
                    shutil.copyfileobj(s, o)
        os.remove(z)
        if not os.path.exists(exe):
            raise RuntimeError(f'the upscaler download did not contain {os.path.basename(exe)}')
        if not IS_WIN:
            os.chmod(exe, 0o755)
    return [exe, '-n', 'realesrgan-x4plus', '-s', '4', '-f', 'png']


def run_upscaler(cmd, src, dst, extra=()):
    ""
    n = len(pngs(src)); before = len(pngs(dst)); stop = threading.Event()

    def watch():
        last = -1
        while not stop.wait(5):
            k = len(pngs(dst)) - before
            if k != last:
                say(f'upscaled {k}/{n}'); last = k
    t = threading.Thread(target=watch, daemon=True); t.start()
    try:
        p = subprocess.run(cmd + ['-i', src, '-o', dst] + list(extra), capture_output=True, text=True, errors='replace')
    finally:
        stop.set(); t.join()
    if p.returncode and len(pngs(dst)) == before:
        tail = (p.stderr or p.stdout).strip().splitlines()[-3:]
        raise RuntimeError('the AI upscaler did not run: ' + ' | '.join(tail) + ' - it needs a graphics card with '
                           'Vulkan (any from about 2016 on); updating the graphics driver usually fixes this')
    return len(pngs(dst)) - before


def upscale(orig, hd, work, names=None):
    os.makedirs(hd, exist_ok=True)
    todo = os.path.join(work, 'todo')
    shutil.rmtree(todo, ignore_errors=True); os.makedirs(todo)
    have = set(pngs(hd)); miss = [f for f in (pngs(orig) if names is None else names) if f not in have]
    if not miss:
        say('every texture already has an HD version'); return
    for f in miss:
        shutil.copy(os.path.join(orig, f), os.path.join(todo, f))
    cmd = upscaler()
    say(f'upscaling {len(miss)} textures 4x with the AI upscaler (a few minutes on a modern graphics card) ...')
    t = time.time()
    run_upscaler(cmd, todo, hd)
    say(f'upscaled {len(miss)} textures in {time.time() - t:.0f} s')
    outlines(orig, hd, work, cmd, miss)
    art_pass(todo, work, cmd)
    shutil.rmtree(todo, ignore_errors=True)


ART_MODEL = 'realesrgan-x4plus-anime'


def with_model(cmd, model):
    ""
    c = list(cmd)
    if '-n' in c:
        c[c.index('-n') + 1] = model
    else:
        c += ['-n', model]
    return c


def art_pass(todo, work, cmd):
    ""

    import hdtex
    exe = hdtex.converter()
    r = subprocess.run([exe, '--textlike', todo], capture_output=True, text=True)
    names = [l.strip() for l in r.stdout.splitlines() if l.strip().startswith('tex1_')]
    if not names:
        return 0
    src, art = os.path.join(work, 'art_todo'), os.path.join(work, 'hd_art')
    shutil.rmtree(src, ignore_errors=True); os.makedirs(src); os.makedirs(art, exist_ok=True)
    for f in names:
        if not os.path.exists(os.path.join(art, f)):
            shutil.copy(os.path.join(todo, f), os.path.join(src, f))
    if pngs(src):
        say(f'{len(pngs(src))} text / menu textures: a second try with the model for drawn art ...')
        try:
            run_upscaler(with_model(cmd, ART_MODEL), src, art)
            ahd = os.path.join(work, 'alpha_hd')
            if os.path.isdir(ahd):
                subprocess.run([exe, '--alpha-merge', art, ahd], capture_output=True)
        except RuntimeError as e:
            say(f'(second model skipped: {e})')
    shutil.rmtree(src, ignore_errors=True)
    return len(names)


def outlines(orig, hd, work, cmd, names):
    ""

    import hdtex
    exe = hdtex.converter()
    src, ahd = os.path.join(work, 'alpha'), os.path.join(work, 'alpha_hd')
    shutil.rmtree(src, ignore_errors=True)
    tmp = os.path.join(work, 'alpha_new'); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    for f in names:
        shutil.copy(os.path.join(orig, f), os.path.join(tmp, f))
    subprocess.run([exe, '--alpha-split', tmp, src]); shutil.rmtree(tmp, ignore_errors=True)
    if pngs(src):
        say(f'sharpening the see-through edges of {len(pngs(src))} textures ...')
        os.makedirs(ahd, exist_ok=True)
        run_upscaler(cmd, src, ahd)
        subprocess.run([exe, '--alpha-merge', hd, ahd])
    shutil.rmtree(src, ignore_errors=True)


def black_list(report):
    try:
        return [l.split()[1] for l in open(report, encoding='utf-8') if l.startswith('KEEP ') and ' black output ' in l]
    except OSError:
        return []


def judge(orig, hd, pack, work=None):
    ""
    import hdtex
    shutil.rmtree(pack, ignore_errors=True)
    src = orig
    if work:
        src = os.path.join(work, 'judge_in')
        shutil.rmtree(src, ignore_errors=True)
        os.makedirs(src)
        for f in set(pngs(orig)) & set(pngs(hd)):
            try:
                os.link(os.path.join(orig, f), os.path.join(src, f))
            except OSError:
                shutil.copy(os.path.join(orig, f), os.path.join(src, f))
    art = os.path.join(work, 'hd_art') if work else ''
    subprocess.run([hdtex.converter(), '--judge', src, hd, pack] + ([art] if art and pngs(art) else []))
    if work:
        shutil.rmtree(src, ignore_errors=True)
    return os.path.join(pack, 'judge_report.txt')



ANY = (1 << 64) - 1


def parse_name(f):
    ""
    parts = (f[:-4] if f.endswith('.png') else f).split('_')
    try:
        if parts[0] != 'tex1':
            return None
        w, h = (int(x) for x in parts[1].split('x'))
        i = 2 + (parts[2] == 'm')
        tex = int(parts[i], 16)
        if len(parts) > i + 2 and (len(parts[i + 1]) == 16 or parts[i + 1] == '$'):
            tl = ANY if parts[i + 1] == '$' else int(parts[i + 1], 16)
            fmt = int(parts[i + 2])
        else:
            tl, fmt = 0, int(parts[i + 1])
        return (tex, tl, w, h, fmt)
    except (ValueError, IndexError):
        return None


def pack_keys(game):
    ""
    import hdtex
    import struct
    p = os.path.join(libpaths.game_dir(game, GAMES), hdtex.LAYERS['pack'], 'hdtex.idx')
    keys, scales = set(), []
    try:
        b = open(p, 'rb').read()
    except OSError:
        return keys, 0
    if b[:8] != b'SHDIDX1\x00':
        return keys, 0
    n = struct.unpack_from('<I', b, 8)[0]
    for i in range(n):
        tex, tl, ow, oh, fmt, codec, lv, fl, hw, hh = struct.unpack_from('<QQHHBBBBII', b, 12 + 64 * i)
        keys.add((tex, tl, ow, oh, fmt))
        if ow:
            scales.append(hw / ow)
    scales.sort()
    return keys, (scales[len(scales) // 2] if scales else 0)


def covered(name, keys):
    ""
    k = parse_name(name)
    if not k:
        return False
    tex, tl, w, h, fmt = k
    return k in keys or (fmt in (8, 9, 10) and (tex, ANY, w, h, fmt) in keys)


def region_mismatch(n_textures, n_in_pack):
    ""
    return n_textures >= 50 and n_in_pack * 50 < n_textures


def max_scale_for(s):
    ""
    for m in (1, 2, 4):
        if s <= m * 1.1:
            return m
    return 4


def tag_png(path):
    ""
    import struct
    import zlib
    try:
        b = open(path, 'rb').read()
    except OSError:
        return False
    if b[:8] != b'\x89PNG\r\n\x1a\n' or b'Sentinel AI' in b[:256]:
        return False
    n = struct.unpack('>I', b[8:12])[0]
    end = 8 + 12 + n
    data = b'Sentinel AI\x00' + (MODEL + ', judged by Sentinel').encode()
    chunk = struct.pack('>I', len(data)) + b'tEXt' + data + struct.pack('>I', zlib.crc32(b'tEXt' + data) & 0xffffffff)
    open(path, 'wb').write(b[:end] + chunk + b[end:])
    return True


def migrate_work(game):
    ""
    w = work_dir(game)
    j = os.path.join(w, JUDGED)
    if os.path.isdir(j) or not os.path.isdir(w):
        return
    for d in os.listdir(w):
        if d.endswith(' ' + OURS) and os.path.isdir(os.path.join(w, d)):
            os.replace(os.path.join(w, d), j)
            return


def has_ai_work(game):
    migrate_work(game)
    return bool(pngs(os.path.join(work_dir(game), JUDGED)))


def build_layers(game, quiet=True):
    ""

    import hdtex
    migrate_work(game)
    work = work_dir(game)
    judged = os.path.join(work, JUDGED)
    kept = pngs(judged)
    out = {'ai': 0, 'fill': 0}
    gdir = libpaths.game_dir(game, GAMES)
    if not kept:
        for k in ('ai', 'fill'):
            shutil.rmtree(os.path.join(gdir, hdtex.LAYERS[k]), ignore_errors=True)
        return out
    gid = hdtex.game_id(game) or game
    hdtex.convert_layer(game, judged, 'ai', f'{gid} HD textures {OURS} ({len(kept)} AI textures)', quiet=quiet)
    out['ai'] = len(kept)
    keys, scale = pack_keys(game)
    fill = os.path.join(work, 'fill')
    shutil.rmtree(fill, ignore_errors=True)
    gaps = [f for f in kept if not covered(f, keys)] if keys else []
    if not gaps:
        shutil.rmtree(os.path.join(gdir, hdtex.LAYERS['fill']), ignore_errors=True)
        if keys:
            say('the pack already has every texture the AI made - no AI fill needed')
        return out
    os.makedirs(fill)
    for f in gaps:
        try:
            os.link(os.path.join(judged, f), os.path.join(fill, f))
        except OSError:
            shutil.copy(os.path.join(judged, f), os.path.join(fill, f))
    ms = max_scale_for(scale)
    hdtex.convert_layer(game, fill, 'fill', f'AI fill: {len(gaps)} textures the pack lacks, at {ms}x like the pack ({OURS})',
                        quiet=quiet, extra=['--max-scale', str(ms)])
    shutil.rmtree(fill, ignore_errors=True)
    out['fill'] = len(gaps)
    say(f"AI fill: {len(gaps)} textures the pack does not have (at {ms}x, the pack's sharpness)")
    return out


def adopt(game, src):
    ""
    j = os.path.join(work_dir(game), JUDGED)
    os.makedirs(j, exist_ok=True)
    n = 0
    for dp, dn, fn in os.walk(src):
        for f in fn:
            if f.startswith('tex1_') and f.endswith('.png'):
                shutil.copy(os.path.join(dp, f), os.path.join(j, f))
                n += 1
    say(f'{n} AI textures taken over from the shared pack')
    return build_layers(game)


def drop_screen_pictures(game, orig, hd, judged):
    ""



    import hdmake
    n = 0
    for f in pngs(orig):
        if not hdmake.wanted(f):
            n += 1
            for d in (orig, hd, judged, os.path.join(work_dir(game), 'alpha_hd'), os.path.join(work_dir(game), 'hd_art')):
                try:
                    os.remove(os.path.join(d, f))
                except OSError:
                    pass
    for f in pngs(judged):
        if not hdmake.wanted(f):
            os.remove(os.path.join(judged, f))
    if n:
        say(f'{n} copies of the screen skipped (the game copies its picture into a texture for effects - not artwork)')
    return n


def drop_noise(game, orig, hd, judged):
    ""



    import hdtex
    if not pngs(orig):
        return 0
    try:
        r = subprocess.run([hdtex.converter(), '--noise', orig], capture_output=True, text=True, timeout=1800)
    except (OSError, subprocess.TimeoutExpired, RuntimeError):
        return 0
    names = [l.strip() for l in r.stdout.splitlines() if l.strip().startswith('tex1_')]
    if not names:
        return 0
    nd = os.path.join(work_dir(game), 'noise')
    os.makedirs(nd, exist_ok=True)
    for f in names:
        try:
            os.replace(os.path.join(orig, f), os.path.join(nd, f))
        except OSError:
            continue
        for d in (hd, judged, os.path.join(work_dir(game), 'alpha_hd'), os.path.join(work_dir(game), 'hd_art')):
            try:
                os.remove(os.path.join(d, f))
            except OSError:
                pass
    say(f'{len(names)} noise textures skipped (random-looking data, not artwork: the AI would only add time) - in hdauto/noise')
    return len(names)


def seen_first(game, names):
    ""



    import glob
    cover = {}
    for mj in glob.glob(os.path.join(libpaths.game_dir(game, GAMES), 'models', 'frame_*', 'model.json')):
        try:
            for k in (json.load(open(mj, encoding='utf-8')).get('tex_keys') or {}).values():
                key = (k['w'], k['h'], k['tex'])
                cover[key] = cover.get(key, 0.0) + float(k.get('cover', 0) or 0)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    try:
        played = {l.strip() for l in open(os.path.join(work_dir(game), 'played.txt'), encoding='utf-8')}
    except OSError:
        played = set()
    score = {}
    for f in names:
        p = parse_name(f)
        c = cover.get((p[2], p[3], f'{p[0]:016x}')) if p else None
        if c is not None:
            score[f] = 1.0 + c
        elif f in played:
            score[f] = 0.5
    return sorted(score, key=lambda f: (-score[f], f))


def run(game, everything=False, force=False):
    import hdtex
    if not os.path.isdir(libpaths.game_dir(game, GAMES)):
        raise RuntimeError(f'{game} is not built here')
    hdtex.migrate(game)
    migrate_work(game)
    work = work_dir(game)
    orig, hd, judged = os.path.join(work, 'orig'), os.path.join(work, 'hd'), os.path.join(work, JUDGED)
    t0 = time.time()
    hdtex.room_check(work, 1000, 'the AI textures')
    say(f'working in {work} (the originals, the upscaled and the kept textures; the game uses them from its hdtex_ai folder)')
    n = source(game, orig)
    n -= drop_screen_pictures(game, orig, hd, judged)
    n -= drop_noise(game, orig, hd, judged)
    if not n:
        raise RuntimeError('no textures found to upscale')
    keys, scale = pack_keys(game)
    names = pngs(orig)
    if keys and not everything:
        have = [f for f in names if covered(f, keys)]
        if region_mismatch(len(names), len(have)) and not force:
            raise RuntimeError(f'the HD pack of this game matches only {len(have)} of its {len(names)} textures - it is '
                               'probably for another version (region) of the game. Import the pack for this disc, or '
                               'run with --force to fill anyway')
        names = [f for f in names if not covered(f, keys)]
        say(f'{n} textures; the pack has {n - len(names)}, the AI fills the other {len(names)}')
    else:
        say(f'{n} textures to work on')
    if not names:
        for f in pngs(judged):
            if f not in set(pngs(orig)):
                os.remove(os.path.join(judged, f))
        build_layers(game)
        say(f'done: the pack already has all {n} textures - nothing for the AI to fill' + (' (earlier AI textures removed)' if keys else ''))
        return {'hd': len(pngs(judged)), 'total': n, 'fill': 0, 'report': ''}
    first = seen_first(game, names)
    if first and len(first) < len(names):
        say(f'first the {len(first)} textures you see most (in your 3D snapshots and your play), then the other {len(names) - len(first)}')
        upscale(orig, hd, work, first)
        judge(orig, hd, judged, work)
        if mark_kept(game, judged):
            build_layers(game)
            say(f'the {len(first)} most-seen textures are in the game now; the rest follow')
    upscale(orig, hd, work, names)
    rep = judge(orig, hd, judged, work)
    todo_set = set(names)
    blacks = [f for f in black_list(rep) if f in todo_set]
    if blacks and len(blacks) * 10 >= max(1, len(names)):
        say(f'{len(blacks)} upscaled pictures came out black - trying again in small pieces')
        todo = os.path.join(work, 'todo')
        shutil.rmtree(todo, ignore_errors=True)
        os.makedirs(todo)
        for f in blacks:
            shutil.copy(os.path.join(orig, f), os.path.join(todo, f))
            try:
                os.remove(os.path.join(hd, f))
            except OSError:
                pass
        run_upscaler(upscaler(), todo, hd, ['-t', '128'])
        outlines(orig, hd, work, upscaler() + ['-t', '128'], blacks)
        shutil.rmtree(todo, ignore_errors=True)
        rep = judge(orig, hd, judged, work)
        if len([f for f in black_list(rep) if f in todo_set]) * 10 >= max(1, len(names)):
            say('still black: this graphics card does not work with the AI upscaler (those textures keep the originals)')
    kept = mark_kept(game, judged)
    if not kept:
        raise RuntimeError(f'none of the upscaled textures was better than the original - nothing to add (see {rep})')
    lay = build_layers(game)
    summary = next((l.strip() for l in open(rep, encoding='utf-8') if l.startswith('summary:')), '')
    if keys:
        say(f'done in {(time.time() - t0) / 60:.1f} min: the pack keeps its {n - len(names)}, the AI adds {lay["fill"]} '
            f'({len(kept)} AI textures in all). {summary}')
    else:
        say(f'done in {(time.time() - t0) / 60:.1f} min: {len(kept)} of {n} textures are HD now. {summary}')
    return {'hd': len(kept), 'total': n, 'fill': lay['fill'], 'report': rep}


def mark_kept(game, judged):
    ""
    import hdtex
    kept = pngs(judged)
    for f in kept:
        tag_png(os.path.join(judged, f))
    gid = hdtex.game_id(game) or game
    json.dump({'made_by': 'Sentinel', 'tool': 'Make HD textures (AI)', 'model': MODEL, 'game': gid, 'kept': len(kept),
               'judge': JUDGE_V, 'when': time.strftime('%Y-%m-%d %H:%M')}, open(os.path.join(judged, 'sentinel_ai.json'), 'w'), indent=1)
    return kept


def judge_version(game):
    ""
    w = work_dir(game)
    if not (pngs(os.path.join(w, 'orig')) and pngs(os.path.join(w, 'hd'))):
        return None
    try:
        return int(json.load(open(os.path.join(w, JUDGED, 'sentinel_ai.json'), encoding='utf-8')).get('judge', 0))
    except (OSError, ValueError, TypeError):
        return 0


def rejudge(game, only_if_old=False):
    ""


    migrate_work(game)
    v = judge_version(game)
    if v is None:
        if only_if_old:
            return None
        raise RuntimeError('no AI textures made for this game yet - use "Make HD textures (AI)"')
    if only_if_old and v >= JUDGE_V:
        return None
    work = work_dir(game)
    t0 = time.time()
    say('judging the AI textures again (the grain the AI smoothed away goes back in) ...')
    rep = judge(os.path.join(work, 'orig'), os.path.join(work, 'hd'), os.path.join(work, JUDGED), work)
    kept = mark_kept(game, os.path.join(work, JUDGED))
    lay = build_layers(game)
    summary = next((l.strip() for l in open(rep, encoding='utf-8') if l.startswith('summary:')), '')
    say(f'done in {time.time() - t0:.0f} s: {len(kept)} AI textures. {summary}')
    return {'hd': len(kept), 'fill': lay['fill'], 'report': rep}


def readiness(game, orig_n=None, new_n=None):
    ""


    w = work_dir(game)
    known = (orig_n if orig_n is not None else len(pngs(os.path.join(w, 'orig')))) + (new_n if new_n is not None else new_count(game))
    try:
        import sentinel_cli
        recs = len(sentinel_cli.bench_recordings(game) or [])
    except Exception:
        recs = 0
    if known:
        return {'state': 'ready', 'known': known, 'recordings': recs,
                'text': f'ready - {known} of this game\'s textures are known, so Make HD textures (AI) has work to do'}
    if recs:
        return {'state': 'recordings', 'known': 0, 'recordings': recs,
                'text': f'ready - its textures will be read from the disc, or collected while your {recs} recording(s) replay hidden'}
    return {'state': 'disc_or_play', 'known': 0, 'recordings': 0,
            'text': 'Sentinel first tries to read the textures from the disc; if this game\'s format is not readable yet, switch on '
                    '"Collect new textures" below and play a few minutes (or record a session) - then it is ready'}


def status(game):
    ""
    migrate_work(game)
    w = work_dir(game)
    rep = os.path.join(w, JUDGED, 'judge_report.txt')
    orig = pngs(os.path.join(w, 'orig'))
    hd = set(pngs(os.path.join(w, 'hd')))
    new = new_count(game)
    keys, scale = pack_keys(game)
    gaps = [f for f in orig if not covered(f, keys)] if keys else orig
    return {'orig': len(orig), 'hd': len(hd), 'kept': len(pngs(os.path.join(w, JUDGED))),
            'gaps_todo': len([f for f in gaps if f not in hd]) if orig else None,
            'all_todo': len([f for f in orig if f not in hd]) if orig else None,
            'pack_scale': round(scale, 2), 'report': rep if os.path.exists(rep) else None, 'new': new,
            'ready': readiness(game, len(orig), new)}








GALLERY_SIG = 'gallery1'
GALLERY_RULES = [

    ('Image Gallery', re.compile(r'^slideshow[^/\\]*\.pak$', re.I), 'retro'),
]
GALLERY_MIN = 256
ART_BIG = 512
ART_BIG_MAX = 40


def disc_gallery(game, files=None):
    ""

    import hdtex
    files = files or disc_files(game)
    out = {}
    if not files or not os.path.isdir(files):
        return out
    for label, rx, reader in GALLERY_RULES:
        hits = [f for f in sorted(os.listdir(files)) if rx.match(f) and os.path.isfile(os.path.join(files, f))]
        if not hits:
            continue
        tmp = os.path.join(work_dir(game), 'gallery_read')
        shutil.rmtree(tmp, ignore_errors=True); os.makedirs(os.path.join(tmp, 'in'))
        try:
            for f in hits:
                try:
                    os.link(os.path.join(files, f), os.path.join(tmp, 'in', f))
                except OSError:
                    shutil.copyfile(os.path.join(files, f), os.path.join(tmp, 'in', f))
            if reader == 'retro':
                subprocess.run([hdtex.converter(), '--retro', os.path.join(tmp, 'in'), os.path.join(tmp, 'out')],
                               capture_output=True, text=True, timeout=1800)
            for n in pngs(os.path.join(tmp, 'out')):
                m = re.match(r'^tex1_(\d+)x(\d+)_', n)
                if not m or max(int(m.group(1)), int(m.group(2))) < GALLERY_MIN:
                    continue
                out.setdefault(n, label)
                o = os.path.join(work_dir(game), 'orig', n)
                if os.path.isdir(os.path.dirname(o)) and not os.path.exists(o):
                    shutil.copyfile(os.path.join(tmp, 'out', n), o)
        except (OSError, subprocess.SubprocessError, RuntimeError):
            pass
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return out


def biggest(names, limit=ART_BIG_MAX, side=ART_BIG):
    ""
    big = []
    for n in names:
        m = re.match(r'^tex1_(\d+)x(\d+)_', n)
        if m and max(int(m.group(1)), int(m.group(2))) >= side:
            big.append((-(int(m.group(1)) * int(m.group(2))), n))
    return [n for _, n in sorted(big)[:limit]]


def art_list(game):
    ""


    import hdtex
    orig = os.path.join(work_dir(game), 'orig')
    whole = []
    if os.path.isdir(orig) and pngs(orig):
        r = subprocess.run([hdtex.converter(), '--artlike', orig], capture_output=True, text=True)
        whole = [x.strip() for x in r.stdout.splitlines() if x.strip().startswith('tex1_')]
    gal = disc_gallery(game)
    names = sorted(gal) + [n for n in biggest(whole) if n not in gal]
    os.makedirs(work_dir(game), exist_ok=True)
    with open(os.path.join(work_dir(game), 'art.txt'), 'w', encoding='utf-8') as f:
        f.write(''.join(n + '\n' for n in names))
    with open(os.path.join(work_dir(game), 'gallery.txt'), 'w', encoding='utf-8') as f:
        f.write(''.join(f'{n}\t{gal[n]}\n' for n in sorted(gal)))
    with open(os.path.join(work_dir(game), 'art.sig'), 'w', encoding='utf-8') as f:
        f.write(GALLERY_SIG)
    return names


def collect(game):
    ""


    orig = os.path.join(work_dir(game), 'orig')
    n = source(game, orig)
    art = art_list(game)
    say(f'{n} textures, {len(art)} of them whole pictures (art)')
    return {'textures': n, 'art': len(art)}


def main():
    return main_args(sys.argv[1:])


def main_args(a):
    if '-h' in a or '--help' in a:
        print(__doc__); return 0
    if len(a) < 2 or a[0] not in ('run', 'status', 'layers', 'bundle', 'rejudge', 'collect'):
        print(__doc__); return 2
    try:
        if a[0] == 'bundle' and len(a) > 2:
            write_bundle(a[1], a[2]); return 0
        if a[0] == 'status':
            print(json.dumps(status(a[1]))); return 0
        if a[0] == 'rejudge':
            print(json.dumps(rejudge(a[1]))); return 0
        if a[0] == 'layers':
            print(json.dumps(build_layers(a[1], quiet=False))); return 0
        if a[0] == 'collect':
            print(json.dumps(collect(a[1]))); return 0
        run(a[1], everything='--all' in a, force='--force' in a)
        return 0
    except RuntimeError as e:
        print(f'[hdauto] stopped: {e}', flush=True)
        return 1


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
