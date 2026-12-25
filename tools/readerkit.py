#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --at --hours --kind --lesson --size env: -"""
































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, math, os, struct, sys, time, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, 'config', 'reader_ledger.json')


USED = [0]


class Short(Exception):
    ""


def _b(src, i):
    if i >= len(src):
        raise Short()
    return src[i]



def lz_ring(src, size, pos=0x3BE, ring_size=1024):
    ""

    ring, rp, out, i, flag, m = bytearray(ring_size), pos, bytearray(), 0, 0, ring_size - 1
    while len(out) < size:
        flag >>= 1
        if not flag & 0x100:
            flag = _b(src, i) | 0xFF00; i += 1
        if flag & 1:
            b = _b(src, i); i += 1; out.append(b); ring[rp] = b; rp = (rp + 1) & m
        else:
            b1, b2 = _b(src, i), _b(src, i + 1); i += 2
            o = b1 | ((b2 & 0xC0) << 2)
            for k in range((b2 & 0x3F) + 3):
                b = ring[(o + k) & m]; out.append(b); ring[rp] = b; rp = (rp + 1) & m
    USED[0] = i
    return bytes(out[:size])


def slide(src, size):
    ""

    out, i, bits, flag = bytearray(), 0, 0, 0
    while len(out) < size:
        if not bits:
            if i + 4 > len(src):
                raise Short()
            flag = int.from_bytes(src[i:i + 4], 'big'); i += 4; bits = 32
        if flag & 0x80000000:
            out.append(_b(src, i)); i += 1
        else:
            b0, b1 = _b(src, i), _b(src, i + 1); i += 2
            dist, n = (((b0 & 0x0F) << 8) | b1) + 1, b0 >> 4
            if n == 0:
                n = _b(src, i) + 18; i += 1
            else:
                n += 2
            if dist > len(out):
                raise Short()
            for _ in range(n):
                out.append(out[-dist])
        flag = (flag << 1) & 0xFFFFFFFF; bits -= 1
    USED[0] = i
    return bytes(out[:size])


def yaz0_body(src, size):
    ""

    out, i, bits, flag = bytearray(), 0, 0, 0
    while len(out) < size:
        if not bits:
            flag = _b(src, i); i += 1; bits = 8
        if flag & 0x80:
            out.append(_b(src, i)); i += 1
        else:
            b0, b1 = _b(src, i), _b(src, i + 1); i += 2
            dist, n = (((b0 & 0x0F) << 8) | b1) + 1, b0 >> 4
            if n == 0:
                n = _b(src, i) + 18; i += 1
            else:
                n += 2
            if dist > len(out):
                raise Short()
            for _ in range(n):
                out.append(out[-dist])
        flag = (flag << 1) & 0xFF; bits -= 1
    USED[0] = i + 16
    return bytes(out[:size])


def yaz0(b, size=None):
    if b[:4] != b'Yaz0':
        raise Short()
    return yaz0_body(b[16:], size or struct.unpack('>I', b[4:8])[0])


def yay0(b, size=None):
    ""

    if b[:4] != b'Yay0':
        raise Short()
    n, lo, co = struct.unpack('>III', b[4:16])
    n = size or n
    out, fi, li, ci, bits, flag = bytearray(), 16, lo, co, 0, 0
    while len(out) < n:
        if not bits:
            if fi + 4 > lo:
                raise Short()
            flag = int.from_bytes(b[fi:fi + 4], 'big'); fi += 4; bits = 32
        if flag & 0x80000000:
            out.append(_b(b, ci)); ci += 1
        else:
            if li + 2 > len(b):
                raise Short()
            w = int.from_bytes(b[li:li + 2], 'big'); li += 2
            dist, k = (w & 0xFFF) + 1, w >> 12
            if k == 0:
                k = _b(b, ci) + 18; ci += 1
            else:
                k += 2
            if dist > len(out):
                raise Short()
            for _ in range(k):
                out.append(out[-dist])
        flag = (flag << 1) & 0xFFFFFFFF; bits -= 1
    USED[0] = max(ci, li)
    return bytes(out[:n])


def _zlib(b, size=None):
    z = zlib.decompressobj()
    try:
        d = z.decompress(b)
    except zlib.error:
        raise Short()
    USED[0] = len(b) - len(z.unused_data)
    return d if size is None else d[:size]


def _plus4(d):
    USED[0] += 4
    return d



COMPRESSORS = [
    ('zlib', _zlib, 'Rogue Leader (02 #791)'),
    ('yaz0', yaz0, "Nintendo's own (magic Yaz0)"),
    ('yay0', yay0, "Nintendo's own (magic Yay0)"),
    ('lz_ring', lambda b, n: lz_ring(b, n), 'Mario Party 4 kind 1 (02 #831)'),
    ('slide', lambda b, n: _plus4(slide(b[4:], n)), 'Mario Party 4 kind 4, after its own u32 size (02 #831)'),
    ('slide_bare', lambda b, n: slide(b, n), 'the same without the size word'),
]


def unpack_any(b, size, check=None, avail=None):
    ""



    out = []
    if check and check(b[:size]) and (avail is None or abs(avail - size) <= 32):
        out.append(('none', bytes(b[:size])))
    for name, fn, _src in COMPRESSORS:
        try:
            USED[0] = 0
            d = fn(b, size)
        except (Short, IndexError, ValueError, struct.error):
            continue
        if len(d) == size and (check is None or check(d)) and (avail is None or avail - 32 <= USED[0] <= avail):
            out.append((name, d))
    return out



def archive_table(b, max_n=8192):
    ""

    if len(b) < 8:
        return []
    n, = struct.unpack('>I', b[:4])
    if not 0 < n <= max_n or 4 + 4 * n > len(b):
        return []
    offs = struct.unpack(f'>{n}I', b[4:4 + 4 * n])
    if offs[0] < 4 + 4 * n or any(o2 < o1 for o1, o2 in zip(offs, offs[1:])) or offs[-1] >= len(b):
        return []
    out = []
    for o in offs:
        size = kind = None
        if o + 8 <= len(b):
            s, k = struct.unpack('>II', b[o:o + 8])
            if k < 256 and 0 < s < 64 << 20:
                size, kind = s, k
        out.append((o, size, kind))
    return out


def learn_kinds(b, table, check=None, tries=4):
    ""
    got = {}
    ends = [o for o, _s, _k in table[1:]] + [len(b)]
    for (o, size, kind), end in zip(table, ends):
        if kind is None or got.get(kind, (None, 0))[1] >= tries:
            continue
        hits = unpack_any(b[o + 8:end], size, check, avail=end - o - 8)
        if hits:
            name = hits[0][0]
            prev = got.get(kind)
            got[kind] = (name, (prev[1] + 1) if prev and prev[0] == name else 1)
    return {k: v[0] for k, v in got.items()}


def section_table(b, start=None, min_pairs=4):
    ""


    m = 0
    while m < min(16, len(b)) and 0x20 <= b[m] < 0x7F:
        m += 1
    best = (None, [])
    for at in ([start] if start is not None else range((m + 3) & ~3, min(64, len(b) - 8), 4)):
        pairs = []
        for q in range(at, min(len(b) - 8, at + 8 * 64), 8):
            o, c = struct.unpack('>II', b[q:q + 8])
            if o >= len(b) or c > 1 << 20:
                break
            pairs.append((o, c))
        while pairs and pairs[-1] == (0, 0):
            pairs.pop()
        for n in range(len(pairs), min_pairs - 1, -1):
            P = pairs[:n]
            nz = [o for o, _c in P if o]
            if len(nz) * 2 >= n and all(o >= at + 8 * n for o in nz) and any(c for _o, c in P):
                if n > len(best[1]):
                    best = (at, P)
                break
    return best


def block_chain(b, min_blocks=4):
    ""


    for e in ('>', '<'):
        o, out = 0, []
        while o + 8 <= len(b):
            cid, ln = struct.unpack(e + 'II', b[o:o + 8])
            if cid > 0xffff and cid != 0xffffffff or o + 8 + ln > len(b):
                break
            out.append((cid, o, ln))
            o += 8 + ln
            if cid in (0xffff, 0xffffffff):
                break
        if len(out) >= min_blocks and len({c for c, _o, _l in out}) >= 3 and (len(b) - o < 64 or out[-1][0] in (0xffff, 0xffffffff)):
            return ('big' if e == '>' else 'little'), out
    return None


def index_faces(b, at, rec, count, pools, idx_at=(), u16=True):
    ""

    ok = 0
    for k in range(count):
        r = at + k * rec
        if r + rec > len(b):
            break
        good = True
        for off, pool in zip(idx_at, pools):
            v = struct.unpack('>H' if u16 else '>I', b[r + off:r + off + (2 if u16 else 4)])[0]
            if pool and v >= pool and v != 0xFFFF:
                good = False; break
        ok += good
    return ok



def trs(pos, rot, scale):
    rx, ry, rz = (math.radians(a) for a in rot)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    R = [[cy * cz, sx * sy * cz - cx * sz, cx * sy * cz + sx * sz],
         [cy * sz, sx * sy * sz + cx * cz, cx * sy * sz - sx * cz],
         [-sy, sx * cy, cx * cy]]
    return [[R[i][0] * scale[0], R[i][1] * scale[1], R[i][2] * scale[2], pos[i]] for i in range(3)] + [[0, 0, 0, 1]]


def mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def apply(M, v):
    return [M[i][0] * v[0] + M[i][1] * v[1] + M[i][2] * v[2] + M[i][3] for i in range(3)]


def chain(objs):
    ""
    W = [None] * len(objs)

    def w(i, depth=0):
        if W[i] is None:
            o = objs[i]
            L = trs(o['pos'], o['rot'], o['scale'])
            p = o.get('parent', -1)
            W[i] = mul(w(p, depth + 1), L) if 0 <= p < len(objs) and p != i and depth < 64 else L
        return W[i]
    return [w(i) for i in range(len(objs))]





EVIDENCE = {'textures': r"tex_keys|write_png|decode_rgba",
            'skeleton': r"read_jnt1|'skel'|'sj'|def joints|JObj|def rig_wiring|BlendWeight",
            'animations': r"def (moves|read_bck|read_bca|bck_pose|export_move|an_curves|pilot_moves)\b|figatree",
            'levels': r"(?m)^ROUTE = |^LEVELS_WHOLE = True|^PLACED = True"}


def ability_evidence(entry, led=None):
    ""
    import re
    mods = [entry.get('module', '')]
    by = {r['reader']: r for r in (led or ledger()).get('readers', [])}
    mods += [by[c]['module'] for c in entry.get('companions', []) if c in by]
    src = ''
    for m in mods:
        try:
            src += open(os.path.join(ROOT, 'tools', m + '.py'), encoding='utf-8').read()
        except OSError:
            pass
    return {k: bool(re.search(p, src)) for k, p in EVIDENCE.items()}


def ledger():
    try:
        return json.load(open(LEDGER, encoding='utf-8'))
    except (OSError, ValueError):
        return {'readers': []}


def lines_of(module):
    try:
        return sum(1 for _ in open(os.path.join(ROOT, 'tools', module + '.py'), encoding='utf-8'))
    except OSError:
        return 0


def trend(led=None, kind='models'):
    ""


    led = led or ledger()
    bt = {r['reader']: r['scores'] for r in (led.get('backtest') or {}).get('rows', [])}
    rows = []
    for r in sorted((x for x in led.get('readers', []) if x.get('kind') == kind), key=lambda x: x.get('order', 99)):
        n = lines_of(r['module'])
        ab = sum(1 for k in ('textures', 'skeleton', 'animations', 'levels') if r.get('abilities', {}).get(k))
        sc = bt.get(r['reader'], {})
        rows.append((r['reader'], (r.get('games') or [''])[0], n, r.get('kit_used', []), ab, round(n / max(ab, 1)),
                     r.get('hours'), f"{sum(v == 'right' for v in sc.values())}/{len(sc)}" if sc else '-'))
    if len(rows) >= 3:
        import statistics
        last = rows[-1]
        med = statistics.median(x[5] for x in rows[:-1])
        verdict = (f'the newest {kind} reader ({last[0]}) needed {last[5]} lines per ability, '
                   f'{"fewer" if last[5] < med else "more"} than the median {med:.0f} of the {len(rows) - 1} before it')
        b = led.get('backtest') or {}
        if b:
            verdict += (f"; the Operator's backtest ({b['when']}): {b['right']} right, {b['partly']} partly, {b['wrong']} wrong "
                        f"of {b['right'] + b['partly'] + b['wrong']} predictions on {b['readers']} hidden readers")
    else:
        verdict = 'too few readers to compare yet'
    return rows, verdict


def lessons(led=None):
    ""

    led = led or ledger()
    out = []
    for r in reversed(led.get('readers', [])):
        out += [f"{r['reader']} ({', '.join(r.get('games', [])[:1])}): {x}" for x in r.get('lessons', [])]
    for c in led.get('references', []):
        out += [f"{c['tool']} (an outside checker): {x}" for x in c.get('lessons', [])]
    return out


def references(led=None, readers=None):
    ""
    refs = (led or ledger()).get('references', [])
    if readers:
        refs = sorted(refs, key=lambda c: not (set(c.get('checks', [])) & set(readers) or '*' in c.get('checks', [])))
    return refs


def pid(p):
    ""
    import hashlib
    return p['part'].replace(' ', '_') + ':' + hashlib.sha1(p['guess'].encode()).hexdigest()[:6]


def score(game, reader, marks, led_path=None, brief_file=None):
    ""


    bd = os.path.join(ROOT, 'games', game, 'briefs')
    if brief_file is None:
        dated = sorted(f for f in os.listdir(bd) if f.endswith('.json')) if os.path.isdir(bd) else []
        brief_file = os.path.join(bd, dated[0]) if dated else os.path.join(ROOT, 'games', game, 'reader_brief.json')
    bj = json.load(open(brief_file, encoding='utf-8'))
    led = ledger()
    out = []
    for k, p in enumerate(bj.get('predictions', []), 1):
        m = marks.get(k, marks.get(p.get('id') or pid(p)))
        if m in ('right', 'wrong', 'partly'):
            out.append({'game': game, 'reader': reader, 'id': p.get('id') or pid(p), 'part': p['part'], 'sure': p['sure'], 'from': p['from'],
                        'guess': p['guess'], 'was': m, 'source': 'built', 'brief': os.path.basename(brief_file)})
    keys = {(o['game'], o['reader'], o['id']) for o in out}
    led['predictions'] = [q for q in led.get('predictions', []) if (q.get('game'), q.get('reader'), q.get('id')) not in keys] + out
    json.dump(led, open(led_path or LEDGER, 'w', encoding='utf-8'), indent=1)
    open(led_path or LEDGER, 'a').write('\n')
    return sum(1 for o in out if o['was'] == 'right'), len(out)


def score_blind(game, reader, marks, led_path=None, blind_file=None):
    ""




    bf = blind_file or os.path.join(ROOT, 'games', game, 'blind_prediction.json')
    if not os.path.exists(bf):
        bf = os.path.join(ROOT, 'config', 'blind', game + '.json')
    bj = json.load(open(bf, encoding='utf-8'))
    led = ledger()
    out = []
    for p in bj.get('predictions', []):
        m = marks.get(p['part'])
        if m in ('right', 'wrong', 'partly'):
            out.append({'game': game, 'reader': reader, 'id': 'blind:' + p['part'], 'part': p['part'], 'sure': p.get('sure', 'low'),
                        'from': bj.get('by', 'a new reader'), 'guess': p['guess'][:400], 'was': m, 'source': 'blind',
                        'brief': os.path.basename(bf)})
    keys = {(o['game'], o['reader'], o['id']) for o in out}
    led['predictions'] = [q for q in led.get('predictions', []) if (q.get('game'), q.get('reader'), q.get('id')) not in keys]
    led['predictions'] += out
    tally = lambda ps: {k: sum(1 for q in ps if q['was'] == k) for k in ('right', 'partly', 'wrong')} | {'of': len(ps)}
    op = [q for q in led['predictions'] if q.get('game') == game and q.get('reader') == reader and q.get('source') == 'built']
    led['backtest_history'] = [h for h in led.get('backtest_history', []) if not (h.get('kind') == 'new reader' and h.get('game') == game)]
    led['backtest_history'].append({'when': time.strftime('%Y-%m-%d %H:%M'), 'kind': 'new reader', 'game': game, 'reader': reader,
                                    'operator': tally(op), 'blind': tally(out),
                                    'by_part': {q['part']: {'operator': next((o['was'] for o in op if o['part'] == q['part']), None),
                                                            'blind': q['was']} for q in out}})
    json.dump(led, open(led_path or LEDGER, 'w', encoding='utf-8'), indent=1)
    open(led_path or LEDGER, 'a').write('\n')
    return sum(1 for o in out if o['was'] == 'right'), len(out)


def part_record(part, led=None):
    ""

    ps = [p for p in (led or ledger()).get('predictions', []) if p.get('part') == part and p.get('source') != 'blind']
    return sum(1 for p in ps if p['was'] == 'right'), len(ps)


def accuracy(led=None):
    ""
    acc = {}
    for p in (led or ledger()).get('predictions', []):
        if p.get('source') == 'blind':
            continue
        r, n = acc.get(p['sure'], (0, 0))
        acc[p['sure']] = (r + (p['was'] == 'right'), n + 1)
    return acc


def record_comparison(game, tool, rep, reader=None, led_path=None):
    ""



    import time as _t
    kinds = {}
    for r in rep.get('look_at', []):
        for w in r.get('why', []):
            k = w.split()[0] if w.split() else '?'
            kinds[k] = kinds.get(k, 0) + 1
    row = {'game': game, 'tool': tool, 'reader': reader or '', 'when': _t.strftime('%Y-%m-%d %H:%M'),
           'theirs': rep.get('glb_files', 0), 'ours': rep.get('our_models', 0), 'matched': rep.get('matched', 0),
           'agree': rep.get('agree', 0), 'look_at': len(rep.get('look_at', [])), 'kinds': kinds,
           'only_theirs': len(rep.get('only_meltytool', [])), 'only_ours': len(rep.get('only_ours', [])),
           'examples': [f"{r.get('name')}: {'; '.join(r.get('why', []))}" for r in rep.get('look_at', [])[:5]],
           'causes': []}
    led = ledger()
    for c in led.get('comparisons', []):
        if c.get('game') == game and c.get('tool') == tool:
            row['causes'] = list(c.get('causes', []))
    led['comparisons'] = [c for c in led.get('comparisons', []) if not (c.get('game') == game and c.get('tool') == tool)] + [row]
    json.dump(led, open(led_path or LEDGER, 'w', encoding='utf-8'), indent=1)
    open(led_path or LEDGER, 'a').write('\n')
    return row


def add_cause(game, tool, text, led_path=None):
    ""

    led = ledger()
    for c in led.get('comparisons', []):
        if c.get('game') == game and c.get('tool') == tool:
            if text not in c.setdefault('causes', []):
                c['causes'].append(text)
            json.dump(led, open(led_path or LEDGER, 'w', encoding='utf-8'), indent=1)
            open(led_path or LEDGER, 'a').write('\n')
            return c
    raise ValueError(f'no comparison of {game} with {tool} in the ledger yet (run the comparison first)')


def comparison_lines(led=None, readers=None):
    ""

    cs = (led or ledger()).get('comparisons', [])
    if readers:
        cs = sorted(cs, key=lambda c: c.get('reader') not in readers)
    out = []
    for c in cs:
        out.append(f"{c['game']} vs {c['tool']} ({c['when']}): {c['matched']} matched, {c['agree']} agree, {c['look_at']} to look at"
                   + (f" ({', '.join(f'{k} {n}' for k, n in sorted(c['kinds'].items()))})" if c.get('kinds') else '')
                   + f"; only {c['tool']} {c['only_theirs']}, only ours {c['only_ours']}")
        out += [f"     e.g. {x}" for x in c.get('examples', [])[:2]]
        out += [f"     cause found: {x}" for x in c.get('causes', [])]
        if c.get('open'):
            out.append(f"     still open: {c['open']}")
    return out


def done(reader, module, game, kind='models', lessons=(), hours=None, led_path=None):
    ""



    import re
    bd = os.path.join(ROOT, 'games', game, 'briefs')
    briefs = sorted(f for f in os.listdir(bd) if f.endswith('.json')) if os.path.isdir(bd) else []
    if not briefs:
        raise ValueError(f'no brief for {game}: run  python3 tools/sentinel_operator.py brief {game}  BEFORE building a reader')
    src = open(os.path.join(ROOT, 'tools', module + '.py'), encoding='utf-8').read()
    kit = sorted({m for m in ('capmodel', 'gxtex', 'readerkit', 'j3dmat', 'formatprobe', 'guestunpack', 'discmodel', 'eaglmodel', 'haldat', 'zlib')
                  if re.search(rf'(?m)^\s*(import|from)\s+[^\n]*\b{m}\b', src)})
    led = ledger()
    try:
        import sentinel_operator as O
        fp = json.load(open(os.path.join(ROOT, 'games', game, 'formatprobe.json'), encoding='utf-8'))
        tr = O._traits_of_probe(fp)
        traits = {'compression': sorted(tr['compression']), 'geometry': ', '.join(sorted(tr['geometry'])) or 'unknown',
                  'container': 'archive' if 'archive' in tr['container'] else 'files', 'toc': ', '.join(sorted(x for x in tr['toc'] if not x.startswith('tag:')))}
        ends = __import__('collections').Counter(r.get('endian') for r in fp.get('best') or [] if r.get('endian') in ('big', 'little'))
        if ends:
            traits['endian'] = ends.most_common(1)[0][0]
    except (OSError, ValueError, KeyError):
        traits = {}
    ent = {'reader': reader, 'module': module, 'kind': kind, 'games': [game], 'built': _today(), 'kit_used': kit, 'traits': traits,
           'lessons': list(lessons), 'brief': f'games/{game}/briefs/{briefs[0]}', 'hours': hours}
    ent['abilities'] = dict(ability_evidence(ent, led), effects=False, sounds=False)
    old = [r for r in led.get('readers', []) if r['reader'] != reader]
    ent['order'] = max([r.get('order', 0) for r in old] + [0]) + 1
    led['readers'] = old + [ent]
    json.dump(led, open(led_path or LEDGER, 'w', encoding='utf-8'), indent=1)
    open(led_path or LEDGER, 'a').write('\n')
    return ent


def _today():
    import time as _t
    return _t.strftime('%Y-%m-%d')


def main(a):
    if not a:
        print(__doc__); return 0
    if a[0] == 'unpack' and len(a) >= 2:
        b = open(a[1], 'rb').read()
        at = int(a[a.index('--at') + 1], 0) if '--at' in a else 0
        size = int(a[a.index('--size') + 1], 0) if '--size' in a else None
        if size is None and len(b) >= at + 8:
            size = struct.unpack('>I', b[at:at + 4])[0]
        hits = unpack_any(b[at:], size or 0)
        for name, d in hits:
            print(f'readerkit: {name} fills {len(d)} bytes; first {d[:16].hex()}')
        if not hits:
            print('readerkit: no decompressor fits (another compression, or not compressed)')
        return 0
    if a[0] == 'archive' and len(a) == 2:
        b = open(a[1], 'rb').read()
        t = archive_table(b)
        if not t:
            print('readerkit: no archive table at the start'); return 0
        k = learn_kinds(b, t)
        print(f'readerkit: {len(t)} entries; kinds {dict((kk, sum(1 for e in t if e[2] == kk)) for kk in sorted({e[2] for e in t if e[2] is not None}))}; '
              f'compression by kind: {k or "none found"}')
        return 0
    if a[0] == 'score' and len(a) >= 4:
        marks = {}
        for x in a[3:]:
            k, _, v = x.partition('=')
            if not k.lstrip('P').isdigit() or v not in ('right', 'wrong', 'partly'):
                print(f'readerkit: error: {x!r} is not P<n>=right|wrong|partly', file=sys.stderr); return 2
            marks[int(k.lstrip('P'))] = v
        r, n = score(a[1], a[2], marks)
        print(f'readerkit: {r} of {n} predictions right for {a[1]} ({a[2]}); all scored so far by certainty: {accuracy()}')
        return 0
    if a[0] == 'done' and len(a) >= 4:
        ls = [a[i + 1] for i, x in enumerate(a) if x == '--lesson' and i + 1 < len(a)]
        hrs = float(a[a.index('--hours') + 1]) if '--hours' in a else None
        kind = a[a.index('--kind') + 1] if '--kind' in a else 'models'
        try:
            e = done(a[1], a[2], a[3], kind, ls, hrs)
        except ValueError as ex:
            print(f'readerkit: error: {ex}', file=sys.stderr); return 1
        print(f"readerkit: ledger entry for {a[1]}: abilities {e['abilities']}, built from {e['kit_used']}, brief {e['brief']}"
              f" - now score the brief: readerkit.py score {a[3]} {a[1]} P1=right ...")
        return 0
    if a[0] == 'cause' and len(a) == 4:
        try:
            c = add_cause(a[1], a[2], a[3])
        except ValueError as ex:
            print(f'readerkit: error: {ex}', file=sys.stderr); return 1
        print(f"readerkit: {len(c['causes'])} cause(s) now filed for {a[1]} vs {a[2]}")
        return 0
    if a[0] == 'trend' and len(a) == 1:
        rows, verdict = trend()
        print(f'  {"reader":8s} {"game":32s} {"lines":>6s} {"abil.":>5s} {"lines/ab":>8s} {"hours":>5s} {"backtest":>8s}  built from')
        for r, g, n, k, ab, per, hrs, btv in rows:
            print(f'  {r:8s} {g[:32]:32s} {n:6d} {ab:5d} {per:8d} {str(hrs or "-"):>5s} {btv:>8s}  {", ".join(k) or "-"}')
        print('readerkit: ' + verdict)
        return 0
    print(__doc__); return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
