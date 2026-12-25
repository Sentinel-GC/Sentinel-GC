#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --folder --json --top --update env: -"""















import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.path.join(ROOT, 'games')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths


def game_dir(game):
    d = libpaths.game_dir(game, GAMES)
    if os.path.isdir(d):
        return d
    try:
        for g in json.load(open(os.path.join(ROOT, 'config', 'games.json')))['games']:
            if game in (g.get('pc'), g.get('cloud')):
                for n in (g.get('cloud'), g.get('pc')):
                    if n and os.path.isdir(libpaths.game_dir(n, GAMES)):
                        return libpaths.game_dir(n, GAMES)
    except (OSError, ValueError, KeyError):
        pass
    return d


def disc_files(gdir):
    ""
    imp = None
    for p in (os.path.join(gdir, 'game.json'),):
        if os.path.exists(p):
            imp = json.load(open(p)).get('import_dir')
    if not imp:
        try:
            L = json.load(open(os.path.join(gdir, 'launch.json')))
            fd = next((a for a in L['args'] if os.path.basename(a.rstrip('/\\')) == 'files'), None)
            imp = os.path.dirname(fd.rstrip('/\\')) if fd else None
        except (OSError, ValueError, KeyError):
            pass
    out = {}
    man = os.path.join(imp, 'manifest.txt') if imp else None
    if man and os.path.exists(man):
        for line in open(man, errors='replace'):
            m = re.match(r'\s*[0-9a-f]{8}\s+(\d+)\s+files/(.+?)\s*$', line)
            if m:
                out[m.group(2)] = int(m.group(1))
    elif imp and os.path.isdir(os.path.join(imp, 'files')):
        base = os.path.join(imp, 'files')
        for dp, _, fs in os.walk(base):
            for f in fs:
                p = os.path.join(dp, f)
                out[os.path.relpath(p, base).replace(os.sep, '/')] = os.path.getsize(p)
    return out


def files_in_log(path):
    seen = set()
    for line in open(path, errors='replace'):
        if line.startswith('[stats] file paths read'):
            seen.update(x.strip() for x in line.split(':', 1)[1].split('|') if x.strip())
    return seen


def folder(p, depth=2, flat=frozenset()):
    parts = p.split('/')[:-1]
    f = '/'.join(parts[:depth]) or '(disc root)'
    if f in flat:
        m = re.match(r'([A-Za-z]{2})', p.split('/')[-1])
        return f + '/' + (m.group(1) + '*' if m else '*')
    return f


def analyse(game, logs=None, update=False):
    gdir = game_dir(game)
    found = sorted(glob.glob(os.path.join(gdir, 'recordings', '*_log.txt')) + glob.glob(os.path.join(gdir, '*_log.txt')))
    if not logs or (update and not os.path.exists(os.path.join(gdir, 'coverage.json'))):
        logs = list(logs or []) + [x for x in found if x not in (logs or [])]
    seen = set()
    for lg in logs:
        if os.path.exists(lg):
            seen |= files_in_log(lg)
    cj = os.path.join(gdir, 'coverage.json')
    old = json.load(open(cj)) if os.path.exists(cj) else {'files': [], 'sessions': 0}
    allseen = set(old.get('files', [])) | seen
    if update and os.path.isdir(gdir):
        json.dump({'_doc': 'disc files ever loaded in a session (tools/playcoverage.py; runreport adds each session)',
                   'files': sorted(allseen), 'sessions': old.get('sessions', 0) + len(logs)}, open(cj, 'w'), indent=0)
    disc = disc_files(gdir)
    low = {k.lower(): k for k in disc}
    seen_disc = {low[s.lower()] for s in allseen if s.lower() in low}
    groups, cnt = {}, {}
    for p in disc:
        cnt[folder(p)] = cnt.get(folder(p), 0) + 1
    flat = frozenset(f for f, n in cnt.items() if n > 300 or (f == '(disc root)' and n > 60))
    for p, sz in disc.items():
        g = groups.setdefault(folder(p, flat=flat), [0, 0, 0, 0])
        g[0] += 1; g[2] += sz
        if p in seen_disc:
            g[1] += 1; g[3] += sz
    return {'game': game, 'logs': len(logs), 'disc_files': len(disc), 'disc_bytes': sum(disc.values()),
            'seen_files': len(seen_disc), 'seen_bytes': sum(disc[p] for p in seen_disc), 'groups': groups,
            'unknown': sorted(s for s in allseen if s.lower() not in low)[:20], 'sessions': old.get('sessions', 0),
            'seen': sorted(seen_disc), 'disc': disc}


def text(r, top=12):
    L = []
    if not r['disc_files']:
        return [f'playcoverage: {r["game"]}: no disc file list (import manifest.txt / files folder not found)']
    pf = 100.0 * r['seen_files'] / r['disc_files']
    pb = 100.0 * r['seen_bytes'] / max(1, r['disc_bytes'])
    L.append(f'playcoverage: {r["game"]}: {r["seen_files"]} of {r["disc_files"]} disc files ever loaded ({pf:.0f} %), '
             f'{r["seen_bytes"] >> 20} of {r["disc_bytes"] >> 20} MB ({pb:.0f} %) - from {r["logs"]} log(s) + earlier sessions')
    never = sorted(((g, v) for g, v in r['groups'].items() if v[1] == 0), key=lambda x: -x[1][2])
    part = sorted(((g, v) for g, v in r['groups'].items() if 0 < v[1] < v[0]), key=lambda x: -(x[1][2] - x[1][3]))
    if never:
        L.append(f'  never loaded ({len(never)} folders): ' + '; '.join(f'{g} ({v[0]} files, {v[2] >> 20} MB)' for g, v in never[:top]))
    if part:
        L.append('  partly loaded: ' + '; '.join(f'{g} ({v[1]}/{v[0]} files)' for g, v in part[:top]))
    return L


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    top = int(a[a.index('--top') + 1]) if '--top' in a else 12
    logs = [x for i, x in enumerate(a[1:], 1) if not x.startswith('--') and a[i - 1] not in ('--top', '--folder')]
    for x in logs:
        if not os.path.isfile(x):
            sys.stderr.write(f'playcoverage: error: No such file or directory: {x}\n'); return 1
    r = analyse(a[0], logs, update='--update' in a)
    if not r.get('disc'):
        sys.stderr.write(f'playcoverage: error: {a[0]}: no disc file list (not ported here, or its import has no manifest)\n')
        return 1
    if '--folder' in a:
        f = a[a.index('--folder') + 1]
        for p in sorted(r['disc']):
            if p.startswith(f.rstrip('/') + '/') or (f == '(disc root)' and '/' not in p):
                print(f'  {"loaded" if p in r["seen"] else "never "}  {p}  ({r["disc"][p] >> 10} KB)')
        return 0
    r = {k: v for k, v in r.items() if k not in ('seen', 'disc')}
    if '--json' in a:
        print(json.dumps(r, indent=1))
    else:
        print('\n'.join(text(r, top)))
    return 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
