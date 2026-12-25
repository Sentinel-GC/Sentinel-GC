#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --plan env: -"""

















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, os, re, shutil, sys, time

import libpaths

GAMES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'games')
USES = ('orig', 'ai', 'pack', 'mine', 'try', 'smooth')
NAME = re.compile(r'^tex1_(\d+)x(\d+)_([0-9a-f]{16})(?:_([0-9a-f]{16}|\$))?_(\d+)\.png$')
MARK = '# gallery pick'


GD = None


def gd(game):
    return GD(game) if GD else libpaths.game_dir(game, GAMES)


def load(game):
    try:
        v = json.load(open(os.path.join(gd(game), 'hdpick.json'), encoding='utf-8'))
        return {k: x for k, x in v.items() if NAME.match(k) and isinstance(x, dict) and x.get('use') in USES} if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(game, P):
    p = os.path.join(gd(game), 'hdpick.json')
    tmp = p + '.tmp'
    json.dump(P, open(tmp, 'w', encoding='utf-8'), indent=1, sort_keys=True)
    os.replace(tmp, p)


def is_png(b):
    return isinstance(b, (bytes, bytearray)) and b[:8] == b'\x89PNG\r\n\x1a\n' and len(b) < 64 * 2 ** 20


def skip_line(name):
    ""
    m = NAME.match(name)
    tl = m.group(4) if m.group(4) and m.group(4) != '$' else '0'
    return f'{m.group(3)} {int(tl, 16):016x} {m.group(1)} {m.group(2)} {m.group(5)}'


def _write_skips(game, P):
    ""
    p = os.path.join(gd(game), 'hdtex_skip.txt')
    try:
        keep = [l for l in open(p, encoding='utf-8').read().splitlines() if not l.endswith(MARK)]
    except OSError:
        keep = []
    lines = keep + [f'{skip_line(n)}  {MARK}' for n, x in sorted(P.items()) if x['use'] == 'orig']
    if lines:
        open(p, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    elif os.path.exists(p):
        os.remove(p)


def rebuild(game, log=print):
    ""
    import hdtex
    src = os.path.join(gd(game), 'hdpick')
    pngs = [f for f in os.listdir(src) if NAME.match(f)] if os.path.isdir(src) else []
    if not pngs:
        shutil.rmtree(os.path.join(gd(game), hdtex.LAYERS['mine']), ignore_errors=True)
        return 0
    hdtex.convert_layer(game, src, 'mine', 'Your picks (Art from the disc)', quiet=True)
    return len(pngs)


def set_pick(game, name, use, picture=None, log=print):
    ""
    if not NAME.match(name) or use not in USES:
        raise ValueError(f'not a texture / choice: {name} {use}')
    src = os.path.join(gd(game), 'hdpick'); os.makedirs(src, exist_ok=True)
    dst = os.path.join(src, name)
    if use == 'orig':
        if os.path.exists(dst):
            os.remove(dst)
    elif use == 'ai':
        a = ai_file(game, name)
        if not a:
            raise ValueError('this texture has no AI version')
        shutil.copyfile(a, dst)
    elif use == 'try':
        a = os.path.join(gd(game), 'hdpick_try', name)
        if not os.path.isfile(a):
            raise ValueError('no retried version of this texture')
        shutil.copyfile(a, dst)
    else:
        if not is_png(picture):
            raise ValueError('the picture is not a PNG')
        open(dst, 'wb').write(picture)
    P = load(game); P[name] = {'use': use, 'at': time.strftime('%Y-%m-%d %H:%M')}
    _save(game, P); _write_skips(game, P)
    return rebuild(game, log)


def rebuild_try(game, log=print):
    ""

    import hdtex
    src = os.path.join(gd(game), 'hdpick_try')
    pngs = [f for f in os.listdir(src) if NAME.match(f)] if os.path.isdir(src) else []
    if not pngs:
        shutil.rmtree(os.path.join(gd(game), hdtex.LAYERS['try']), ignore_errors=True)
        return 0
    try:
        hdtex.convert_layer(game, src, 'try', 'Second AI (your retries)', quiet=True)
    except Exception as e:
        log(f'[hdpick] could not prepare the Second AI pictures for the model viewer ({e})'); return 0
    return len(pngs)


def retry(game, name, log=print, src='orig', png=None, model='second', scale=None):
    ""









    import hdauto, tempfile
    if model not in ('first', 'second'):
        raise ValueError('which AI: first or second')
    if scale not in (None, '2', '4'):
        raise ValueError('size: 2 or 4')
    if not NAME.match(name):
        raise ValueError('not a texture name')
    if src not in ('orig', 'pack', 'ai'):
        raise ValueError('retry from: orig, pack or ai')
    if src == 'orig':
        srcf = os.path.join(gd(game), 'hdauto', 'orig', name)
    elif src == 'ai':
        srcf = ai_file(game, name)
    else:
        srcf = None
    if src != 'pack' and not os.path.isfile(srcf):
        raise ValueError({'orig': 'the original picture of this texture is not there', 'ai': 'this texture has no AI picture yet'}[src])
    cmd = list(hdauto.upscaler())
    if '-n' in cmd and model == 'second':
        cmd[cmd.index('-n') + 1] = 'realesrgan-x4plus-anime'
    t = tempfile.mkdtemp(prefix='hdpick_try_')
    try:
        a, b = os.path.join(t, 'in'), os.path.join(t, 'out'); os.makedirs(a); os.makedirs(b)
        if src == 'pack':
            import base64
            raw = base64.b64decode(str(png or '').split(',', 1)[-1] or b'', validate=False)
            if not raw.startswith(b'\x89PNG'):
                raise ValueError('the HD pack\'s picture was not sent (still loading?)')
            open(os.path.join(a, name), 'wb').write(raw)
        else:
            shutil.copyfile(srcf, os.path.join(a, name))
        out = os.path.join(b, name)
        used = None
        for sc in ([scale] if scale else ['2', '4'] if src != 'orig' else ['4']):
            c2 = list(cmd); used = sc
            if '-s' in c2:
                c2[c2.index('-s') + 1] = sc
            p = __import__('subprocess').run(c2 + ['-i', a, '-o', b], capture_output=True, text=True, errors='replace', timeout=600)
            if os.path.isfile(out):
                break
        if not os.path.isfile(out):
            raise RuntimeError(f'the AI upscaler made nothing ({(p.stderr or p.stdout).strip()[-200:]})')



        d = os.path.join(gd(game), TRY_DIR[model]); os.makedirs(d, exist_ok=True)
        shutil.copyfile(out, os.path.join(d, name))
        open(os.path.join(d, name + '.src'), 'w').write(f'{src} {model} {used}')
    finally:
        shutil.rmtree(t, ignore_errors=True)
    if model == 'second':
        rebuild_try(game, log)
    else:
        _layers_again(game, log)
    return os.path.join(gd(game), TRY_DIR[model], name)


TRY_DIR = {'first': 'hdpick_try1', 'second': 'hdpick_try'}


def split_tries(game):
    ""

    d, d1 = os.path.join(gd(game), 'hdpick_try'), os.path.join(gd(game), 'hdpick_try1')
    if not os.path.isdir(d):
        return 0
    n = 0
    for f in os.listdir(d):
        if not f.endswith('.src') or not NAME.match(f[:-4]):
            continue
        try:
            sp = open(os.path.join(d, f), encoding='utf-8').read().split()
        except OSError:
            continue
        name = f[:-4]
        if len(sp) > 1 and sp[1] == 'first' and os.path.isfile(os.path.join(d, name)) and not os.path.exists(os.path.join(d1, name)):
            os.makedirs(d1, exist_ok=True)
            shutil.move(os.path.join(d, name), os.path.join(d1, name)); shutil.move(os.path.join(d, f), os.path.join(d1, f))
            n += 1
    return n


def ai_file(game, name):
    ""


    p = os.path.join(gd(game), 'hdpick_try1', name)
    if os.path.isfile(p):
        return p
    for d in ('judged', 'hd'):
        p = os.path.join(gd(game), 'hdauto', d, name)
        if os.path.isfile(p):
            return p
    return None


def clear(game, name, log=print):
    P = load(game)
    if P.pop(name, None) is None:
        return rebuild(game, log)
    try:
        os.remove(os.path.join(gd(game), 'hdpick', name))
    except OSError:
        pass
    _save(game, P); _write_skips(game, P)
    return rebuild(game, log)


def edits_dir(prog, game):
    return os.path.join(prog, 'Texture edits', game)


def export(prog, game, name, version, picture=None):
    ""
    if not NAME.match(name):
        raise ValueError('not a texture name')
    w = os.path.join(gd(game), 'hdauto')
    src = {'orig': os.path.join(w, 'orig', name), 'ai': ai_file(game, name) or os.path.join(w, 'judged', name),
           'mine': os.path.join(gd(game), 'hdpick', name), 'try': os.path.join(gd(game), 'hdpick_try', name)}.get(version)
    d = edits_dir(prog, game); os.makedirs(d, exist_ok=True)
    out = os.path.join(d, name)
    if src and os.path.isfile(src):
        shutil.copyfile(src, out)
    elif is_png(picture):
        open(out, 'wb').write(picture)
    else:
        raise ValueError(f'no {version} picture of this texture')
    stamps = _stamps(prog, game); stamps[name] = os.path.getmtime(out); _save_stamps(prog, game, stamps)
    return out


def _stamps(prog, game):
    try:
        return json.load(open(os.path.join(edits_dir(prog, game), '.exported.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _save_stamps(prog, game, s):
    json.dump(s, open(os.path.join(edits_dir(prog, game), '.exported.json'), 'w', encoding='utf-8'))


def edited(prog, game):
    ""
    d = edits_dir(prog, game)
    st = _stamps(prog, game)
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if NAME.match(f):
            t = os.path.getmtime(os.path.join(d, f))
            if f not in st or t > st[f] + 1:
                out.append(f)
    return out


def take_edits(prog, game, names=None, log=print):
    ""
    d = edits_dir(prog, game)
    todo = [n for n in edited(prog, game) if names is None or n in names]
    src = os.path.join(gd(game), 'hdpick'); os.makedirs(src, exist_ok=True)
    P = load(game); st = _stamps(prog, game)
    for n in todo:
        b = open(os.path.join(d, n), 'rb').read()
        if not is_png(b):
            continue
        open(os.path.join(src, n), 'wb').write(b)
        P[n] = {'use': 'mine', 'at': time.strftime('%Y-%m-%d %H:%M')}
        st[n] = os.path.getmtime(os.path.join(d, n))
    _save(game, P); _write_skips(game, P); _save_stamps(prog, game, st)
    rebuild(game, log)
    return todo








MIPS_FILES = (('hdauto', 'orig', 'texmips.txt'), ('hdauto', 'new', 'texmips.txt'), ('hdauto', 'texmips.txt'))


def texmips(game):
    ""
    out = {}
    for parts in MIPS_FILES:
        try:
            for line in open(os.path.join(gd(game), *parts), encoding='utf-8', errors='replace'):
                f = line.split()
                if len(f) == 2 and f[0].startswith('tex1_') and f[1] in ('0', '1'):
                    out.setdefault(f[0], set()).add(int(f[1]))
        except OSError:
            pass
    return out


def mip_name(name):
    ""
    return re.sub(r'^(tex1_\d+x\d+)_(?!m_)', r'\1_m_', name)


def dolphin_names(name, mips):
    ""
    base = name[:-4] if name.endswith('.png') else name
    ways = mips.get(base) or {0, 1}
    return [(mip_name(base) if w else base) + '.png' for w in sorted(ways)]


def save_pack(game, out, with_ai=True):
    ""


    import hdtex
    gid = hdtex.game_id(game) or 'GAME'
    d = os.path.join(out, gid); os.makedirs(d, exist_ok=True)
    P = load(game); n = 0; mips = texmips(game); both = 0

    def put(src, name):
        nonlocal both
        names = dolphin_names(name, mips)
        both += len(names) > 1
        for nm in names:
            shutil.copyfile(src, os.path.join(d, nm))
    for name, x in P.items():
        s = os.path.join(gd(game), 'hdpick', name)
        if x['use'] != 'orig' and os.path.isfile(s):
            put(s, name); n += 1
    ai = os.path.join(gd(game), 'hdauto', 'judged')
    if with_ai and os.path.isdir(ai):
        for f in os.listdir(ai):
            if NAME.match(f) and f not in P:
                put(os.path.join(ai, f), f); n += 1
    open(os.path.join(out, 'README.txt'), 'w', encoding='utf-8').write(
        f'Texture pack for {gid}, made with Project Sentinel\'s gallery ({time.strftime("%Y-%m-%d")}).\n'
        f'Copy the {gid} folder into Dolphin\'s Load\\Textures folder (or drop it on Sentinel\'s game card).\n'
        + ('Textures set to "keep the original" have no picture here, so the game\'s own shows for them. In Dolphin, use this pack\n'
           'on its own for them to stay original - another pack for this game in Load\\Textures would fill them in.\n'
           if any(x['use'] == 'orig' for x in P.values()) else '')
        + (f'{both} pictures are here twice, with and without "_m" in the name: Sentinel has not seen the game draw those\n'
           'textures yet, and Dolphin names a texture with "_m" when the game draws it with mipmaps - so it finds them either way.\n'
           if both else ''))
    return n


def replace_old_pack(out):
    ""


    import recycle
    old = [p for p in (out, out.rstrip('/\\') + '.zip') if os.path.exists(p)]
    if old:
        recycle.put(old)
    return old


def zip_pack(out):
    ""


    import zipfile
    z = out.rstrip('/\\') + '.zip'
    tmp = z + '.part'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_STORED) as zf:
        for root, _, files in os.walk(out):
            for f in sorted(files):
                p = os.path.join(root, f)
                zf.write(p, p[len(os.path.join(out, '')):].replace(os.sep, '/'),
                         compress_type=zipfile.ZIP_DEFLATED if f.endswith('.txt') else zipfile.ZIP_STORED)
    os.replace(tmp, z)
    return z


def cleanup_plan(game):
    ""





    out = []
    for name, x in sorted(load(game).items()):
        if x.get('use') == 'ai' and not os.path.isfile(os.path.join(gd(game), 'hdpick', name)):
            continue
        for p in (os.path.join(gd(game), 'hdauto', 'judged', name), os.path.join(gd(game), 'hdauto', 'hd', name),
                  os.path.join(gd(game), 'hdpick_try', name)):
            if os.path.isfile(p):
                out.append((name, p, os.path.getsize(p)))
    return out


def cleanup(game, log=print):
    ""

    import recycle
    plan = cleanup_plan(game)
    if not plan:
        return {'files': 0, 'bytes': 0, 'textures': 0}
    recycle.put([p for _, p, _ in plan])
    rec = os.path.join(gd(game), 'hdcleanup.json')
    old = []
    try:
        old = json.load(open(rec, encoding='utf-8')).get('files', [])
    except (OSError, ValueError):
        pass
    json.dump({'at': time.strftime('%Y-%m-%d %H:%M'), 'files': sorted(set(old) | {p for _, p, _ in plan})},
              open(rec, 'w', encoding='utf-8'), indent=1)
    _layers_again(game, log)
    return {'files': len(plan), 'bytes': sum(b for _, _, b in plan), 'textures': len({n for n, _, _ in plan})}


DELVER = {'ai': ('hdpick_try1', 'hdauto/judged', 'hdauto/hd'), 'try': ('hdpick_try',), 'mine': ('hdpick',)}


def delete_version(game, name, ver, log=print):
    ""



    import recycle
    if ver not in DELVER or not re.fullmatch(r'[\w.\-]+\.png', name or ''):
        raise ValueError('only a made version (AI, retried, yours) can be deleted')
    paths = [p for d in DELVER[ver] for p in [os.path.join(gd(game), *d.split('/'), name)] if os.path.isfile(p)]
    if not paths:
        return {'files': 0}
    keep_pick = load(game).get(name) if ver == 'mine' or (load(game).get(name) or {}).get('use') == ver else None
    recycle.put(paths)
    if (load(game).get(name) or {}).get('use') in (ver, 'ai' if ver == 'ai' else None) or ver == 'mine':
        clear(game, name, log)
    rec = os.path.join(gd(game), 'hdcleanup.json')
    try:
        old = json.load(open(rec, encoding='utf-8')).get('files', [])
    except (OSError, ValueError):
        old = []
    try:
        oldp = json.load(open(rec, encoding='utf-8')).get('picks', {})
    except (OSError, ValueError):
        oldp = {}
    if keep_pick:
        oldp[name] = keep_pick
    json.dump({'at': time.strftime('%Y-%m-%d %H:%M'), 'files': sorted(set(old) | set(paths)), 'picks': oldp}, open(rec, 'w', encoding='utf-8'), indent=1)
    _layers_again(game, log)
    if ver == 'try':
        rebuild_try(game, log)
    return {'files': len(paths)}


def cleanup_restore(game, log=print):
    ""
    import recycle
    rec = os.path.join(gd(game), 'hdcleanup.json')
    try:
        j_ = json.load(open(rec, encoding='utf-8')); files = j_.get('files', []); picks = j_.get('picks', {}) or {}
    except (OSError, ValueError):
        return {'back': 0, 'missing': 0}
    back = recycle.restore(files)
    left = [p for p in files if p not in back and not os.path.isfile(p)]
    again = {n: pk for n, pk in picks.items() if any(os.path.basename(p) == n and p in back for p in files)}
    if again:
        P = load(game); P.update(again); _save(game, P); _write_skips(game, P); rebuild(game, log)
    lp = {n: pk for n, pk in picks.items() if n not in again}
    if left:
        json.dump({'at': time.strftime('%Y-%m-%d %H:%M'), 'files': left, 'picks': lp}, open(rec, 'w', encoding='utf-8'), indent=1)
    else:
        os.remove(rec)
    if back:
        _layers_again(game, log)
    return {'back': len(back), 'missing': len(left)}


def cleanup_waiting(game):
    ""
    try:
        return len(json.load(open(os.path.join(gd(game), 'hdcleanup.json'), encoding='utf-8')).get('files', []))
    except (OSError, ValueError):
        return 0


def _layers_again(game, log):
    ""
    try:
        import hdauto
        hdauto.build_layers(game)
    except Exception as e:
        log(f'[hdpick] could not build the AI layers again ({e})')


def main(a):
    if len(a) >= 2 and a[0] == 'list':
        for n, x in sorted(load(a[1]).items()):
            print(f'{x["use"]:5s} {n}')
        return 0
    if len(a) >= 4 and a[0] == 'set':
        pic = open(a[4], 'rb').read() if len(a) > 4 else None
        print(f'{set_pick(a[1], a[2], a[3], pic)} picture(s) in the picks layer'); return 0
    if len(a) >= 3 and a[0] == 'clear':
        clear(a[1], a[2]); return 0
    if len(a) >= 2 and a[0] == 'cleanup':
        if '--plan' in a:
            for n, p, b in cleanup_plan(a[1]):
                print(f'{b:9d} {p}')
            return 0
        print(cleanup(a[1])); return 0
    if len(a) >= 2 and a[0] == 'restore':
        print(cleanup_restore(a[1])); return 0
    if len(a) >= 3 and a[0] == 'pack':
        print(f'{save_pack(a[1], a[2])} pictures in {a[2]}'); return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
