#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --engine --force --no-chain --no-dolphin --no-replay --out --shots --tol env: -"""


























import os
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
ROOT = os.path.dirname(TOOLS)


MARK_WHAT = {}
PC_UNDERRUNS = {}


def is_mark(kind):
    ""
    return re.fullmatch(r'mark\d+', kind) is not None


def read_shots(d):
    ""

    out = {}
    p = os.path.join(d, 'shots.txt')
    if not os.path.exists(p):
        return []
    for line in open(p, errors='replace'):
        t = line.split()
        m = re.match(r'#pc (mark\d+) underruns=(\d+) gap_ms=(\d+)', line)
        if m:
            PC_UNDERRUNS[m.group(1)] = (int(m.group(2)), int(m.group(3)))
        if len(t) >= 3 and not line.startswith('#') and t[0].isdigit():
            f = int(t[0])
            if len(t) >= 4 and is_mark(t[2]):
                MARK_WHAT[t[2]] = t[3]
            if f not in out or is_mark(t[2]) or (t[2].startswith('mark') and not out[f][2].startswith('mark')):
                out[f] = (f, int(t[1]) if t[1].isdigit() else 0, t[2])
    return [out[k] for k in sorted(out)]


def pc_audio(shots_dir, marks):
    ""

    import struct
    import numpy as np
    res = []
    for f, vi, kind in marks:
        p = os.path.join(shots_dir, f'{kind}_pc.wav')
        if not os.path.exists(p):
            continue
        raw = open(p, 'rb').read()
        if len(raw) < 48:
            continue
        rate = struct.unpack('<I', raw[24:28])[0] or 32000
        nbytes = (len(raw) - 44) // 4 * 4
        pcm = np.frombuffer(raw[44:44 + nbytes], '<i2').reshape(-1, 2).astype(int)
        jumps = int((np.abs(np.diff(pcm, axis=0)) > 20000).any(1).sum())
        ur = PC_UNDERRUNS.get(kind)
        what = (f'{ur[0]} underrun(s) = {ur[1]} ms of silence the game did not make' if ur else
                'underruns not recorded (older engine)')
        res.append(f'  {kind} sound on the PC (speaker output, {len(pcm) / rate:.1f} s): {what}, clicks (steps > 20000) '
                   f'{jumps} -> {kind}_pc.wav')
    return res


def compare(a, b, tol):
    ""
    import numpy as np
    h, w = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
    d = np.abs(a[:h, :w].astype(int) - b[:h, :w].astype(int)).max(2)
    mask = d > tol
    return float(mask.mean()), int(d.max()), mask


def verdict(share, mx, tol):
    if share < 0.005:
        return 'SAME'
    if share < 0.05:
        return 'SMALL'
    return 'DIFFERENT'


def side_by_side(shot, rep, mask, path):
    import numpy as np
    from PIL import Image
    h, w = mask.shape
    diff = (shot[:h, :w] * 0.35).astype(np.uint8)
    diff[mask] = (255, 0, 0)
    gap = np.full((h, 8, 3), 255, np.uint8)
    Image.fromarray(np.concatenate([shot[:h, :w].astype(np.uint8), gap, rep[:h, :w].astype(np.uint8), gap, diff], 1)).save(path)


def overview(shots, d, path, cols=6, tw=213):
    ""
    from PIL import Image, ImageDraw
    if not shots:
        return
    th = tw * 448 // 640
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * (tw + 6), rows * (th + 18)), (24, 24, 24))
    dr = ImageDraw.Draw(sheet)
    for i, (f, vi, kind) in enumerate(shots):
        p = os.path.join(d, f'shot_{f:06d}.qoi')
        if not os.path.exists(p):
            continue
        try:
            im = Image.open(p).convert('RGB').resize((tw, th))
        except OSError:
            continue
        x, y = (i % cols) * (tw + 6) + 3, (i // cols) * (th + 18) + 3
        sheet.paste(im, (x, y))
        if kind.startswith('mark'):
            dr.rectangle([x - 2, y - 2, x + tw + 1, y + th + 1], outline=(255, 0, 0), width=3)
        dr.text((x, y + th + 2), f'{f} {kind} {vi // 60 // 60}:{vi // 60 % 60:02d}', fill=(230, 230, 230))
    sheet.save(path)


def repeats(clip, lags=range(32, 1025, 8)):
    ""

    import numpy as np
    loud = np.abs(clip).max(1) > 64
    found = np.zeros(len(clip), bool)
    n = 0
    for L in lags:
        if len(clip) <= 2 * L:
            break
        eq = (clip[L:] == clip[:-L]).all(1) & loud[L:]
        e = np.concatenate([[0], eq.astype(np.int8), [0]])
        starts, ends = np.flatnonzero(np.diff(e) == 1), np.flatnonzero(np.diff(e) == -1)
        for a, b in zip(starts, ends):
            if b - a >= L and not found[a + L:b + L].any():
                found[a + L:b + L] = True; n += 1
    return n


def mark_audio(wav, marks, out, before=4.0, after=2.0, fields_per_s=59.94, start_field=0):
    ""



    import struct
    import numpy as np
    raw = open(wav, 'rb').read()
    if len(raw) < 48 or raw[:4] != b'RIFF':
        return ['  (no game audio dumped)']
    rate = struct.unpack('<I', raw[24:28])[0] or 32000
    pcm = np.frombuffer(raw[44:44 + (len(raw) - 44) // 4 * 4], '<i2').reshape(-1, 2).astype(int)
    res = []
    for f, vi, kind in marks:
        t = max(0, vi - start_field) / fields_per_s
        a, b = max(0, int((t - before) * rate)), min(len(pcm), int((t + after) * rate))
        if b - a < rate // 10:
            res.append(f'  {kind} sound: not in the dump (the replay stopped before {t:.0f} s)'); continue
        clip = pcm[a:b]
        name = f'{kind}.wav'
        with open(os.path.join(out, name), 'wb') as w:
            data = clip.astype('<i2').tobytes()
            w.write(b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 2, rate, rate * 4, 4, 16)
                    + b'data' + struct.pack('<I', len(data)) + data)
        peak = int(np.abs(clip).max())
        rep = repeats(clip)
        jumps = int((np.abs(np.diff(clip, axis=0)) > 20000).any(1).sum())
        silent = float((np.abs(clip).max(1) <= 64).mean())
        res.append(f'  {kind} sound (game output {max(0, t - before):.1f}-{t + after:.1f} s of the dump): peak {peak}, silent {silent:.0%}, '
                   f'repeated stretches {rep}, clicks (steps > 20000) {jumps} -> {name}')
    return res


def chain_marks(marks):
    ""


    return [vi for f, vi, kind in marks if MARK_WHAT.get(kind, 'looks') not in ('sounds', 'slow')][:8]


def chain_lines(game, rd, out, fields, dolphin=True, run=None):
    ""

    import chaincheck
    run = run or chaincheck.run
    lines = []
    for vi in fields:
        cap = os.path.join(rd, f'mark_{vi}.gxc')
        if not os.path.exists(cap):
            lines.append(f'  chain at VI field {vi}: not captured (the replay ended first)'); continue
        try:
            res = run(cap, game, os.path.join(out, f'chain_{vi}'), dolphin=dolphin, save=True, log=lambda *x: None)
            steps = ', '.join(f'{k} {"ok" if v["ok"] else "failed"}' for k, v in res['steps'].items())
            lines.append(f'  chain at VI field {vi}: {len(res["cases"])} case(s) ({steps}) -> chain_{vi}/chain.txt')
            lines += [f'    [{c["kind"]}] {c["what"]} - {c["evidence"]}' for c in res['cases'][:6]]
        except Exception as e:
            lines.append(f'  chain at VI field {vi}: did not run ({type(e).__name__}: {str(e)[:120]})')
        finally:
            try:
                os.remove(cap)
            except OSError:
                pass
    return lines


def his_display_env(rec):
    ""


    log = os.path.splitext(rec)[0] + '_log.txt'
    try:
        head = open(log, encoding='utf-8', errors='replace').read(200000)
    except OSError:
        return {}
    out = {}
    if '[render] widescreen 16:9 on' in head:
        out['WIDESCREEN'] = '1'
    if out:
        print('shotcompare: replaying with the PC picture settings: ' + ', '.join(f'{k}={v}' for k, v in out.items()))
    return out


def replay_env(rec, rd, shots):
    ""
    env = dict(GPU='1', GX_THREAD='0', DUMP_EXIT='1', DUMP_FRAMES=rd, DUMP_LIST=','.join(str(s[0]) for s in shots))
    env.update(his_display_env(rec))
    return env


def main():
    a = sys.argv[1:]
    if a and a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if len(a) < 2:
        print(__doc__); return 2
    import numpy as np
    from PIL import Image
    game, rec = a[0], os.path.abspath(a[1])
    opt = lambda n, d=None: a[a.index(n) + 1] if n in a and a.index(n) + 1 < len(a) else d
    shots_dir = opt('--shots') or re.sub(r'\.rec$', '', rec) + '_shots'
    tol = int(opt('--tol', '24'))
    out = opt('--out') or f'/tmp/shots_{game}_{os.path.splitext(os.path.basename(rec))[0]}'
    shots = read_shots(shots_dir)
    if not shots:
        print(f'shotcompare: no snapshots in {shots_dir} (shots.txt missing or empty: recorded before v1.43q, or not '
              f'staged - stageimport.py recording copies runN_shots)'); return 1
    os.makedirs(out, exist_ok=True)
    for f, vi, kind in shots:
        p = os.path.join(shots_dir, f'shot_{f:06d}.qoi')
        if os.path.exists(p):
            Image.open(p).convert('RGB').save(os.path.join(out, f'his_{f:06d}.png'))
    overview(shots, shots_dir, os.path.join(out, 'overview.png'))
    marks = [s for s in shots if is_mark(s[2])]
    bursts = sum(1 for s in shots if s[2].startswith('mark') and not is_mark(s[2]))
    lines = [f'shotcompare {game} {os.path.basename(rec)}: {len(shots)} snapshot(s), {len(marks)} at a mark '
             f'(F8 / Back = looks wrong or anything, F9 = sounds wrong)' + (f', {bursts} burst frames after marks' if bursts else '')]
    for f, vi, kind in marks:
        what = {'looks': ' - LOOKS WRONG', 'sounds': ' - SOUNDS WRONG', 'texture': ' - FIX THIS TEXTURE (F10)',
                'slow': ' - SLOWDOWN', 'event': ' - SOMETHING HAPPENED'}.get(MARK_WHAT.get(kind, ''), '')
        lines.append(f'  {kind}{what}: frame {f}, VI field {vi} (~{vi // 60 // 60}:{vi // 60 % 60:02d} into the game) -> his_{f:06d}.png')
    pcl = pc_audio(shots_dir, marks)
    code = 0
    if '--no-replay' not in a:
        import replay
        import json
        lj = os.path.join(ROOT, 'games', game, 'launch.json')
        if not os.path.exists(lj):
            print(f'shotcompare: no games/{game}/launch.json'); return 1
        L = json.load(open(lj))
        eng = opt('--engine')
        if eng == 'auto':
            eng = replay.recorded_engine(rec)
        if eng:
            print(f'shotcompare: building {game} with the runtime of engine {eng} ...')
            try:
                L = replay.engine_launch(game, L, eng)
            except RuntimeError as e:
                print(f'shotcompare: {e}'); return 1
        gone = replay.missing_before(L, rec)
        if gone and '--force' not in a:
            print(f'shotcompare: STOPPED - {len(gone)} file(s) the session read are missing here ({", ".join(gone[:6])}); '
                  f'stage them (replay.py explains) or use --force / --no-replay'); return 1
        rd = os.path.join(out, 'replay')
        os.makedirs(rd, exist_ok=True)
        os.environ.pop('SHOTS_DIR', None)
        env = replay_env(rec, rd, shots)
        wav = os.path.join(rd, 'replay_audio.wav')
        if marks:
            env['AUDIO_DUMP'] = wav
            env['DUMP_EXIT'] = '200'
        seen = chain_marks(marks) if '--no-chain' not in a else []
        if seen:
            env['CAPTURE_FIELDS'] = ','.join(str(vi) for vi in seen); env['CAPTURE_FILE'] = os.path.join(rd, 'mark')
        rc, log = replay.run_once(L, rec, rd, env)
        open(os.path.join(out, 'replay_log.txt'), 'w').write(log)
        div = re.search(r'\[replay\].*DIVERGED.*', log)
        if div:
            lines.append('  replay: ' + div.group(0)[:200])
        rows = []
        for f, vi, kind in shots:
            hp, rp = os.path.join(shots_dir, f'shot_{f:06d}.qoi'), os.path.join(rd, f'frame_{f:05d}.png')
            if not os.path.exists(hp):
                rows.append((f, kind, 'MISSING', 0, 0)); continue
            if not os.path.exists(rp):
                rows.append((f, kind, 'NOT REACHED', 0, 0)); code = 3; continue
            shot = np.asarray(Image.open(hp).convert('RGB')).astype(int)
            rep = np.asarray(Image.open(rp).convert('RGB')).astype(int)
            share, mx, mask = compare(shot, rep, tol)
            v = verdict(share, mx, tol)
            if v != 'SAME' or kind.startswith('mark'):
                side_by_side(shot, rep, mask, os.path.join(out, f'cmp_{f:06d}.png'))
            rows.append((f, kind, v, share, mx))
        if marks and os.path.exists(wav):
            sf = re.search(r'\[audio\] AUDIO_DUMP starts at VI field (\d+)', log)
            lines += mark_audio(wav, marks, out, start_field=int(sf.group(1)) if sf else 0)
        if seen:
            lines += chain_lines(game, rd, out, seen, dolphin='--no-dolphin' not in a)
        if pcl:
            lines += pcl + ['  (game sound clean + underruns on the PC = the PC\'s output ran dry; repeats/clicks in the game '
                            'sound = the game side - notes 14 J4c)']
        n = {k: sum(1 for r in rows if r[2] == k) for k in ('SAME', 'SMALL', 'DIFFERENT', 'NOT REACHED', 'MISSING')}
        lines.append('  replay vs the PC screen: ' + ', '.join(f'{v} {k}' for k, v in n.items() if v))
        order = {'DIFFERENT': 0, 'NOT REACHED': 1, 'SMALL': 2, 'MISSING': 3, 'SAME': 4}
        for f, kind, v, share, mx in sorted(rows, key=lambda r: (not r[1].startswith('mark'), order[r[2]], -r[3])):
            extra = f' {share:6.1%} of pixels differ (max {mx})' if v in ('SAME', 'SMALL', 'DIFFERENT') else ''
            pic = f'  cmp_{f:06d}.png' if os.path.exists(os.path.join(out, f'cmp_{f:06d}.png')) else ''
            lines.append(f'  frame {f:6d} {kind:9s} {v:11s}{extra}{pic}')
        if n['DIFFERENT']:
            lines.append('  DIFFERENT = the PC drew something else than the cloud. Same everywhere after one frame = the '
                         'replay drifted (check DIVERGED above); a single effect differing = the graphics driver.')
    if '--no-replay' in a and pcl:
        lines += pcl
    lines.append(f'shotcompare: output in {out} (overview.png, his_*.png, cmp_*.png, report.txt)')
    open(os.path.join(out, 'report.txt'), 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    return code


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
