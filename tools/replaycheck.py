#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""


























import json
import os
import re
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
SESSIONS = int(os.environ.get('REPLAYCHECK_SESSIONS', '2') or 2)
SECONDS = int(os.environ.get('REPLAYCHECK_SECONDS', '120') or 120)
END = 10 ** 9


def parse(text):
    ""
    out = {'result': 'FAILED', 'field': 0, 'why': '', 'engine': ''}
    m = re.search(r'^\[replay\]   this exe:\s*(.+)$', text, re.M)
    if m:
        out['engine'] = m.group(1).split(' | ')[0].strip()[:90]
    m = re.search(r'^\[replay\]   recording:\s*(.+)$', text, re.M)
    if m:
        out['rec_engine'] = m.group(1).split(' | ')[0].strip()[:90]
    d = re.search(r'^\[replay\] DIVERGED:? (.*?) at VI field (\d+)', text, re.M)
    if d:
        out.update(result='DIVERGED', field=int(d.group(2)), why=d.group(1)[:160])
        return out
    if '[replay] END of recording' in text:
        out.update(result='END', field=END)
        return out
    ok = [int(x) for x in re.findall(r'^\[replay\] field (\d+) matches the recording', text, re.M)]
    if ok:
        out.update(result='FAILED', field=max(ok), why='the replay stopped without END or DIVERGED')
    else:
        out['why'] = 'no replay output'
    return out


def verdict(old, new):
    ""
    if old is None:
        return 'first'
    if new == old:
        return 'same'
    return 'EARLIER' if new < old else 'later'


def pick(recs, n=SESSIONS):
    ""
    return [r for r in recs if not re.search(r'\.seg\d+$', r)][:max(1, n)]


def store(prog):
    return os.path.join(prog, 'support', 'replaycheck.json')


def load(path):
    try:
        d = json.load(open(path, encoding='utf-8'))
        if isinstance(d.get('recordings'), dict):
            return d
    except (OSError, ValueError, AttributeError):
        pass
    return {'_doc': 'tools/replaycheck.py: every kept session replayed after each update - how far it matched', 'recordings': {}}


def judge(d, key, run):
    ""
    runs = d['recordings'].setdefault(key, [])
    prev = next((r for r in reversed(runs) if r.get('engine') != run.get('engine') and r.get('result') != 'FAILED'), None)
    old = prev['field'] if prev else None
    if old is None and run.get('rec_engine') and run.get('engine') and run['rec_engine'] != run['engine']:
        old = END
    if run['result'] == 'FAILED':
        v = 'FAILED'
    else:
        v = verdict(old, run['field'])
    run['verdict'] = v
    runs.append(run)
    del runs[:-12]
    return v


def check(games, prog, recordings_of, run_replay, log_dir):
    ""

    path = store(prog)
    d = load(path)
    out = {}
    os.makedirs(log_dir, exist_ok=True)
    for g in games:
        for rec in pick(recordings_of(g)):
            name = os.path.basename(rec)
            log = os.path.join(log_dir, f'replaycheck_{g}_{name}.txt')
            t0 = time.time()
            try:
                text = run_replay(g, rec, log)
            except Exception as e:
                text = f'[replaycheck] could not run: {e}'
            run = parse(text)
            run.update(time=time.strftime('%Y-%m-%d %H:%M'), secs=round(time.time() - t0, 1),
                       mtime=int(os.path.getmtime(rec)) if os.path.exists(rec) else 0)
            v = judge(d, f'{g}/{name}', run)
            out.setdefault(g, []).append((name, v, run))
            print(f'[replaycheck] {g} {name}: {v} ({show(run)})', flush=True)
    d['last'] = {'time': time.strftime('%Y-%m-%d %H:%M'), 'games': sorted(out)}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    json.dump(d, open(tmp, 'w', encoding='utf-8'), indent=1)
    os.replace(tmp, path)
    open(os.path.join(prog, 'support', 'replaycheck.txt'), 'w', encoding='utf-8').write(report_text(d))
    return out


def show(run):
    if run['result'] == 'END':
        return 'matched to the end'
    if run['result'] == 'DIVERGED':
        return f'left the recording at {run["field"] / 60:.0f} s (field {run["field"]}): {run["why"]}'
    return f'could not replay: {run["why"] or "?"}'


def report_text(d):
    last = d.get('last', {})
    lines = [f'=== Replay check of your own sessions ({last.get("time", "?")}; tools/replaycheck.py) ===',
             'same = plays back exactly as before; EARLIER = this update changed how the game runs there; later = closer to how it ran',
             '']
    bad = []
    for key, runs in sorted(d['recordings'].items()):
        if not runs or key.split('/')[0] not in last.get('games', []):
            continue
        r = runs[-1]
        lines.append(f'  {key:44s} {r.get("verdict", "?"):8s} {show(r)}  [{r.get("engine", "")}]')
        if r.get('verdict') in ('EARLIER', 'FAILED'):
            bad.append(key)
    lines += ['', f'{len(bad)} to look at: {", ".join(bad)}' if bad else 'nothing to look at: every replayed session matched at least as far as before']
    return '\n'.join(lines) + '\n'


def main(a):
    if a[:1] == ['verdict'] and len(a) == 3:
        f = lambda x: END if x == 'END' else int(x)
        print(verdict(None if a[1] == 'none' else f(a[1]), f(a[2])))
        return 0
    if a[:1] == ['parse'] and len(a) == 2:
        print(json.dumps(parse(open(a[1], encoding='utf-8', errors='replace').read())))
        return 0
    if a[:1] == ['report']:
        print(report_text(load(a[1] if len(a) > 1 else store(os.path.dirname(ROOT)))), end='')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
