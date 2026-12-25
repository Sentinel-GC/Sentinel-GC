#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --allow-missing --alone --fail-fast --fast --resume --save env: -"""





























import glob
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
IMPORTS = os.environ.get('GAMECHECK_IMPORTS', '/home/user/import')
SNAP = os.path.join(ROOT, 'config', 'identify')
STAMP = os.path.join(ROOT, 'build', 'gamecheck.json')
sys.path.insert(0, TOOLS)


def plan_key(r):
    return {'main_exe': r['main_exe'], 'modules': r['modules'], 'rels': [[x['tag'], x['path']] for x in r['rels']],
            'executables': [e[0] for e in r['executables']]}


def reader_only_imports():
    ""
    out = set()
    for gj in glob.glob(os.path.join(ROOT, 'games', '*', 'game.json')):
        try:
            j = json.load(open(gj, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if j.get('reader_only') and j.get('import_dir'):
            out.add(os.path.normpath(j['import_dir']))
    return out


def check_identify(save=False):
    import identify
    res = []
    ro = reader_only_imports()
    for d in sorted(glob.glob(os.path.join(IMPORTS, '*'))):
        if not os.path.exists(os.path.join(d, 'sys', 'boot.bin')):
            continue
        if os.path.normpath(d) in ro:
            continue
        for known in (True, False):
            try:
                r = identify.identify(d, use_known=known)
            except SystemExit as x:
                res.append((os.path.basename(d), False, f'identify failed: {x}')); continue
            k = plan_key(r)
            p = os.path.join(SNAP, f'{r["id"]}{"" if known else ".noknown"}.json')
            if save:
                os.makedirs(SNAP, exist_ok=True)
                json.dump(k, open(p, 'w'), indent=1); open(p, 'a').write('\n')
                res.append((f'{r["id"]}{"" if known else " (no profile)"}', True, 'saved')); continue
            if not os.path.exists(p):
                res.append((f'{r["id"]}{"" if known else " (no profile)"}', False, f'no expected plan {os.path.relpath(p, ROOT)} (run --save after checking it)'))
                continue
            want = json.load(open(p))
            diff = [f for f in want if want[f] != k.get(f)]
            res.append((f'{r["id"]}{"" if known else " (no profile)"}', not diff,
                        'same plan' if not diff else 'CHANGED: ' + '; '.join(f'{f}: {want[f]} -> {k.get(f)}' for f in diff)[:400]))
    return res


TIMEOUTS = {'build.py': 3600, 'smoketest.py': 900, 'statecheck.py': 600}


def _run(cmd, tool):
    ""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUTS.get(tool, 900))
    except subprocess.TimeoutExpired:
        class R: pass
        r = R(); r.returncode = 1; r.stdout = f'{tool}: TIMED OUT after {TIMEOUTS.get(tool, 900)} s (gamecheck)'; r.stderr = ''
        return r


PROGRESS = None



def progress_path():
    return PROGRESS or os.path.join(ROOT, 'build', 'gamecheck_progress.json')
ENGINE_PATHS = ['runtime', 'tools/build.py', 'tools/emit.py', 'tools/audit/smoketest.py', 'tools/statecheck.py']


def engine_key():
    ""
    if subprocess.run(['git', 'status', '--porcelain', '--'] + ENGINE_PATHS, cwd=ROOT, capture_output=True, text=True).stdout.strip():
        return None
    r = subprocess.run(['git', 'ls-tree', '-r', 'HEAD', '--'] + ENGINE_PATHS, cwd=ROOT, capture_output=True, text=True)
    t = r.stdout
    if r.returncode or not t.strip():
        return None
    import hashlib
    return hashlib.sha1(t.encode()).hexdigest()


def kept_rows(prog, key, g):
    ""

    if not key or not prog or prog.get('engine') != key:
        return None
    rows = prog.get('games', {}).get(g)
    if not rows or len(rows) != 3 or not rows[0][1] or not rows[1][1] or rows[2][1] is False:
        return None
    return [tuple(r) for r in rows]


def stale_code(gdir):
    ""



    import convstamp


    try:
        files = json.load(open(os.path.join(gdir, convstamp.STAMP))).get('files') or {}
    except (OSError, ValueError):
        return None
    tdir = os.path.join(ROOT, 'tools') + os.sep
    for f, sig in sorted(files.items()):
        if f.startswith(tdir) and os.path.basename(f) not in convstamp.ORCHESTRATION and not convstamp.same(f, sig):
            return f'changed: {os.path.relpath(f, ROOT)}'
    return None


def check_games(report=None, fail_fast=False, resume=False):
    ""

    res = []
    def add(row):
        res.append(row)
        if report:
            report(row)
    key = engine_key()
    prog = {}
    try:
        prog = json.load(open(progress_path())) if resume else {}
    except (OSError, ValueError):
        prog = {}
    if not prog or prog.get('engine') != key:
        prog = {'engine': key, 'games': {}}
    import riskfirst
    names = riskfirst.order([os.path.basename(c)[:-len('.smoke.json')] for c in sorted(glob.glob(os.path.join(ROOT, 'config', '*.smoke.json')))])
    for g in names:
        lj = os.path.join(ROOT, 'games', g, 'launch.json')
        if fail_fast and any(r[1] is False for r in res):
            add((g, False, 'not run (--fail-fast: an earlier game failed)')); continue
        if not os.path.exists(lj):
            add((g, None, 'not ported in this workspace - SKIPPED')); continue
        kr = kept_rows(prog, key, g) if resume else None
        if kr:
            for r in kr:
                add((r[0], r[1], r[2] + ' [kept: --resume, same engine]'))
            continue
        n0 = len(res)
        why = stale_code(os.path.join(ROOT, 'games', g))
        if why:
            add((g + ' (code)', False, f'converted by an older converter ({why}) - the rebuild would test the OLD code: '
                 f'python3 tools/gcport.py port <its import> --name {g} first'))
        L = json.load(open(lj))
        t0 = time.time()
        b = _run([sys.executable, os.path.join(TOOLS, 'build.py'), '--game', g, '--target', 'linux',
                  '--src', os.path.join(ROOT, 'games', g, 'src'), '--obj', os.path.join(ROOT, 'games', g, 'obj'),
                  '--exe', L['exe']], 'build.py')
        if b.returncode:
            add((g, False, 'BUILD FAILED: ' + ((b.stdout + b.stderr).strip().splitlines() or ['?'])[-1][:200])); continue
        s = _run([sys.executable, os.path.join(TOOLS, 'audit', 'smoketest.py'), '--game', g], 'smoketest.py')
        last = s.stdout.strip().splitlines()[-1] if s.stdout.strip() else s.stderr.strip()[-200:]
        fails = [l.strip() for l in s.stdout.splitlines() if '[FAIL]' in l]
        add((g, s.returncode == 0, f'{last} (build+boot {time.time() - t0:.0f} s)' + ('; ' + ' | '.join(fails[:3]) if fails else '')))

        sc = _run([sys.executable, os.path.join(TOOLS, 'statecheck.py'), g], 'statecheck.py')
        text = (sc.stdout.strip().splitlines() or ['no output'])[-1][:300]
        if sc.returncode == 1:
            sc2 = _run([sys.executable, os.path.join(TOOLS, 'statecheck.py'), g], 'statecheck.py')
            if sc2.returncode == 0:
                text = 'FLAKY - passed on the second try; first try: ' + text[:240]
            sc = sc2 if sc2.returncode == 0 else sc
        add((g + ' (state)', None if sc.returncode == 2 else sc.returncode == 0, text))

        so = _run([sys.executable, os.path.join(TOOLS, 'statecheck.py'), g, '--old'], 'statecheck.py')
        add((g + ' (old state)', None if so.returncode == 2 else so.returncode == 0,
             (so.stdout.strip().splitlines() or ['no output'])[-1][:300]))
        if key:
            prog['games'][g] = [list(r) for r in res[n0:]]
            pp = progress_path(); os.makedirs(os.path.dirname(pp), exist_ok=True)
            json.dump(prog, open(pp + '.new', 'w'), indent=1); os.replace(pp + '.new', pp)
    return res


def main():
    a = sys.argv[1:]
    if not a or not ({'run', '--fast', '--save'} & set(a)):
        print(__doc__); return 2
    if 'run' in a:
        import release
        note = release.by_hand_note('gamecheck', a)
        if note:
            print(note, flush=True); return 2
    if '--save' in a:
        for n, ok, m in check_identify(save=True):
            print(f'  {n}: {m}')
        return 0
    rows = [('identify', *r) for r in check_identify()]
    if not rows and '--fast' in a:
        print('gamecheck: SKIP (no imported discs here - nothing to check; import the games of config/games.json: notes 14 J7.2)')
        return 0
    if '--fast' not in a:
        import freespace
        lvl, fmsg = freespace.check()
        if lvl == 'FAIL':
            print(f'gamecheck: FAIL (disk: {fmsg})'); return 1
        live = lambda r: print(f'  ... [{"PASS" if r[1] else "SKIP" if r[1] is None else "FAIL"}] {r[0]}: {r[2][:160]}', flush=True)
        rows += [('boot', *r) for r in check_games(report=live, fail_fast='--fail-fast' in a, resume='--resume' in a)]


    if '--fast' not in a and '--allow-missing' not in a:
        rows = [(k, n, False if good is None and k == 'boot' and not n.endswith('(old state)') else good,
                 msg + ' -> port it (14 J7.2) or rerun with --allow-missing and say why in the delivery'
                 if good is None and k == 'boot' and not n.endswith('(old state)') else msg) for k, n, good, msg in rows]
    ok = all(r[2] is not False for r in rows) and any(r[0] == 'identify' for r in rows)
    for kind, n, good, msg in rows:
        print(f'  [{"PASS" if good else "SKIP" if good is None else "FAIL"}] {kind:8s} {n}: {msg}')
    recs = sorted(glob.glob('work/**/recordings/*.rec', recursive=True))
    if recs and '--fast' not in a:
        print(f'  recordings here to replay for deeper checks ({len(recs)}): ' + ', '.join(os.path.relpath(r, 'work') for r in recs[-4:]))
    if not ok and not any(r[2] is False for r in rows):
        print('  nothing was rebuilt or booted (every game skipped): not a pass - the delivery gate needs at least the identify plans + one boot')
    print(f'gamecheck: {"PASS" if ok else "FAIL"} ({sum(1 for r in rows if r[2])} passed, '
          f'{sum(1 for r in rows if r[2] is False)} failed, {sum(1 for r in rows if r[2] is None)} skipped{", fast" if "--fast" in a else ""})')
    if '--fast' not in a:
        commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(['git', 'status', '--porcelain', '--', 'runtime', 'tools'], cwd=ROOT, capture_output=True, text=True).stdout.strip())
        os.makedirs(os.path.dirname(STAMP), exist_ok=True)
        import release
        json.dump({'commit': commit, 'dirty': dirty, 'ok': ok, 'time': time.strftime('%Y-%m-%d %H:%M'),
                   'alone': release.alone_flag(a), 'results': [list(r) for r in rows]}, open(STAMP, 'w'), indent=1)
        import riskfirst; riskfirst.record(STAMP)
        import oplearn; print(oplearn.after_quiet('gamecheck'), flush=True)
    return 0 if ok else 1


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    _ce_.contain_tmp()
    sys.exit(main())
