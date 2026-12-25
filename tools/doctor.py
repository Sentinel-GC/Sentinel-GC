#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""


















import glob
import json
import os
import re
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)


def _read(p, n=400_000):
    try:
        with open(p, 'rb') as f:
            f.seek(max(0, os.path.getsize(p) - n))
            return f.read().decode('utf-8', errors='replace')
    except OSError:
        return ''


def _rt(s):
    m = re.search(r'rt:([0-9a-f]{7})', s or '')
    return m.group(1) if m else None


def _same_engine(built, inst):
    a, b = _rt(built), _rt(inst)
    return a == b if a and b else built == inst


def pc_info(games_dir):
    ""


    best, info = 0, {}
    for log in glob.glob(os.path.join(games_dir, '*', '*_log.txt')):
        t = _read(log)
        m = None
        for m in re.finditer(r'\[sys\] CPU (.*?), (\d+) logical cores, (\d+) MB RAM \| GPU (.*?) \((.*?)\), driver GL (\S+)', t):
            pass
        mt = os.path.getmtime(log)
        if m and mt > best:
            best = mt
            gl = re.match(r'(\d+)\.(\d+)', m.group(6))
            info = {'cpu': m.group(1).strip(), 'cores': int(m.group(2)), 'ram_mb': int(m.group(3)), 'gpu': m.group(4).strip(),
                    'vendor': m.group(5).strip(), 'gl': m.group(6), 'gl_ver': (int(gl.group(1)), int(gl.group(2))) if gl else None,
                    'from': os.path.basename(log), 'when': time.strftime('%Y-%m-%d %H:%M', time.localtime(mt))}
            tm = re.findall(r'\[irq\] interrupt timer: (.*)', t)
            info['timer'] = tm[-1].strip() if tm else ''
    return info


def summary(prog, engine):
    import sentinel_settings
    games_dir = os.path.join(engine, 'games')
    try:
        inst = open(os.path.join(engine, 'VERSION'), encoding='utf-8').read().strip()
    except OSError:
        inst = 'development tree'
    labels = {k: (l, {v: t for v, t in c}) for k, l, _, c in sentinel_settings.SETTINGS}
    out = {'engine': inst, 'pc': pc_info(games_dir), 'games': [], 'outbox': [], 'checks': []}
    chk = lambda level, text: out['checks'].append({'level': level, 'text': text})
    all_env = sentinel_settings.load_all(games_dir)
    name = lambda k, v: f'{labels[k][0]}: {labels[k][1].get(str(v), v)}'
    if all_env:
        chk('info', f'All games: {len(all_env)} engine setting(s) changed from the default ({"; ".join(name(k, v) for k, v in all_env.items())})')
    import libpaths
    for g, gd in libpaths.all_games(games_dir, prog):
        try:
            j = json.load(open(os.path.join(gd, 'game.json'), encoding='utf-8'))
        except (OSError, ValueError):
            continue
        title = j.get('short_title') or j.get('title') or g
        try:
            env = json.load(open(os.path.join(gd, 'env.json'), encoding='utf-8'))
            env = env if isinstance(env, dict) else {}
        except (OSError, ValueError):
            env = {}
        own = {k: str(v) for k, v in env.items() if k in labels and str(v) not in ('',)}
        changed = [name(k, v) if v != sentinel_settings.DEFAULT else f'{labels[k][0]}: engine default (all games differ)'
                   for k, v in own.items()]
        built = j.get('engine', '')
        e = {'game': g, 'title': title, 'built': j.get('built', ''), 'engine': built,
             'current': _same_engine(built, inst), 'exe': os.path.exists(j.get('exe', '')), 'changed': changed,
             'shadercache': os.path.exists(os.path.join(gd, 'shadercache.bin')),
             'reports': {n: p for n, p in (('pre-flight scan', os.path.join(gd, 'preflight.txt')),
                                           ('HD texture import', os.path.join(gd, 'hdtex', 'hdtex_report.txt')))
                         if os.path.exists(p)}}
        out['games'].append(e)
        if not e['exe']:
            chk('bad', f'{title}: the game program is missing - press Build (or Rebuild) on its card')
        elif not e['current']:
            chk('warn', f'{title}: built with an older engine - press Rebuild before playing or recording')
        if changed:
            chk('info', f'{title}: {len(changed)} engine setting(s) of its own ({"; ".join(changed)})')
    if not out['games']:
        chk('info', 'No game built yet - import a disc and press Build in the Library')
    pc = out['pc']
    if pc:
        if pc.get('gl_ver') and pc['gl_ver'] < (3, 3):
            chk('bad', f'graphics driver reports OpenGL {pc["gl"]} - the engine needs 3.3; update the graphics driver')
        if pc.get('timer') and 'high resolution' not in pc['timer']:
            chk('warn', f'interrupt timer: {pc["timer"]} (Windows 10 1803+ gives a precise one; games may stutter)')
    ob = os.path.join(prog, 'support', 'outbox')
    for d in sorted(os.listdir(ob)) if os.path.isdir(ob) else []:
        p = os.path.join(ob, d)
        if os.path.isdir(p):
            out['outbox'].append({'name': d, 'when': time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(p))),
                                  'mb': round(sum(os.path.getsize(os.path.join(p, f)) for f in os.listdir(p)) / 2**20, 1)})
    if out['outbox']:
        newest = max(out['outbox'], key=lambda x: x['when'])
        chk('info', f'{len(out["outbox"])} session(s) packed for the developer, newest {newest["name"]} ({newest["when"]}) - '
                    f'tell the developer "I sent {newest["name"].replace("_", " ")}"')
    if not [c for c in out['checks'] if c['level'] in ('bad', 'warn')]:
        chk('ok', 'Nothing wrong found: every built game uses the installed engine')
    return out


def text(s):
    L = [f'doctor: engine {s["engine"]}']
    pc = s['pc']
    L.append(f'  PC: {pc["gpu"]} ({pc["vendor"]}), OpenGL context {pc["gl"]}; {pc["cpu"]}, {pc["cores"]} threads, {pc["ram_mb"]} MB'
             + (f'; timer: {pc["timer"]}' if pc.get('timer') else '') + f'  (from {pc["from"]}, {pc["when"]})'
             if pc else '  PC: no game log with a [sys] line yet')
    for c in s['checks']:
        L.append(f'  [{c["level"].upper():4s}] {c["text"]}')
    return L


def _backup_files(backup_root, paths, reason=''):
    ""

    stamp = time.strftime('%Y%m%d-%H%M%S')
    name = f'config-backup-{stamp}' + (f'-{reason}' if reason else '')
    n = 1
    while os.path.exists(os.path.join(backup_root, name)):
        name = f'config-backup-{stamp}' + (f'-{reason}' if reason else '') + f'-{n}'; n += 1
    d = os.path.join(backup_root, name)
    os.makedirs(d)
    man = []
    for i, p in enumerate(paths):
        if os.path.isfile(p):
            f = f'{i:03d}_{os.path.basename(p)}'
            with open(p, 'rb') as a, open(os.path.join(d, f), 'wb') as b:
                b.write(a.read())
            man.append({'file': f, 'path': os.path.abspath(p)})
    json.dump({'made': stamp, 'reason': reason or 'reset', 'files': man}, open(os.path.join(d, 'manifest.json'), 'w', encoding='utf-8'), indent=1)
    return name


def reset_settings(games_dir, dry=False, backup_root=None, controls=False):
    import sentinel_settings
    import libpaths
    done, change = {}, []
    allp = os.path.join(games_dir, sentinel_settings.ALL_FILE)
    all_env = sentinel_settings.load_all(games_dir)
    if all_env:
        done['(all games)'] = sorted(all_env); change.append(allp)
    envs = []
    for p in sorted(os.path.join(d, 'env.json') for _, d in libpaths.all_games(games_dir) if os.path.exists(os.path.join(d, 'env.json'))):
        try:
            e = json.load(open(p, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if not isinstance(e, dict):
            continue
        gone = [k for k in e if k in sentinel_settings.KEYS]
        if gone:
            done[os.path.basename(os.path.dirname(p))] = gone; change.append(p); envs.append((p, e))
    ctl = []
    if controls:
        import sentinel_controls
        ctl = [p for p in [os.path.join(games_dir, sentinel_controls.ALL_FILE)] +
               [os.path.join(d, sentinel_controls.GAME_FILE) for _, d in libpaths.all_games(games_dir)] if os.path.isfile(p)]
        if ctl:
            done['(controls)'] = [libpaths.rel_name(p, games_dir) for p in ctl]; change += ctl
    if dry or not change:
        return done
    if backup_root:
        done['(backup)'] = [_backup_files(backup_root, change)]
    if all_env:
        import safefile; safefile.remove(allp)
    for p, e in envs:
        import safefile; safefile.write_json(p, {k: v for k, v in e.items() if k not in sentinel_settings.KEYS})
        for g in safefile.GENERATIONS:
            if os.path.exists(p + g): os.remove(p + g)
    for p in ctl:
        os.remove(p)
    return done


def config_backups(backup_root):
    out = []
    for d in sorted(glob.glob(os.path.join(backup_root, 'config-backup-*')), reverse=True):
        try:
            m = json.load(open(os.path.join(d, 'manifest.json'), encoding='utf-8'))
        except (OSError, ValueError):
            continue
        out.append({'name': os.path.basename(d), 'when': time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(d))),
                    'reason': m.get('reason', ''), 'files': len(m.get('files', []))})
    return out


def restore_config(backup_root, name):
    ""
    name = os.path.basename(name)
    d = os.path.join(backup_root, name)
    try:
        m = json.load(open(os.path.join(d, 'manifest.json'), encoding='utf-8'))
    except (OSError, ValueError):
        raise ValueError('no such settings backup')
    files = [x for x in m.get('files', []) if os.path.isfile(os.path.join(d, x['file'])) and os.path.isdir(os.path.dirname(x['path']))]
    if not files:
        raise ValueError('nothing in that backup can be put back (its game folders are gone)')
    _backup_files(backup_root, [x['path'] for x in files], 'before-restore')
    for x in files:
        with open(os.path.join(d, x['file']), 'rb') as a:
            data = a.read()
        tmp = x['path'] + '.new'
        open(tmp, 'wb').write(data)
        os.replace(tmp, x['path'])
    return [x['path'] for x in files]


def clear_shader_caches(games_dir, dry=False):
    import libpaths
    gone = sorted(os.path.join(d, 'shadercache.bin') for _, d in libpaths.all_games(games_dir) if os.path.exists(os.path.join(d, 'shadercache.bin')))
    if not dry:
        for p in gone:
            os.remove(p)
    return gone


def main():
    a = sys.argv[1:]
    if a and a[0] in ('-h', '--help'):
        print(__doc__); return 0
    engine = os.path.dirname(TOOLS)
    prog = a[0] if a else os.path.dirname(engine)
    import clierr
    clierr.need(prog)
    print('\n'.join(text(summary(prog, engine))))
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
