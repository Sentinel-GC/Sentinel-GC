#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dolphin --dolphin-results --extra --fields --limit --moves --out --ports --press --repoint --rescore --workers env: -"""




























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import fnmatch, glob, gzip, hashlib, json, os, re, shutil, struct, subprocess, sys, tempfile, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
RECIPES = os.path.join(ROOT, 'config', 'gamedraw.json')
KINDS = ('trophies', 'costumes', 'items', 'stages')
RATE = 32000




def recipes():
    return {k: v for k, v in json.load(open(RECIPES)).items() if not k.startswith('_')}


def recipe(game):
    r = recipes().get(game)
    if not r:
        raise SystemExit(f'gamedraw: no recipe for {game} (config/gamedraw.json has {", ".join(recipes())})')
    return r


def launch(game):
    ""
    L = json.load(open(os.path.join(ROOT, 'games', game, 'launch.json')))
    return L['exe'], L['args'][0], L['args'][-1], L.get('cwd') or os.path.dirname(L['exe'])


def out_dir(game):
    d = os.path.join(ROOT, 'games', game, 'gamedraw')
    os.makedirs(d, exist_ok=True)
    return d


def patch_table(buf, row, fn, root, st):
    ""
    b = bytearray(buf)
    o = st['table_start'] + row * st['row_size']
    if struct.unpack('>I', b[o:o + 4])[0] != row:
        raise ValueError(f'row {row} of the table does not start with its own number')
    (fo, fl), (ro, rl) = st['file_field'], st['root_field']
    if len(fn) >= fl or len(root) >= rl:
        raise ValueError(f'name too long for the table ({fn} {fl - 1} / {root} {rl - 1} characters)')
    b[o + fo:o + fo + fl] = fn.encode().ljust(fl, b'\0')
    b[o + ro:o + ro + rl] = root.encode().ljust(rl, b'\0')
    return bytes(b)


def dat_roots(q):
    ""
    fs, ds, rc, nr, nf = struct.unpack('>5I', q[:20])
    o2 = 0x20 + ds + rc * 4; st = o2 + (nr + nf) * 8; out = []
    for i in range(nr):
        a, so = struct.unpack('>II', q[o2 + 8 * i:o2 + 8 * i + 8])
        out.append((i, a, q[st + so:q.index(b'\0', st + so)].decode('latin-1')))
    return out


def repoint(buf, root, off):
    ""
    q = bytearray(buf)
    fs, ds, rc, nr, nf = struct.unpack('>5I', q[:20]); o2 = 0x20 + ds + rc * 4
    for i, _a, name in dat_roots(q):
        if name == root:
            q[o2 + 8 * i:o2 + 8 * i + 4] = struct.pack('>I', off)
            return bytes(q)
    raise ValueError(f'no root {root}')


def codes(lines, **kw):
    return '\n'.join(x.format(**kw) if '{' in x else x for x in lines) + '\n'


def disc_copy(files, d, changed):
    ""

    fd = os.path.join(d, 'files')
    shutil.copytree(files, fd, copy_function=os.link, ignore=lambda dd, names: [n for n in names if n in changed] if dd == files else [])
    for n, data in changed.items():
        open(os.path.join(fd, n), 'wb').write(data)
    return fd


def run_game(game, d, files, code_text, pads, fields, gxc, timeout=180, env_more=None):
    ""
    exe, dol, _f, cwd = launch(game)
    open(os.path.join(d, 'codes.txt'), 'w').write(code_text)
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', HOSTAUDIO_SIM=os.devnull, HIDDENWINDOW='1',
               VOLUME='0', VSYNC='0', NOTRACE='1', LEARN='0', AUTOSAVE='0', AUTO_RECORD='0', MOVIE_CAPTURE='0',
               MEMCARD_A=os.path.join(d, 'card.raw'), CODES_FILE=os.path.join(d, 'codes.txt'), CAPTURE_FILE=gxc, CAPTURE_EXIT='1')
    for p, s in pads.items():
        env['PAD_SCRIPT' if p == 'P1' else f'PAD_SCRIPT_{p}'] = s
    if isinstance(fields, (list, tuple)):
        env['CAPTURE_FIELDS'] = ','.join(str(x) for x in fields)
    else:
        env['CAPTURE_FIELD'] = str(fields)
    env.update(env_more or {})
    with open(os.path.join(d, 'run.log'), 'w') as lf:
        try:
            subprocess.run(['nice', '-n', '19', exe, dol, 'vdisc', files], cwd=cwd, env=env, stdout=lf,
                           stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=timeout)
        except subprocess.TimeoutExpired:
            lf.write('\ngamedraw: timed out\n')




def stand(game, fn, root, out, rep=None, trophy=None, timeout=None):
    ""
    r = recipe(game); st = r['stand']
    _e, _dol, files, _c = launch(game)
    os.makedirs(out, exist_ok=True)
    d = tempfile.mkdtemp(prefix='gamedraw_', dir=out)
    try:
        changed = {}
        if trophy is None:
            changed[st['table_file']] = patch_table(open(os.path.join(files, st['table_file']), 'rb').read(), 0, fn, root, st)
            if rep is not None:
                changed[fn] = repoint(open(os.path.join(files, fn), 'rb').read(), root, rep)
        fd = disc_copy(files, d, changed)
        n = 0 if trophy is None else trophy
        gxc = os.path.join(out, 'f.gxc')
        run_game(game, d, fd, codes(st['codes'], owned=int(st['owned_base'], 16) + st['owned_step'] * n), {'P1': st['pad']},
                 st['field'], gxc, timeout or int(os.environ.get('GAMEDRAW_TIMEOUT', '180')))
        shutil.copy(os.path.join(d, 'run.log'), os.path.join(out, 'run.log'))
        return gxc if os.path.exists(gxc) else None
    finally:
        shutil.rmtree(d, ignore_errors=True)


def judge(game, gxc, want=None, part=False, skip_names=(), prefer=None):
    ""

    import drawcheck, lookcheck, modelpack
    d = tempfile.mkdtemp(prefix='gdjudge_')
    try:
        drawcheck.frame(gxc, os.path.join(d, 'fr')); dm = drawcheck.load(os.path.join(d, 'fr'))
        cand = lookcheck.disc_models(game, set(drawcheck.signatures(dm)))
        if want:
            cand = [c for c in cand if c[0] == want]
        cand = [c for c in cand if not any(s in str(c[1].get('name', '')) for s in skip_names)]
        if prefer:
            cand = [c for c in cand if str(c[1].get('name', '')).startswith(prefer)]
        res = {}
        if cand:
            rr = drawcheck.compare(dm, cand); nm = {c[0]: c[1].get('name') for c in cand}
            best = max(rr['rows'], key=lambda x: (x['found'], -x['foreign']), default=None)
            if best:
                res = {k: best.get(k) for k in ('model', 'verdict', 'found', 'foreign', 'triangles', 'textures')}
                res['name'] = nm.get(best['model'])
        if want and (not res or part):
            mp = os.path.join(ROOT, 'games', game, 'models', want)
            if os.path.isdir(mp):
                rm = modelpack.unpack(mp)
                D, S = drawcheck.signatures(dm), drawcheck.signatures(rm)
                sh = [k for k in D if k in S]; n = sum(len(D[k]) for k in sh); hit = sum(len(D[k] & S[k]) for k in sh)
                res.update(model=want, explained=round(hit / n, 4) if n else None, shared_pictures=len(sh))
                if not n:
                    res['error'] = 'the reader model shares no picture with the frame'
            else:
                res.update(model=want, error='no reader model')
        if not res:
            res['error'] = 'no reader model shares a picture with the frame'
        return res
    finally:
        shutil.rmtree(d, ignore_errors=True)


def ok_row(r):
    ""
    if r.get('verdict') == 'same':
        return True
    if r.get('explained') is not None and r['explained'] >= 0.95:
        return True
    return r.get('part') and r.get('foreign') is not None and r['foreign'] <= 0.05


def dolphin_diff(gxc, d):
    ""
    try:
        import dolphinframe
        a, b = os.path.join(d, 'dol.dolphin.png'), os.path.join(d, 'dol.sentinel.png')
        dolphinframe.dolphin_draw(gxc, a, log=lambda *x: None); dolphinframe.sentinel_draw(gxc, b)
        return round(dolphinframe.compare(b, a, os.path.join(d, 'dol.diff.png'), lines=dolphinframe.picture_lines(gxc))['differ'], 4), None
    except Exception as e:
        return None, str(e)[:160]




def jobs(game, kind):
    ""
    import haldat
    r = recipe(game); _e, _d, files, _c = launch(game); out = []
    if kind == 'trophies':
        return [(f'trophy_{n:03d}', None, None, None, None, n) for n in range(r['stand']['trophies'])]
    if kind == 'costumes':
        c = r['costumes']
        for f in sorted(os.listdir(files)):
            if not fnmatch.fnmatch(f, c['files']):
                continue
            q = open(os.path.join(files, f), 'rb').read()
            try:
                j = next((n for _i, _a, n in dat_roots(q) if n.endswith(c['root_suffix']) and 'matanim' not in n), None)
            except (struct.error, ValueError):
                continue
            if j and len(j) < r['stand']['root_field'][1]:
                out.append((f[:-4], f, j, None, None, None))
        return out
    if kind == 'items':
        it = r['items']; d = haldat.Dat(open(os.path.join(files, it['file']), 'rb').read())
        for nm, trees in haldat.item_sources(d, dict(d.roots)[it['root']]):
            mid = 'hal_' + hashlib.sha1(f"{it['file']}|{nm}".encode()).hexdigest()[:12]
            out.append((f"{it['file'][:-4]}_{nm}", it['file'], it['root'], trees[0], mid, None))
        return out
    if kind == 'stages':
        sg = r['stages']
        for f in sorted(os.listdir(files)):
            if not fnmatch.fnmatch(f, sg['files']):
                continue
            try:
                d = haldat.Dat(open(os.path.join(files, f), 'rb').read())
            except Exception:
                continue
            mid = 'hal_' + hashlib.sha1(f"{f}|{sg['root']}".encode()).hexdigest()[:12]
            for nm, trees in haldat.model_sources(d):
                if nm == sg['root']:
                    for k, t in enumerate(trees):
                        if haldat.has_mesh(d, t):
                            out.append((f'{f[:-4]}_obj{k}', f, sg['root'], t, mid, None))
        return out
    raise SystemExit(f'gamedraw: kind {kind}? ({", ".join(KINDS)})')


def sweep_one(game, kind, job, dolphin=True):
    key, fn, root, rep, want, trophy = job
    d = os.path.join(out_dir(game), 'runs', kind, key); t0 = time.time()
    try:
        g = stand(game, fn, root, d, rep=rep, trophy=trophy)
    except Exception as e:
        return {'key': key, 'error': str(e)[:200]}
    if not g:
        return {'key': key, 'error': 'no frame'}
    rc = recipe(game)
    skip = rc.get(kind, {}).get('skip_names', []) if kind in ('costumes', 'trophies') else ()
    res = dict(judge(game, g, want=want, part=(kind == 'stages'), skip_names=skip,
                     prefer=rc['trophies'].get('prefer') if kind == 'trophies' else None),
               key=key, file=fn, root=root, part=kind == 'stages')
    if dolphin:
        res['dolphin_diff'], err = dolphin_diff(g, d)
        if err:
            res['dolphin_error'] = err
    res['ok'] = bool(ok_row(res)); res['secs'] = round(time.time() - t0)
    with open(g, 'rb') as i, gzip.open(g + '.gz', 'wb', 6) as o:
        shutil.copyfileobj(i, o)
    os.remove(g)
    return res


def sweep(game, kind, workers=2, limit=None, dolphin=True, log=print):
    import concurrent.futures as cf
    rp = os.path.join(out_dir(game), f'{kind}.jsonl')
    done = {json.loads(x)['key'] for x in open(rp) if x.strip()} if os.path.exists(rp) else set()
    todo = [j for j in jobs(game, kind) if j[0] not in done][:limit]
    log(f'gamedraw sweep {game} {kind}: {len(todo)} to go ({len(done)} done)')
    with cf.ProcessPoolExecutor(workers) as ex:
        for res in ex.map(sweep_one, [game] * len(todo), [kind] * len(todo), todo, [dolphin] * len(todo)):
            with open(rp, 'a') as f:
                f.write(json.dumps(res) + '\n')
            log(f"  {res['key']}: {res.get('error') or (str(res.get('name')) + ' ' + str(res.get('verdict')))}"
                f"{' OK' if res.get('ok') else ''}  Dolphin {res.get('dolphin_diff')}")
    return summary(game)


def import_rows(game, kind, results, dol=None, rescore=None):
    ""
    D = {}
    if dol and os.path.exists(dol):
        for x in open(dol):
            if x.strip():
                y = json.loads(x); D[y['key']] = y.get('differ')
    RS = {y['key']: y for y in json.load(open(rescore))} if rescore and os.path.exists(rescore) else {}
    rows = {}
    for x in open(results):
        if not x.strip():
            continue
        y = json.loads(x)
        key = y.get('key') or (f"trophy_{y['n']:03d}" if 'n' in y else (y.get('file') or '')[:-4])
        b = y.get('best') if 'best' in y else y
        r = {'key': key}
        if b:
            r.update({k: b.get(k) for k in ('model', 'name', 'verdict', 'found', 'foreign', 'triangles', 'textures') if b.get(k) is not None})
        if y.get('error') and not (b or {}).get('verdict'):
            r['error'] = y['error']
        if kind == 'trophies' and not b:
            r['error'] = 'no trophy model shares a picture with the frame'
        if kind == 'stages':
            r['part'] = True
        r['dolphin_diff'] = y.get('dolphin_diff', D.get(key, D.get(key.split('_', 1)[-1])))
        if key in RS and RS[key].get('explained') is not None:
            r['explained'] = RS[key]['explained']; r.pop('error', None)
        r['ok'] = bool(ok_row(r))
        rows[key] = r
    rp = os.path.join(out_dir(game), f'{kind}.jsonl')
    with open(rp, 'w') as f:
        for r in rows.values():
            f.write(json.dumps(r) + '\n')
    return rp, len(rows)




def press_script(script, field, button, hold):
    ""
    return f'{script},{field}:{button},{field + hold}:'


def match(game, out, press=False, fields=None, ports=2, extra=(), dolphin=False, log=print):
    ""

    r = recipe(game); m = r['match']; _e, _d, files, _c = launch(game)
    pads = {p: m['pads'][p] for p in ('P1', 'P2', 'P3', 'P4')[:ports]}
    if press:
        pads['P1'] = press_script(pads['P1'], m['press']['field'], m['press']['button'], m['press']['hold'])
    last = max(m['sound_fields'][1], m['press']['field'] + 250, max(fields or [0]))
    os.makedirs(out, exist_ok=True)
    if dolphin:
        return dolphin_match(game, out, pads, last, extra)
    ct = codes(m['codes'] + sum((m['extra_codes'][e] for e in extra), []))
    d = tempfile.mkdtemp(prefix='gdmatch_', dir=out)
    try:

        run_game(game, d, files, ct, pads, sorted(set(fields or []) | {last + 2}), os.path.join(out, 'f.gxc'), timeout=900,
                 env_more={'BLACKBOX': os.path.join(out, 's.bb'), 'BLACKBOX_AUDIO': os.path.join(out, 's.pcm'),
                           'BLACKBOX_FIELDS': str(last + 1), 'MUSIC_VOL': '0', 'MUSIC_DUMP': os.path.join(out, 's.wav')})
        shutil.copy(os.path.join(d, 'run.log'), os.path.join(out, 'run.log'))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    json.dump({'side': 'sentinel', 'pads': pads, 'press': press, 'extra': list(extra)}, open(os.path.join(out, 'match.json'), 'w'), indent=1)
    return out


def dolphin_pad_env(n):
    ""
    return 'DOLPHIN_PADSCRIPT' if n == 1 else f'DOLPHIN_PADSCRIPT_P{n}'


def dolphin_ini(r, extra=()):
    m = r['match']; lines = ['[ActionReplay]', '$Gamedraw']
    lines += list(m['dolphin_ar'])
    for e in extra:
        lines += [x[3:] for x in m['extra_codes'][e] if x.startswith('AR ')]
    return '\n'.join(lines + ['[ActionReplay_Enabled]', '$Gamedraw']) + '\n'


def dolphin_match(game, out, pads, fields, extra=()):
    import blackbox
    r = recipe(game); _e, dol, files, _c = launch(game)
    u = tempfile.mkdtemp(prefix='gddol_')
    os.makedirs(os.path.join(u, 'GameSettings'), exist_ok=True)
    open(os.path.join(u, 'GameSettings', r['disc_id'] + '.ini'), 'w').write(dolphin_ini(r, extra))
    env = dict(os.environ, DOLPHIN_BLACKBOX=os.path.join(out, 'd.bb'), BLACKBOX_FIELDS=str(fields), BLACKBOX_EXIT='1',
               DOLPHIN_BLACKBOX_AUDIO=os.path.join(out, 'd.pcm'), VK_ICD_FILENAMES='/opt/lavapipe/lvp_icd.json')
    for i, p in enumerate(sorted(pads)):
        pf = os.path.join(out, f'pad{i + 1}.txt'); blackbox.padfile(pads[p], files, pf); env[dolphin_pad_env(i + 1)] = pf
    args = [blackbox.DOLPHIN_GFX, '-u', u, '-p', 'headless', '-v', 'Null', '-C', 'Dolphin.Interface.UsePanicHandlers=False',
            '-C', 'Dolphin.Core.EnableCheats=True', '-C', 'Dolphin.Core.SlotA=255', '-C', 'Dolphin.Core.FastDiscSpeed=True',
            '-C', 'Dolphin.Core.EnableCustomRTC=True', '-C', f'Dolphin.Core.CustomRTCValue={blackbox.GC_EPOCH}']
    for k in range(1, 4):
        args += ['-C', f'Dolphin.Core.SIDevice{k}={6 if k < len(pads) else 0}']
    args += ['-e', dol]
    try:
        p = subprocess.run(args, env=env, capture_output=True, text=True, timeout=1800, stdin=subprocess.DEVNULL)
        open(os.path.join(out, 'dolphin.log'), 'w').write(p.stdout[-20000:] + p.stderr[-20000:])
    finally:
        shutil.rmtree(u, ignore_errors=True)
    json.dump({'side': 'dolphin', 'pads': pads}, open(os.path.join(out, 'match.json'), 'w'), indent=1)
    return out




def voices(path, lo, hi):
    ""
    f, out = 0, []
    for line in open(path, errors='replace'):
        if line.startswith('vi '):
            f = int(line.split()[1], 16)
        elif line.startswith('voice ') and lo <= f <= hi:
            p = line.split()
            if len(p) >= 4:
                out.append((f, p[2], p[3]))
    return out


def move_voices(base, move):
    ""
    left = [(a, r) for _f, a, r in base]; out = []
    for f, a, r in move:
        if (a, r) in left:
            left.remove((a, r))
        else:
            out.append((f, a, r))
    return out


def same_voices(a, b):
    ""

    def rel(v):
        f0 = min((x[0] for x in v), default=0)
        return sorted((x[0] - f0, x[1], x[2]) for x in v)
    return rel(a) == rel(b)


def pcm(path):
    ""
    import numpy as np
    raw = open(path, 'rb').read()
    return np.frombuffer(raw[:len(raw) // 4 * 4], dtype='>i2').astype(np.float64).reshape(-1, 2).mean(1)


def lag(a, b, max_lag):
    ""
    import numpy as np
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    c = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n)
    c = np.concatenate([c[-max_lag:], c[:max_lag + 1]]) if max_lag else c[:1]
    k = int(np.argmax(c)); s = k - max_lag if max_lag else 0
    den = np.sqrt((a ** 2).sum() * (b ** 2).sum()) or 1.0
    return -s, float(c[k] / den)


def envelope(a, rate=RATE, ms=10):
    import numpy as np
    n = max(1, rate * ms // 1000); m = len(a) // n
    return np.sqrt((a[:m * n].reshape(m, n) ** 2).mean(1)) if m else np.zeros(0)


def isolate(base, move, press, rate=RATE, secs=4):
    ""


    import numpy as np
    n = min(len(base), len(move))
    dif = np.nonzero(base[:n] != move[:n])[0]
    if len(dif) and dif[0] >= press // 2 and abs(int(dif[0]) - press) < rate:
        press = int(dif[0])
    p0 = max(0, press - rate); p1 = min(n, press + rate * secs)
    if p1 <= press:
        return np.zeros(0), False, None
    pre_m, pre_d = move[p0:press], move[p0:press] - base[p0:press]
    left = float(np.sqrt((pre_d ** 2).mean()) / (np.sqrt((pre_m ** 2).mean()) or 1.0)) if press > p0 else 0.0
    if left <= 0.05:
        return move[press:p1] - base[press:p1], True, round(left, 4)



    q0, q1 = max(0, press - 3 * rate), min(n, press + rate)
    eb, em = envelope(base[q0:q1], rate), envelope(move[q0:q1], rate)
    if len(em) and em.max() > 0 and eb.mean() < 0.1 * em.max():
        loud = np.nonzero((em > 4 * np.maximum(eb, 1.0)) & (em > 0.05 * em.max()))[0]
        if len(loud):
            st = q0 + int(loud[0]) * (rate // 100)
            return move[st:st + rate * secs].copy(), False, round(float(eb.mean() / em.max()), 4)
    return move[press:p1].copy(), False, round(left, 4)


def dump_from_field0(wav, log):
    ""

    import numpy as np
    x, rt = wav_mono(open(wav, 'rb').read()); x = resample(x, rt, RATE)
    f0 = 0
    for line in open(log, errors='replace') if os.path.exists(log) else ():
        mm = re.search(r'MUSIC_DUMP .*starts at VI field (\d+)', line)
        if mm:
            f0 = int(mm.group(1)); break
    return np.concatenate([np.zeros(press_sample(f0)), x])


def onset(x, rate=RATE):
    ""
    import numpy as np
    e = envelope(x, rate)
    if not len(e) or e.max() <= 0:
        return x
    return x[int(np.argmax(e > 0.05 * e.max())) * (rate // 100):]


def press_sample(field, rate=RATE, fps=59.94):
    return int(round(field * rate / fps))


def compare_sound(a, b, rate=RATE, max_lag_s=1.0):
    ""
    import numpy as np
    s, wc = lag(a, b, int(rate * max_lag_s))
    if s > 0:
        b2 = b[s:]
        a2 = a[:len(b2)]
    else:
        a2 = a[-s:]
        b2 = b[:len(a2)]
    n = min(len(a2), len(b2)); a2, b2 = a2[:n], b2[:n]
    ea, eb = envelope(a2, rate), envelope(b2, rate)
    ec = float(np.corrcoef(ea, eb)[0, 1]) if len(ea) > 2 and ea.std() and eb.std() else 0.0
    lv = lambda x: round(float(np.sqrt((x ** 2).mean())) if len(x) else 0.0, 1)

    def low(x):
        if len(x) < 512:
            return 0.0
        S = np.abs(np.fft.rfft(x)) ** 2; f = np.fft.rfftfreq(len(x), 1.0 / rate)
        return float(S[f < 250].sum() / (S.sum() or 1.0))
    return {'lag_ms': round(1000.0 * s / rate, 1), 'waveform': round(wc, 3), 'envelope': round(ec, 3),
            'level': [lv(a2), lv(b2)], 'bass_share': [round(low(a2), 3), round(low(b2), 3)], 'seconds': round(n / rate, 2)}


def resample(x, r_from, r_to):
    import numpy as np
    if r_from == r_to or not len(x):
        return x
    n = int(len(x) * r_to / r_from)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)


def find_in(captured, rec, where=False):
    ""

    import numpy as np
    if len(rec) < 16 or len(captured) < len(rec):
        return (0.0, 0.0, 0) if where else (0.0, 0.0)
    n = 1 << int(np.ceil(np.log2(len(captured) + len(rec))))
    c = np.fft.irfft(np.fft.rfft(captured, n) * np.conj(np.fft.rfft(rec, n)), n)[:len(captured) - len(rec) + 1]
    e = np.convolve(captured ** 2, np.ones(len(rec)), 'valid')
    rr = float((rec ** 2).sum()) or 1.0
    sim = c / np.sqrt(np.maximum(e, 1e-9) * rr)
    k = int(np.argmax(sim)); g = c[k] / rr
    seg = captured[k:k + len(rec)]
    expl = (float((seg ** 2).sum()) - float(((seg - g * rec) ** 2).sum())) / (float((captured ** 2).sum()) or 1.0)
    r = (round(float(sim[k]), 3), round(max(0.0, expl), 3))
    return r + (k,) if where else r


def wav_mono(data):
    ""
    import io, wave, numpy as np
    w = wave.open(io.BytesIO(data)); ch, sw, rt = w.getnchannels(), w.getsampwidth(), w.getframerate()
    a = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').astype(np.float64)
    return (a.reshape(-1, ch).mean(1) if ch > 1 else a), rt


def sound(game, d, log=print):
    ""
    import melsnd, halanim
    r = recipe(game); m = r['match']; _e, _dol, files, _c = launch(game); lo, hi = m['sound_fields']
    S = {}
    for side, bb, pc in (('sentinel', 's.bb', 's.pcm'), ('dolphin', 'd.bb', 'd.pcm')):
        b0, b1 = os.path.join(d, f'{side}_base', bb), os.path.join(d, f'{side}_move', bb)
        if os.path.exists(b0) and os.path.exists(b1):
            S[side] = {'voices': move_voices(voices(b0, lo, hi), voices(b1, lo, hi))}
            p0, p1 = os.path.join(d, f'{side}_base', pc), os.path.join(d, f'{side}_move', pc)
            w0, w1 = os.path.join(d, f'{side}_base', 's.wav'), os.path.join(d, f'{side}_move', 's.wav')
            if side == 'sentinel' and os.path.exists(w0) and os.path.exists(w1):


                x0, x1 = (dump_from_field0(w, os.path.join(os.path.dirname(w), 'run.log')) for w in (w0, w1))
                S[side]['sound'], S[side]['subtracted'], S[side]['left_before'] = isolate(x0, x1, press_sample(m['press']['field']))
                S[side]['from'] = 'MUSIC_DUMP, music off'
            elif os.path.exists(p0) and os.path.exists(p1):
                S[side]['sound'], S[side]['subtracted'], S[side]['left_before'] = isolate(pcm(p0), pcm(p1), press_sample(m['press']['field']))
    res = {'game': game, 'move': m['press']['move'], 'fighter': m['fighters']['P1'][0], 'fields': [lo, hi]}
    for side in S:
        res[side] = {'voices': len(S[side]['voices']), 'list': S[side]['voices'], 'left_before_press': S[side].get('left_before'),
                     'subtracted': S[side].get('subtracted'), 'from': S[side].get('from', 'BLACKBOX_AUDIO')}
    if 'sentinel' in S and 'dolphin' in S:

        res['voices_same'] = same_voices(S['sentinel']['voices'], S['dolphin']['voices'])
    fr = m['fighters']['P1'][1]
    try:
        M = melsnd.move_sounds(files, fr)
        want = next((M[off] for mv, off, _sz in halanim.bank(halanim.bank_path(files, fr))
                     if mv.split('_ACTION_')[-1].replace('_figatree', '') == m['press']['move'] and off in M), [])
        res['reader'] = []
        for _f, key, _vol in want:
            x, rt = wav_mono(melsnd.wav(files, key)); row = {'recording': key}
            for side in S:
                if 'sound' in S[side]:
                    *row[side], S[side].setdefault('at', {})[key] = find_in(S[side]['sound'], resample(x, rt, RATE), where=True)
            res['reader'].append(row)
    except Exception as e:
        res['reader_error'] = str(e)[:200]
    if 'sound' in (S.get('sentinel') or {}) and 'sound' in (S.get('dolphin') or {}):
        sa, sb = S['sentinel']['sound'], S['dolphin']['sound']

        k = next((r['recording'] for r in res.get('reader', []) if min(r.get('sentinel', [0])[0], r.get('dolphin', [0])[0]) >= 0.5), None)
        if k:
            ka, kb = S['sentinel']['at'][k], S['dolphin']['at'][k]; c = min(ka, kb)
            sa, sb = sa[ka - c:], sb[kb - c:]; res['lined_up_on'] = k
        else:
            sa, sb = onset(sa), onset(sb); res['lined_up_on'] = 'onset'
        n = min(len(sa), len(sb))
        res['against_dolphin'] = compare_sound(sa[:n], sb[:n], max_lag_s=0.05)
    json.dump(res, open(os.path.join(out_dir(game), 'sound.json'), 'w'), indent=1)
    log(json.dumps({k: v for k, v in res.items() if k not in ('sentinel', 'dolphin')}))
    return res


def music(game, a_pcm, b_pcm, log=print):
    lo, hi = (recipe(game).get('match') or {}).get('music_fields', [0, 1800])
    a, b = pcm(a_pcm), pcm(b_pcm)
    a, b = a[press_sample(lo):press_sample(hi)], b[press_sample(lo):press_sample(hi)]
    n = min(len(a), len(b))
    res = dict(compare_sound(a[:n], b[:n], max_lag_s=2.0), game=game, fields=[lo, hi])
    json.dump(res, open(os.path.join(out_dir(game), 'music.json'), 'w'), indent=1)
    log(json.dumps(res))
    return res




def corners(m):
    ""
    import drawcheck
    Q = drawcheck.Q; seen, dup = {}, set()
    for si, s in enumerate(m['surfaces']):
        k = drawcheck._key(m, s.get('texture'))
        if not k or s.get('uvgen'):
            continue
        uv, idx = s['uvs'], s['indices']
        for i in range(0, len(idx) - 2, 3):
            vs = idx[i:i + 3]
            c = [(round(uv[2 * v] * Q), round(uv[2 * v + 1] * Q)) for v in vs]
            if len(set(c)) < 3:
                continue
            key = (k, drawcheck.norm(c))
            if key in seen:
                dup.add(key); continue
            seen[key] = [(c[j], (si, vs[j])) for j in range(3)]
    for k in dup:
        seen.pop(k, None)
    return seen


def pairs(dm, rm):
    ""
    D, R = corners(dm), corners(rm); out = []

    def rel(cs):
        u0 = min(cs, key=lambda x: x[0])[0]
        return {(x[0][0] - u0[0], x[0][1] - u0[1]): x[1] for x in cs}
    for key, dc in D.items():
        rc = R.get(key)
        if rc:
            a, b = rel(dc), rel(rc)
            out += [(v, b[q]) for q, v in a.items() if q in b]
    return out


def posed(rm, M):
    ""
    import numpy as np
    out = []
    for s in rm['surfaces']:
        P = np.asarray(s['positions'], dtype=np.float64).reshape(-1, 3)
        if not s.get('sj'):
            out.append(P); continue
        sj = np.asarray(s['sj']).reshape(-1, 4); sw = np.asarray(s['sw'], dtype=np.float64).reshape(-1, 4)
        Ph = np.concatenate([P, np.ones((len(P), 1))], 1); acc = np.zeros_like(P)
        for k in range(4):
            acc += sw[:, k:k + 1] * np.einsum('nij,nj->ni', M[sj[:, k]], Ph)
        out.append(acc)
    return out


def fit(A, B):
    ""
    import numpy as np
    A0, B0 = A - A.mean(0), B - B.mean(0)
    U, S, Vt = np.linalg.svd(B0.T @ A0)
    Dm = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]); R = U @ Dm @ Vt
    s = (S * np.diag(Dm)).sum() / ((A0 ** 2).sum() or 1.0)
    E = B0 - s * A0 @ R.T
    return float(np.sqrt((E ** 2).sum(1).mean()) / (np.sqrt((B0 ** 2).sum(1).mean()) or 1.0))


def move_check(game, gxc, mid, only=None):
    ""
    import numpy as np
    import drawcheck, gxc2dff, halanim, haldat, modelpack
    _e, _d, files, _c = launch(game)
    rel = next((rl for i, rl, n in haldat.models(files) if i == mid), None)
    if not rel:
        return {'model': mid, 'error': 'not one of the reader models'}
    fr = tempfile.mkdtemp(prefix='gdmove_')
    try:
        drawcheck.frame(gxc, fr); dm = drawcheck.load(fr)
    finally:
        pass
    rm = modelpack.unpack(os.path.join(ROOT, 'games', game, 'models', mid))
    pr = pairs(dm, rm); shutil.rmtree(fr, ignore_errors=True)
    if len(pr) < 30:
        return {'model': mid, 'error': f'only {len(pr)} corners paired'}
    B = np.array([dm['surfaces'][si]['positions'][3 * v:3 * v + 3] for (si, v), _ in pr], dtype=np.float64)
    ram = gxc2dff.read_gxc(gxc)['ram']
    loaded = {x.decode() for x in re.findall(rb'_ACTION_([A-Za-z0-9_]+)_figatree', ram)}
    best = []
    for idx, name, _nf in halanim.moves_for(files, rel):
        mv = name.split('_ACTION_')[-1].replace('_figatree', '')
        if (only and mv not in only) or (not only and mv not in loaded):
            continue
        info, raw = halanim.export(files, mid, idx, rm)
        mats = np.frombuffer(raw, dtype='<f4').reshape(info['frames'], info['joints'], 3, 4).astype(np.float64)
        for f in range(info['frames']):
            Ps = posed(rm, mats[f]); A = np.array([Ps[si][v] for _, (si, v) in pr]); best.append((fit(A, B), mv, f))
    best.sort()
    rest = fit(np.array([rm['surfaces'][si]['positions'][3 * v:3 * v + 3] for _, (si, v) in pr], dtype=np.float64), B)
    res = {'model': mid, 'pairs': len(pr), 'rest_pose': round(rest, 4), 'loaded': sorted(loaded)[:40],
           'best': [(round(e, 4), m, f) for e, m, f in best[:5]]}
    res['proven'] = bool(best) and best[0][0] <= 0.05 and best[0][0] < rest / 3
    p = os.path.join(out_dir(game), 'moves.json')
    allm = json.load(open(p)) if os.path.exists(p) else {}
    allm[f'{os.path.basename(gxc)}|{mid}'] = res
    json.dump(allm, open(p, 'w'), indent=1)
    return res




def lights(gxc):
    ""



    import gxc2dff
    g = gxc2dff.read_gxc(gxc); xf = g['xf']; R = g['xfregs']
    W = lambda a: struct.unpack('<I', xf[a * 4:a * 4 + 4])[0]
    Fl = lambda a: struct.unpack('<f', xf[a * 4:a * 4 + 4])[0]
    out, seen = [], set()
    for k in range(8):
        b = 0x600 + 16 * k; c = W(b + 3)
        if not c >> 8:
            continue
        pos = [Fl(b + 10), Fl(b + 11), Fl(b + 12)]; n = sum(v * v for v in pos) ** 0.5
        if n < 1e5:
            continue
        d = [round(v / n, 4) for v in pos]; col = [round(((c >> s) & 0xFF) / 255, 4) for s in (24, 16, 8)]
        if (tuple(d), tuple(col)) in seen:
            continue
        seen.add((tuple(d), tuple(col))); out.append({'dir': d, 'col': col})
    a = struct.unpack('<I', R[0xA * 4:0xA * 4 + 4])[0]
    return {'lights': out[:4], 'ambient': [round(((a >> s) & 0xFF) / 255, 4) for s in (24, 16, 8)]}




KIND_WORDS = {'trophies': 'its trophy', 'costumes': 'this costume', 'items': 'this item', 'stages': 'stage objects'}


def proof(game):
    ""



    g = out_dir(game); M = {}
    for k in KINDS:
        p = os.path.join(g, f'{k}.jsonl')
        for r in (json.loads(x) for x in open(p) if x.strip()) if os.path.exists(p) else ():
            if not r.get('model') or (r.get('error') and r.get('explained') is None):
                continue
            e = M.setdefault(r['model'], {'kind': k, 'frames': 0, 'same': 0, 'dolphin': []})
            e['frames'] += 1; e['same'] += bool(r.get('ok'))
            if r.get('dolphin_diff') is not None:
                e['dolphin'].append(r['dolphin_diff'])
            if not r.get('ok') and 'why' not in e:
                e['why'] = r.get('verdict') or ''
                fo, fr = r.get('found'), r.get('foreign')
                e['detail'] = (f"the game drew {fo:.0%} of the reader's model" if fo is not None and fo < 0.95 else
                               f"{fr:.0%} of what the game drew is not in the reader's model" if fr is not None and fr > 0.05 else
                               f"the reader's model explains {r['explained']:.0%} of what the game drew" if r.get('explained') is not None
                               else {'partly drawn': 'some of its pieces are drawn differently'}.get(e['why'], e['why']))
    for mid, e in M.items():
        e['state'] = ('proven' if e['same'] == e['frames'] else 'partly' if e['same'] or str(e.get('why', '')).startswith('partly')
                      else 'differs')
        d = sorted(e.pop('dolphin'))
        e['dolphin'] = d[len(d) // 2] if d else None
        what = KIND_WORDS.get(e['kind'], 'it')
        e['words'] = (f"The game drew {what} itself and it matches the reader's model" if e['state'] == 'proven' and e['frames'] == 1 else
                      f"The game drew {what} itself: {e['same']} of {e['frames']} match the reader's model" if e['frames'] > 1 else
                      f"The game drew {what} itself: nearly the same - {e.get('detail')}" if e['state'] == 'partly' else
                      f"The game drew {what} itself and it differs: {e.get('detail') or 'not the same'}")
        if e['dolphin'] is not None:
            dd = e['dolphin']
            e['words'] += '; Dolphin draws the same frame ' + ('the same' if dd < 0.01 else f'{dd:.1%} differently')
    mv = {}
    p = os.path.join(g, 'moves.json')
    for _k, m in (json.load(open(p)).items() if os.path.exists(p) else ()):
        if m.get('proven') and m.get('best'):
            mv.setdefault(m['model'], []).append(m['best'][0][1:] + [m['best'][0][0]])
    snd = {}
    p = os.path.join(g, 'sound.json')
    so = json.load(open(p)) if os.path.exists(p) else {}
    if so.get('fighter') and so.get('move') and (so.get('sentinel') or so.get('dolphin')):
        snd.setdefault(so['fighter'], {})[so['move']] = {
            'voices': (so.get('sentinel') or {}).get('voices'), 'dolphin_voices': (so.get('dolphin') or {}).get('voices'),
            'same': bool(so.get('voices_same')), 'reader': [[r['recording'], (r.get('sentinel') or [0])[0], (r.get('dolphin') or [0])[0]] for r in so.get('reader', [])],
            'loudness': (so.get('against_dolphin') or {}).get('envelope'), 'level': (so.get('against_dolphin') or {}).get('level')}
    return {'models': M, 'moves': mv, 'sound': snd, 'light': recipe(game).get('light')}




def summary(game):
    g = out_dir(game); s = {'game': game, 'when': time.strftime('%Y-%m-%d %H:%M'), 'kinds': {}}
    for k in KINDS:
        p = os.path.join(g, f'{k}.jsonl')
        if not os.path.exists(p):
            continue
        rows = [json.loads(x) for x in open(p) if x.strip()]
        dd = sorted(r['dolphin_diff'] for r in rows if r.get('dolphin_diff') is not None)
        bad = [r for r in rows if not r.get('ok')]
        s['kinds'][k] = {'drawn': len(rows), 'same': len(rows) - len(bad),
                         'no_frame': sum(1 for r in rows if r.get('error') == 'no frame'),
                         'no_shared_picture': sum(1 for r in rows if 'shares no' in str(r.get('error', '')) or 'no trophy' in str(r.get('error', ''))),
                         'differ': sorted(({'key': r['key'], 'name': r.get('name'), 'verdict': r.get('verdict'), 'found': r.get('found'),
                                            'foreign': r.get('foreign'), 'explained': r.get('explained')} for r in bad if r.get('verdict')),
                                          key=lambda x: x.get('found') or 0)[:15],
                         'dolphin': {'frames': len(dd), 'median': dd[len(dd) // 2] if dd else None,
                                     'worst': max(((r['dolphin_diff'], r['key']) for r in rows if r.get('dolphin_diff') is not None), default=None)}}
    for k in ('moves', 'sound', 'music'):
        p = os.path.join(g, f'{k}.json')
        if os.path.exists(p):
            s[k] = json.load(open(p))
    s['recipe'] = {k: v.get('_why', '') for k, v in recipe(game).items() if isinstance(v, dict)}
    json.dump(s, open(os.path.join(g, 'summary.json'), 'w'), indent=1)
    return s


def published(game):
    ""

    return (os.path.join(ROOT, 'config', 'gamedraw', f'{game}.proof.json'), os.path.join(ROOT, 'config', 'gamedraw', f'{game}.summary.json'))


def publish(game):
    pp, sp = published(game); os.makedirs(os.path.dirname(pp), exist_ok=True)
    json.dump(proof(game), open(pp, 'w'), separators=(',', ':'), sort_keys=True)
    json.dump(summary(game), open(sp, 'w'), indent=1, sort_keys=True)
    return pp, sp


def proof_any(game):
    ""
    if os.path.isdir(os.path.join(ROOT, 'games', game, 'gamedraw')) and any(
            os.path.exists(os.path.join(ROOT, 'games', game, 'gamedraw', f'{k}.jsonl')) for k in KINDS):
        return proof(game)
    pp = published(game)[0]
    return json.load(open(pp)) if os.path.exists(pp) else {'models': {}, 'moves': {}}


def main(a):
    def opt(n, d=None):
        return a[a.index(n) + 1] if n in a else d
    if a[:1] == ['recipes']:
        for g, r in recipes().items():
            print(f'{g}: {", ".join(k for k in r if isinstance(r[k], dict))}')
        return 0
    if a[:1] == ['stand'] and len(a) >= 4:
        out = opt('--out', os.path.join(out_dir(a[1]), 'stand', f'{a[2][:-4]}_{a[3]}'))
        rp = opt('--repoint'); g = stand(a[1], a[2], a[3], out, rep=int(rp, 0) if rp else None)
        if not g:
            print(open(os.path.join(out, 'run.log'), errors='replace').read()[-2000:]); return 1
        res = judge(a[1], g)
        if '--dolphin' in a:
            res['dolphin_diff'] = dolphin_diff(g, out)[0]
        print(json.dumps(dict(res, frame=g), indent=1)); return 0
    if a[:1] == ['sweep'] and len(a) >= 3:
        lim = opt('--limit'); sweep(a[1], a[2], int(opt('--workers', '2')), int(lim) if lim else None, '--no-dolphin' not in a)
        return 0
    if a[:1] == ['match'] and len(a) >= 3:
        f = opt('--fields'); ex = [x for x in (opt('--extra', '') or '').split(',') if x]
        print(match(a[1], a[2], '--press' in a, [int(x) for x in f.split(',')] if f else None, int(opt('--ports', '2')), ex, '--dolphin' in a))
        return 0
    if a[:1] == ['move'] and len(a) >= 4:
        mv = opt('--moves'); print(json.dumps(move_check(a[1], a[2], a[3], set(mv.split(',')) if mv else None), indent=1)); return 0
    if a[:1] == ['sound'] and len(a) >= 3:
        sound(a[1], a[2]); summary(a[1]); return 0
    if a[:1] == ['music'] and len(a) >= 4:
        music(a[1], a[2], a[3]); summary(a[1]); return 0
    if a[:1] == ['import'] and len(a) >= 4:
        print(import_rows(a[1], a[2], a[3], opt('--dolphin-results'), opt('--rescore'))); summary(a[1]); return 0
    if a[:1] == ['lights'] and len(a) >= 2:
        print(json.dumps(lights(a[1]))); return 0
    if a[:1] == ['publish'] and len(a) >= 2:
        print(publish(a[1])); return 0
    if a[:1] == ['summary'] and len(a) >= 2:
        s = summary(a[1])
        for k, v in s['kinds'].items():
            print(f"{k}: {v['same']} of {v['drawn']} drawn the same; Dolphin median {v['dolphin']['median']}")
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
