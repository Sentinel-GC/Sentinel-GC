#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --cheat --cheat-lines --codes --field --from --kind --set --to env: -"""















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json
import os
import re
import shutil
import tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)


def limits(game):
    cfg = json.load(open(os.path.join(ROOT, 'config', 'players.json'))).get(game, {})
    il = cfg.get('item_limits')
    return (int(il['bytes'], 16), int(il['counts'], 16)) if il else None


def set_kind(text, cheat, kind, n, lim):
    ""

    bytes_at, counts_at = lim
    head = re.search(r'^\$' + re.escape(cheat) + r'( \{[^}]*\})?\s*$', text, re.M)
    if not head:
        raise ValueError(f'no cheat "{cheat}" in the codes file')
    end = text.find('\n$', head.end())
    end = len(text) if end < 0 else end + 1
    body = text[head.end():end].split('\n')
    word = bytes_at + (kind & ~3)
    shift = 8 * (3 - (kind & 3))
    cnt = counts_at + 4 * kind
    got_b = got_c = False
    for i, l in enumerate(body):
        m = re.match(r'AR 04([0-9A-Fa-f]{6}) ([0-9A-Fa-f]{8})$', l.strip())
        if not m:
            continue
        a = 0x80000000 | int(m.group(1), 16); v = int(m.group(2), 16)
        if a == word:
            body[i] = f'AR {0x04000000 | (word & 0x01FFFFFF):08X} {(v & ~(0xFF << shift)) | ((n & 0xFF) << shift):08X}'; got_b = True
        elif a == cnt:
            body[i] = f'AR {0x04000000 | (cnt & 0x01FFFFFF):08X} {n:08X}'; got_c = True
    if not got_b:
        raise ValueError(f'the cheat does not write the limit byte of kind {kind} ({word:08X})')
    if not got_c:
        body.insert(1, f'AR {0x04000000 | (cnt & 0x01FFFFFF):08X} {n:08X}')
    return text[:head.end()] + '\n'.join(body) + text[end:]


def try_count(game, rec, codes_text, field, out):
    ""
    import timerfind
    os.makedirs(out, exist_ok=True)
    cf = os.path.join(out, 'codes.txt'); open(cf, 'w').write(codes_text)
    s = timerfind.run_game(game, rec, [field], out, codes=cf, limit=1500)
    log = open(os.path.join(out, 'game_log.txt'), errors='replace').read()
    crash = [l for l in log.splitlines() if l.startswith('[crash]')]
    for p in s.values():
        os.remove(p)
    shutil.rmtree(os.path.join(out, 'snaps'), ignore_errors=True)
    return bool(s) and not crash, (crash[0][:160] if crash else '' if s else 'the run ended before the field')


def search(ok, lo, hi):
    ""
    if not ok(lo):
        return None
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if ok(mid):
            lo = mid
        else:
            hi = mid - 1
    return lo


def probe(game, rec, codes, cheat, kind, lo, hi, field):
    lim = limits(game)
    if not lim:
        print(f'poolprobe: config/players.json "{game}" has no "item_limits"'); return 2
    text = open(codes).read()
    try:
        set_kind(text, cheat, kind, lo, lim)
    except ValueError as e:
        print(f'poolprobe: {e}'); return 2
    out = tempfile.mkdtemp(prefix=f'poolprobe_{game}_')
    seen = {}
    def ok(n):
        if n not in seen:
            r, why = try_count(game, rec, set_kind(text, cheat, kind, n, lim), field, os.path.join(out, f'n{n}'))
            seen[n] = r
            print(f'  kind {kind} x {n}: {"SAFE (reached field %d)" % field if r else "FAILS - " + why}', flush=True)
        return seen[n]
    best = search(ok, lo, hi)
    json.dump({'game': game, 'recording': rec, 'cheat': cheat, 'kind': kind, 'field': field, 'tries': seen, 'highest_safe': best},
              open(os.path.join(out, 'probe.json'), 'w'), indent=1)
    if best is None:
        print(f'poolprobe: even {lo} fails on this recording ({out})'); return 1
    print(f'poolprobe: kind {kind}: highest safe {best} of {lo}..{hi}' + (f'; advice {max(lo, best - 1)} (one spare for bigger set-ups)' if best > lo else '')
          + f' - {out}/probe.json')
    return 0


def selftest():
    bad = []
    lim = (0x80355648, 0x80355658)
    t = ('$A {at once}\nAR 04000000 00000001\n$More {next race}\nAR 04355648 0F050F0F\nAR 0435564C 050B0505\n'
         'AR 04355674 00000005\n$B {at once}\nAR 04000004 00000002\n')
    n = set_kind(t, 'More', 7, 8, lim)
    if 'AR 0435564C 050B0508' not in n or 'AR 04355674 00000008' not in n or 'AR 04000004 00000002' not in n:
        bad.append(f'set_kind: kind 7 -> 8 not written into its byte / count only ({n!r})')
    n2 = set_kind(t, 'More', 4, 6, lim)
    if 'AR 04355668 00000006' not in n2 or 'AR 0435564C 060B0505' not in n2:
        bad.append(f'set_kind: a missing count line is not added ({n2!r})')
    try:
        set_kind(t, 'More', 12, 16, lim); bad.append('set_kind: a kind whose byte the cheat does not write is accepted')
    except ValueError:
        pass
    if search(lambda k: k <= 7, 5, 16) != 7 or search(lambda k: k <= 4, 5, 16) is not None or search(lambda k: True, 5, 16) != 16:
        bad.append('search: the highest safe count is not found')
    print('poolprobe selftest: ' + ('FAIL ' + '; '.join(bad) if bad else
          'PASS (one kind\'s limit byte + object count rewritten, the rest untouched; a kind the cheat does not cover refused; '
          'binary search finds the highest safe count)'))
    return 1 if bad else 0


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if a[0] == 'selftest':
        return selftest()
    def opt(k, d=None, t=str):
        return t(a[a.index(k) + 1]) if k in a else d
    if a[0] == 'probe' and len(a) >= 3:
        if '--codes' not in a or '--cheat' not in a or '--kind' not in a:
            print('poolprobe probe: --codes, --cheat and --kind are needed'); return 2
        return probe(a[1], os.path.abspath(a[2]), opt('--codes'), opt('--cheat'), opt('--kind', t=int), opt('--from', 5, int),
                     opt('--to', 16, int), opt('--field', 4200, int))
    if a[0] == 'lines' and len(a) >= 2 and '--cheat-lines' in a:
        i = a.index('--cheat-lines')
        lim = limits(a[1])
        if not lim:
            print(f'poolprobe: config/players.json "{a[1]}" has no "item_limits"'); return 2
        print(set_kind(open(a[i + 1]).read(), a[i + 2], opt('--kind', t=int), opt('--set', t=int), lim)); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys = _s_
    sys.exit(main(sys.argv[1:]))
