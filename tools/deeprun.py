#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --after --deep --from --rec --resume --runs --save --secs --select env: -"""





































import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
sys.path.insert(0, TOOLS)
STAMP = os.path.join(ROOT, 'build', 'deepcheck.json')
ALONE = False
PROGRESS = os.path.join(ROOT, 'build', 'deeprun_progress.json')


def carry_last_full(prev):
    ""



    return prev.get('last_full') or (prev.get('time') if prev.get('full', True) and prev.get('ok') else None)
STREAMS = ('.movie', '.thp', '.sfd', '.h4m', '.mpg', '.str', '.dsp', '.adp', '.ast', '.hps', '.bik', '.pss')


def checkpoint_dir(game):
    return os.path.join(ROOT, 'build', 'deepcp', game)


def last_checkpoint(game):
    cps = sorted(glob.glob(os.path.join(checkpoint_dir(game), 'cp_*.state')))
    return cps[-1] if cps else None


def retry(game, frm=None):
    ""
    cp = os.path.join(checkpoint_dir(game), frm) if frm and not os.path.isabs(frm) else frm or last_checkpoint(game)
    if not cp or not os.path.exists(cp):
        print(f'deeprun retry {game}: no checkpoint (run `deeprun.py run {game}` first)'); return 2
    print(f'deeprun retry {game}: from {os.path.relpath(cp, ROOT)}', flush=True)
    r = subprocess.run([sys.executable, os.path.join(TOOLS, 'audit', 'smoketest.py'), '--game', game, '--deep', '--from', cp],
                       capture_output=True, text=True)
    print(r.stdout.rstrip())
    return r.returncode



TRANSLATOR = ('emit.py', 'funcs.py', 'recomp.py', 'rel.py', 'rarc.py', 'guestunpack.py', 'gcport.py', 'build.py')


def _game_names():
    ""
    try:
        g = json.load(open(os.path.join(ROOT, 'config', 'games.json')))['games']
    except (OSError, ValueError, KeyError):
        return {'bootdol'}
    return {e[k] for e in g for k in ('pc', 'cloud', 'import') if e.get(k)} | {'bootdol'}


def deep_sources():
    ""

    out = [os.path.relpath(p, ROOT) for p in sorted(glob.glob(os.path.join(ROOT, 'runtime', '*'))) if p.endswith(('.c', '.h', '.inc', '.cpp'))]
    out += [os.path.join('tools', t) for t in TRANSLATOR if os.path.exists(os.path.join(ROOT, 'tools', t))]
    games = _game_names()
    for p in sorted(glob.glob(os.path.join(ROOT, 'config', '*.json'))):
        n = os.path.basename(p)



        if re.fullmatch(r'[a-z0-9_]+(\.game)?\.json', n) and n.split('.')[0] in games:
            out.append(os.path.relpath(p, ROOT))
    return out


def runtime_fingerprint():
    ""
    h = hashlib.sha1()
    for rel in deep_sources():
        h.update(rel.encode()); h.update(open(os.path.join(ROOT, rel), 'rb').read())
    return h.hexdigest()


def card_copy(src, dst):
    ""


    import gzip
    data = gzip.open(src).read() if src.endswith('.gz') else open(src, 'rb').read()
    open(dst, 'wb').write(data)


def run_game(game, secs, env_extra, card_src=None):
    lj = os.path.join(ROOT, 'games', game, 'launch.json')
    L = json.load(open(lj))
    card = os.path.join(tempfile.mkdtemp(prefix='deepcard_'), 'cardA.raw')
    if card_src:
        card_copy(card_src, card)
    env = dict(os.environ, NOTRACE='1', SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', MEMCARD_A=card)
    env.update(env_extra)
    try:
        p = subprocess.run(['timeout', '-s', 'TERM', str(secs)] + [L['exe']] + L['args'], cwd=L.get('cwd'), env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors='replace', timeout=secs + 90)
        return p.stderr
    except subprocess.TimeoutExpired as e:
        return e.stderr.decode(errors='replace') if isinstance(e.stderr, bytes) else (e.stderr or '')


def learn(game, secs=180, save=False, rec=None, after=None, runs=2):
    import scanrun
    if not os.path.exists(os.path.join(ROOT, 'games', game, 'launch.json')):
        print(f'deeprun: {game} is not ported in this workspace'); return 2
    if rec:
        r = subprocess.run([sys.executable, os.path.join(TOOLS, 'rec2pad.py'), rec], capture_output=True, text=True)
        script = r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ''
        if not script:
            print(f'deeprun: no pad script from {rec}: {(r.stderr or r.stdout).strip()[-200:]}'); return 2
        how = f'the button presses of {os.path.basename(rec)}'
        card_src = rec + '.cardA' if os.path.exists(rec + '.cardA') else None
        if card_src:
            how += ' on the memory card it started with'
    else:
        script, how = scanrun.pad_script(secs), 'the scanner pad pattern'
        card_src = None
    after = after if after is not None else (30 if rec else 60)
    print(f'deeprun learn {game}: {runs} x {secs} s with {how} ...', flush=True)
    late, prims, err, first, total = None, None, '', {}, {}
    for _ in range(runs):
        err = run_game(game, secs, {'PAD_SCRIPT': script}, card_src)
        f1, t1 = {}, {}
        for m in re.finditer(r'^\[dvd\] read (\S+) \+[0-9a-f]+ len ([0-9a-f]+) -> [0-9a-f]+ \(VI (\d+)\)', err, re.M):
            name, n, vi = os.path.basename(m.group(1)), int(m.group(2), 16), int(m.group(3))
            f1.setdefault(name, vi)
            t1[name] = t1.get(name, 0) + n
        for l in err.splitlines():
            if l.startswith('[stats] files read'):
                for name, n in re.findall(r'(\S+)\((\d+)\)', l.split(':', 1)[1]):
                    t1[name] = max(t1.get(name, 0), int(n))


        l1 = {n for n, vi in f1.items() if vi >= after * 60 and t1.get(n, 0) >= 4096 and not n.lower().endswith(STREAMS)}
        late = l1 if late is None else late & l1
        for n, v in t1.items():
            total[n] = min(total.get(n, v), v)
        for n, v in f1.items():
            first[n] = max(first.get(n, v), v)
        m = re.search(r'^\[gx\] \d+ bytes, (\d+) primitives', err, re.M)
        p1 = int(m.group(1)) if m else 0
        prims = p1 if prims is None else min(prims, p1)
    late = sorted(late, key=lambda n: -total[n])
    crash = [l for l in err.splitlines() if re.search(r'unknown address|OSPanic|^\[hang\]|^\[crash\]', l)]
    print(f'  {len(first)} files read, {len(late)} first read after the menus ({after} s+), {prims} primitives drawn')
    for n in late[:8]:
        print(f'    {n}: first read at {first[n] / 60:.0f} s, {total[n]} bytes')
    if crash:
        print('  PROBLEM: ' + ' | '.join(c[:140] for c in crash[:3]))
    if not late and not rec:
        print(f'  {how} did not get past the menus (nothing new was read after {after} s) - '
              'learn from one of the player\'s recordings: deeprun.py learn <game> --rec <runN.rec>')
        return 1
    if not late:
        print(f'  no file is first read after {after} s (the game keeps its data loaded from archives read earlier) - '
              'the deep run still plays the recorded presses and checks for crashes, hangs, stream errors and pictures')
    cfg = {'_doc': f'tools/deeprun.py (v1.70): {game} past its menus with {how}, learned '
                   f'{time.strftime("%Y-%m-%d")}: files first read after {after} s must be read again.',
           'secs': secs, 'env': {'PAD_SCRIPT': script}, 'card': True,
           'files_min': {n: max(1, total[n] // 4) for n in late[:3]}, 'prims_min': max(1, prims // 4)}

    out = os.path.join(ROOT, 'config', f'{game}.deep.json')
    if card_src:
        cfg['card_file'] = f'config/{game}.deep.card.gz'
    if save:
        if card_src:
            import gzip
            with gzip.open(os.path.join(ROOT, cfg['card_file']), 'wb') as z:
                z.write(open(card_src, 'rb').read())
        json.dump(cfg, open(out, 'w'), indent=1)
        print(f'  saved {os.path.relpath(out, ROOT)}')
    else:
        print(f'  would save {os.path.relpath(out, ROOT)} (add --save): files {list(cfg["files_min"]) or "(none)"}, prims >= {cfg["prims_min"]}')
    return 0


REAL_DISC = '3'


def disc_speed_of(g):
    ""
    import sentinel_settings
    return sentinel_settings.recommended(os.path.join(ROOT, 'games', g)).get('DVD_SPEED_MBPS', '')


def keep_first_try(g):
    ""

    import shutil
    out = os.path.join(ROOT, 'build', 'deeprun_try1', g)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    src = [os.path.join(ROOT, 'build', f'smoketest_{g}_fail.txt')] + sorted(
        glob.glob(os.path.join(checkpoint_dir(g), 'cp_*.json')) + glob.glob(os.path.join(checkpoint_dir(g), 'cp_*.bmp')))
    for f in src:
        if os.path.exists(f):
            shutil.copy(f, out)
    return out


def play_one(g, env_extra=None):
    ""
    cpd = checkpoint_dir(g)
    for f in glob.glob(os.path.join(cpd, 'cp_*.state*')) + glob.glob(os.path.join(cpd, 'cp_*.json')) + glob.glob(os.path.join(cpd, 'cp_*.bmp')):
        os.remove(f)
    return subprocess.run([sys.executable, os.path.join(TOOLS, 'audit', 'smoketest.py'), '--game', g, '--deep', '--checkpoints', cpd],
                          capture_output=True, text=True, env=dict(os.environ, **(env_extra or {})))


def kept_rows(prog, fp, todo):
    ""
    if not prog or prog.get('runtime') != fp:
        return {}
    return {g: r for g, r in (prog.get('rows') or {}).items() if g in todo and isinstance(r, list) and len(r) == 3 and r[1] is True}


def run(games=None, selected=None, resume=False):
    cfgs = sorted(glob.glob(os.path.join(ROOT, 'config', '*.deep.json')))
    names = [os.path.basename(c)[:-len('.deep.json')] for c in cfgs]
    import riskfirst
    todo = riskfirst.order([g for g in names if not games or g in games])
    unknown = [g for g in (games or []) if g not in names]
    if unknown:
        sys.stderr.write(f'deeprun.py: error: no config/<game>.deep.json for {", ".join(unknown)} (games with one: {", ".join(names)})\n')
        return 2
    import freespace
    lvl, fmsg = freespace.check()
    if lvl == 'FAIL':
        print(f'deeprun: FAIL (disk: {fmsg})'); return 1
    rows, ok, flakies = [], True, 0
    fp = runtime_fingerprint()
    try:
        kept = kept_rows(json.load(open(PROGRESS)), fp, todo) if resume else {}
    except (OSError, ValueError):
        kept = {}
    done = dict(kept)
    for g in todo:
        if g in kept:
            row = kept[g][:2] + [kept[g][2].replace(' [kept: --resume, same engine]', '') + ' [kept: --resume, same engine]']
            rows.append(row)
            flakies += 'FLAKY' in row[2]
            print(f'  [{"FLAKY" if "FLAKY" in row[2] else "PASS"}] deep {g}: {row[2]}', flush=True)
            continue
        t0 = time.time()
        r = play_one(g)
        last = (r.stdout.strip().splitlines() or ['?'])[-1]
        fails = [l.strip() for l in r.stdout.splitlines() if '[FAIL]' in l]
        flaky = ''
        if r.returncode == 1:
            keep_first_try(g)
            r2 = play_one(g)
            if r2.returncode == 0:
                flaky = 'FLAKY - passed on the second try; first try: ' + (' | '.join(fails[:2]) or last) + f' (log: build/deeprun_try1/{g}/)'
                r, last, fails = r2, (r2.stdout.strip().splitlines() or ['?'])[-1], []
            else:
                fails = [l.strip() for l in r2.stdout.splitlines() if '[FAIL]' in l] or fails
                last = (r2.stdout.strip().splitlines() or [last])[-1] + ' (failed twice)'
                if disc_speed_of(g) != REAL_DISC:
                    r3 = play_one(g, {'DVD_SPEED_MBPS': REAL_DISC})
                    if r3.returncode == 0:
                        last += (' - PASSES with Disc speed "real console": it needs it (add its disc ID to '
                                 'tools/gamedefaults.json with the proof, 14 J "disc speed")')
        good = r.returncode == 0 or (r.returncode == 2 and bool(games))

        ok &= good
        flakies += bool(flaky)
        rows.append([g, r.returncode == 0 if r.returncode != 2 else None, f'{last} ({time.time() - t0:.0f} s)'
                     + ('; ' + ' | '.join(fails[:3]) if fails else '') + ('; ' + flaky if flaky else '')])
        print(f'  [{"FLAKY" if flaky else "PASS" if r.returncode == 0 else "SKIP" if r.returncode == 2 else "FAIL"}] deep {g}: {rows[-1][2]}', flush=True)
        done[g] = rows[-1]
        os.makedirs(os.path.dirname(PROGRESS), exist_ok=True)
        json.dump({'runtime': fp, 'rows': done}, open(PROGRESS, 'w'), indent=1)
        cp = last_checkpoint(g)
        if r.returncode == 1 and cp:
            print(f'         last checkpoint before the failure: {os.path.relpath(cp, ROOT)} - retry from there: deeprun.py retry {g}', flush=True)
    full = not games or bool(selected and selected.get('full'))
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if full or selected:
        os.makedirs(os.path.dirname(STAMP), exist_ok=True)
        try:
            last_full = carry_last_full(json.load(open(STAMP)))
        except (OSError, ValueError):
            last_full = None
        now = time.strftime('%Y-%m-%d %H:%M')
        json.dump({'commit': commit, 'time': now, 'ok': ok, 'runtime': runtime_fingerprint(), 'alone': ALONE,
                   'flaky': flakies, 'results': rows, 'full': full, 'selected': sorted(todo),
                   'why': (selected or {}).get('why', {}), 'last_full': now if full and ok else last_full}, open(STAMP, 'w'), indent=1)
        import riskfirst; riskfirst.record(STAMP)
    print(f'deeprun: {"PASS" if ok else "FAIL"} ({sum(1 for r in rows if r[1])} passed, '
          f'{sum(1 for r in rows if r[1] is False)} failed, {sum(1 for r in rows if r[1] is None)} skipped' + (f', {flakies} flaky (passed on the second try)' if flakies else '')
          + ('' if full else ', a selected run: ' + str(len(todo)) + ' games') + ')')
    import oplearn; print(oplearn.after_quiet('deeprun'), flush=True)
    import meltycheck; print(meltycheck.release_step(learn=True), flush=True)
    return 0 if ok else 1


def last_release(git=subprocess.run):
    ""
    r = git(['git', 'log', '-1', '--format=%H %s', '--grep=^Release (v', 'HEAD~1'], cwd=ROOT, capture_output=True, text=True)
    return (r.stdout.split() or [''])[0]


def runtime_changed_since(commit, git=subprocess.run):
    ""
    r = git(['git', 'diff', '--name-only', commit, 'HEAD', '--', 'runtime', 'tools', 'config'], cwd=ROOT, capture_output=True, text=True)
    want = set(deep_sources()) | {'tools/' + t for t in TRANSLATOR}
    return [f for f in r.stdout.split() if f in want or (f.startswith('runtime/') and f.endswith(('.c', '.h', '.inc', '.cpp')))]


def needed(git=subprocess.run):
    ""

    rel = last_release(git)
    ch = runtime_changed_since(rel, git) if rel else ['(no earlier release found)']
    if not ch:
        return False, 'runtime/ unchanged since the last release - no deep run needed'
    try:
        j = json.load(open(STAMP))
    except (OSError, ValueError):
        j = {}
    if j.get('ok') and j.get('alone'):
        return True, f'the deep run that passed on {j.get("time")} was started by hand (--alone), not by release.py'
    if j.get('ok') and j.get('runtime') == runtime_fingerprint():
        if j.get('full', True):
            return False, f'deep run passed on this runtime ({j.get("time")})'
        try:
            import featureselect
            want = set(featureselect.plan(ch, rel)['games'])
        except Exception:
            want = {'?'}
        miss = want - set(j.get('selected') or [])
        if not miss:
            return False, f'deep run passed on this runtime for the selected games ({len(j.get("selected") or [])}: {", ".join(j.get("selected") or [])}; {j.get("time")})'
        return True, f'runtime/ changed since the last release and the selected deep run misses {", ".join(sorted(miss))}'
    why = 'the last deep run FAILED' if j and not j.get('ok') else 'no passing deep run on this runtime'
    return True, f'runtime/ changed since the last release ({", ".join(ch[:4])}) and {why}'


def select_plan(git=subprocess.run):
    ""





    import gateselect
    rel = last_release(git)
    games = gateselect.deep_games()
    everything = lambda why: {'games': games, 'why': {g: why for g in games}, 'full': True, 'kind': 'broad'}
    if not rel:
        return everything('no earlier release found to compare with')
    import featureselect
    p = featureselect.plan(runtime_changed_since(rel, git), rel, git=git)
    if not p['games'] and needed(git)[0]:
        return everything('the picker chose no game although the runtime changed since the last release')
    return p


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if a[0] == 'learn' and len(a) >= 2:
        opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
        return learn(a[1], int(opt('--secs') or 180), '--save' in a, opt('--rec'), int(opt('--after')) if opt('--after') else None,
                     int(opt('--runs') or 2))
    if a[0] == 'run':
        import release
        note = release.by_hand_note('deeprun', a)
        if note:
            print(note, flush=True); return 2
        global ALONE
        ALONE = release.alone_flag(a)
        if '--select' in a:
            p = select_plan()
            print(f'deeprun: {p["kind"]} change - {len(p["games"])} games' + (' (all)' if p['full'] else ''))
            for g in p['games']:
                print(f'  {g:20s} {p["why"][g]}', flush=True)
            if not p['games']:
                print('deeprun: no deep run needed (no runtime / translator change)'); return 0
            return run(p['games'], selected=p, resume='--resume' in a)
        return run([x for x in a[1:] if not x.startswith('--')], resume='--resume' in a)
    if a[0] == 'retry' and len(a) >= 2:
        return retry(a[1], a[a.index('--from') + 1] if '--from' in a[:-1] else None)
    if a[0] == 'needed':
        n, why = needed()
        print(f'deeprun: {"NEEDED - " if n else "not needed - "}{why}')
        return 1 if n else 0
    if a[0] in ('learn', 'retry'):
        sys.stderr.write(f'deeprun.py: error: {a[0]} needs a game name (deeprun.py {a[0]} <game>; see --help)\n'); return 2
    sys.stderr.write(f'deeprun.py: error: unknown command {a[0]!r} (see deeprun.py --help)\n'); return 2


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
