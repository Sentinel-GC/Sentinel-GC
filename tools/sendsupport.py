#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --imports --program --uploads env: -"""















import json
import os
import re
import shutil
import sys
import tempfile
import time
import zipfile

ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths
PART_MB = int(os.environ.get('SENDSUPPORT_PART_MB', 380))
SPLIT_MB = int(os.environ.get('SENDSUPPORT_SPLIT_MB', 400))
STORED = ('.arc', '.afs', '.olk', '.rel', '.thp', '.adp', '.ast', '.aw', '.dol', '.lz', '.szs', '.qoi', '.bnr', '.gcm')


def newest_run(rd):
    runs = [f[:-4] for f in os.listdir(rd) if re.match(r'(run|auto)\d+\.rec$', f)] if os.path.isdir(rd) else []
    return max(runs, key=lambda r: os.path.getmtime(os.path.join(rd, r + '.rec'))) if runs else None


def dvd_names_not_listed(log_text, paths, files_dir):
    ""



    listed = {p.rsplit('/', 1)[-1].lower() for p in paths}
    names = {n for n in re.findall(r'^\[dvd\] read (\S+) \+', log_text, re.M) if n.lower() not in listed}
    if not names or not os.path.isdir(files_dir):
        return []
    want, extra = {n.lower() for n in names}, []
    for root, _dirs, fs in os.walk(files_dir):
        for f in fs:
            if f.lower() in want:
                extra.append(os.path.relpath(os.path.join(root, f), files_dir).replace(os.sep, '/'))
    return sorted(extra)


TEXMARK_SESSIONS = 5


def texmark_sessions(gd, keep=TEXMARK_SESSIONS):
    ""

    td = os.path.join(gd, 'texmarks')
    ds = sorted((d for d in os.listdir(td) if os.path.isdir(os.path.join(td, d))), reverse=True) if os.path.isdir(td) else []
    return [(d, os.path.join(td, d)) for d in ds[:keep]]


def pack(game, run=None, program=None, out_root=None, note=''):
    program = program or os.path.dirname(ENGINE)
    gd = libpaths.game_dir(game, os.path.join(ENGINE, 'games'))
    rd = os.path.join(gd, 'recordings')
    run = run or newest_run(rd)
    if not run or not os.path.exists(os.path.join(rd, run + '.rec')):
        print(f'  No recording of {game} yet: use "Test session for the developer" first.')
        return None
    L = json.load(open(os.path.join(gd, 'launch.json'), encoding='utf-8'))
    files_dir = L['args'][-1] if L.get('args') else ''
    disc_dir = os.path.dirname(files_dir.rstrip('\\/'))
    pc_import = os.path.basename(disc_dir)
    out = os.path.join(out_root or os.path.join(program, 'support', 'outbox'), f'{game}_{run}')
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    zpath = os.path.join(out, 'bundle.zip')
    entries = []

    def add(zf, src, arc):
        if os.path.isfile(src):
            comp = zipfile.ZIP_STORED if src.lower().endswith(STORED) else zipfile.ZIP_DEFLATED
            zf.write(src, arc, compress_type=comp)
            entries.append((arc, os.path.getsize(src)))

    log = os.path.join(rd, run + '_log.txt')
    paths, missing = [], []
    if os.path.exists(log):
        m = re.search(r'\[stats\] file paths read \(\d+, separated by \|\): (.*)', open(log, encoding='utf-8', errors='replace').read())
        if m:
            paths = [p.strip() for p in m.group(1).split('|') if p.strip()]
        paths += dvd_names_not_listed(open(log, encoding='utf-8', errors='replace').read(), paths, files_dir)
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        for f in sorted(os.listdir(rd)):
            if f == run + '.rec' or f.startswith(run + '.rec.') or f.startswith(run + '_log'):
                add(zf, os.path.join(rd, f), f'game/{game}/recordings/{f}')
        sd = os.path.join(rd, run + '_shots')
        for f in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
            add(zf, os.path.join(sd, f), f'game/{game}/recordings/{run}_shots/{f}')
        for arc_dir, src_dir in texmark_sessions(gd):
            for root, _ds, fs in os.walk(src_dir):
                for f in sorted(fs):
                    rel = os.path.relpath(os.path.join(root, f), src_dir).replace(os.sep, '/')
                    add(zf, os.path.join(root, f), f'game/{game}/texmarks/{arc_dir}/{rel}')
        for f in ('preflight.txt', 'preflight.json', 'scanrun.txt', 'scanrun.json', 'env.json'):
            add(zf, os.path.join(gd, f), f'game/{game}/{f}')
        for f in ('report.txt', 'menumusic.json'):
            add(zf, os.path.join(gd, 'menumusic', f), f'game/{game}/menumusic/{f}')
        for f in sorted(os.listdir(gd)) if os.path.isdir(gd) else []:
            if f.endswith('.exe.syms'):
                add(zf, os.path.join(gd, f), f'game/{game}/{f}')
        for f in ('last_run.txt', 'status.txt', 'scan_scorecard.jsonl', 'bench.txt', 'menumusic.txt', 'enginepaths_pc.json', 'engine_functions_pc.json', 'replaycheck.txt', 'replaycheck.json'):
            add(zf, os.path.join(program, 'support', f), f'support/{f}')
        sysd = os.path.join(disc_dir, 'sys')
        for f in sorted(os.listdir(sysd)) if os.path.isdir(sysd) else []:
            add(zf, os.path.join(sysd, f), f'import/{pc_import}/sys/{f}')
        for p in paths:
            src = os.path.join(files_dir, *p.split('/'))
            if os.path.isfile(src):
                add(zf, src, f'import/{pc_import}/files/{p}')
            else:
                missing.append(p)
        info = {'game': game, 'run': run, 'pc_import': pc_import, 'created': time.strftime('%Y-%m-%d %H:%M:%S'),
                'disc_files': len(paths) - len(missing), 'disc_files_missing': missing,
                'note': '' if paths else 'the log has no "file paths read" line (older engine): no disc files included',
                'user_note': (note or '').strip()[:300]}
        zf.writestr('bundle.json', json.dumps(info, indent=1))
    total = os.path.getsize(zpath)
    lim = PART_MB * 1024 * 1024
    if total > SPLIT_MB * 1024 * 1024:
        k = 0
        with open(zpath, 'rb') as fi:
            while True:
                b = fi.read(lim)
                if not b:
                    break
                open(f'{zpath}.part{k:02d}', 'wb').write(b)
                k += 1
        open(zpath + '.sizes', 'w').write(f'{total} {k}\n')
        os.remove(zpath)
    with open(os.path.join(out, 'README.txt'), 'w', encoding='utf-8') as f:
        f.write(f'Session for the developer: {game} {run}, {len(entries)} files, {total / 1e6:.1f} MB.\n'
                f'Tell the developer: "I sent {game} {run}" (it is in Project Sentinel\\support\\outbox\\{game}_{run}).\n')
    print(f'  packed {game} {run}: {len(entries)} files ({len(paths) - len(missing)} disc files the session read), '
          f'{total / 1e6:.1f} MB -> {out}')
    print(f'  Tell the developer: "I sent {game} {run}".')
    return out


def unpack(staged, uploads='work/Desktop/Project Sentinel', imports='/home/user/import'):
    tmp = tempfile.mkdtemp(prefix='sendsupport_')
    z = os.path.join(staged, 'bundle.zip')
    sizes = z + '.sizes'
    if os.path.exists(sizes):
        total, k = map(int, open(sizes).read().split())
        z = os.path.join(tmp, 'bundle.zip')
        with open(z, 'wb') as fo:
            for i in range(k):
                fo.write(open(f'{os.path.join(staged, "bundle.zip")}.part{i:02d}', 'rb').read())
        if os.path.getsize(z) != total:
            raise SystemExit(f'sendsupport: joined bundle is {os.path.getsize(z)} bytes, want {total} - a part is missing or short')
    sys.path.insert(0, os.path.join(ENGINE, 'tools'))
    import gamelist
    with zipfile.ZipFile(z) as zf:
        info = json.loads(zf.read('bundle.json'))
        imp = next((g['import'] for g in gamelist.games() if g.get('pc_import') == info['pc_import']), None)
        n = {'game': 0, 'support': 0, 'disc': 0}
        for e in zf.infolist():
            name = e.filename
            if name == 'bundle.json' or name.endswith('/'):
                continue
            parts = name.split('/')
            if parts[0] == 'game':
                dst = os.path.join(uploads, 'engine', 'games', *parts[1:]); n['game'] += 1
            elif parts[0] == 'support':
                dst = os.path.join(uploads, 'support', *parts[1:]); n['support'] += 1
            elif parts[0] == 'import':
                if not imp:
                    dst = os.path.join(uploads, 'import', *parts[1:])
                else:
                    dst = os.path.join(imports, imp, *parts[2:])
                n['disc'] += 1
            else:
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with zf.open(e) as fi, open(dst, 'wb') as fo:
                shutil.copyfileobj(fi, fo)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f'sendsupport: {info["game"]} {info["run"]} ({info["created"]}): {n["game"]} session files, {n["support"]} support files, '
          f'{n["disc"]} disc files -> ' + (f'{imports}/{imp}' if imp else f'{uploads}/import (new game: not in config/games.json)'))
    if info.get('disc_files_missing'):
        print(f'  disc files the session read but the PC import lacks: {", ".join(info["disc_files_missing"][:10])}')
    if info.get('note'):
        print('  note: ' + info['note'])
    if info.get('user_note'):
        print(f'  THE PLAYER SAYS: "{info["user_note"]}"')
    print(f'next: python3 tools/intake.py analyse {info["game"]} {info["run"]}')
    return info


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
    pos = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or not a[i - 1].startswith('--'))]
    if a[0] == 'pack' and len(pos) >= 2:
        return 0 if pack(pos[1], pos[2] if len(pos) > 2 else None, opt('--program')) else 1
    if a[0] == 'unpack' and len(pos) >= 2:
        unpack(pos[1], opt('--uploads') or 'work/Desktop/Project Sentinel', opt('--imports') or '/home/user/import')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
