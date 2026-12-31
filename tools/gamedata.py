#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --files --stamp env: -"""


































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib
import json
import os
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)


def walk(files):
    ""


    for dp, dn, fn in os.walk(files):
        dn.sort()
        yield dp, dn, sorted(fn)
TXT = re.compile(rb'[\t\r\n\x20-\x7e]{200,}')
LINE = re.compile(rb'^[ \t]*([A-Za-z_][A-Za-z0-9_\.]*)[ \t]*(=?)[ \t]*(-?(?:\d+\.?\d*|\.\d+))(?=[ \t]*(?:$|[\r\n/#;]|\t))', re.M)
SECTION = re.compile(rb'^[ \t]*\[([A-Za-z0-9_ ]+)\][ \t]*\r?$', re.M)
NAME = re.compile(rb'^[ \t]*(SubTypeName|TypeName|Name|ItemName|CharName)[ \t]+"([^"]{1,40})"', re.M)


FAMILIES = [
    ('damage_taken', r'(?i)^plr_dmod', [(0.5, 'Damage you take x0.5'), (0.0, 'Damage you take x0 (no damage)')], None),

    ('damage', r'(?i)damage|(^|_)dmod(_|$)', [(2, 'Weapon damage x2'), (5, 'Weapon damage x5')], r'(?i)plr_dmod|firing|enemy|(^|_)ai(_|$)|type|radius|falloff|version|zone|id$'),
    ('range', r'(?i)^(max)?range$|autoaim_range', [(2, 'Weapon range x2')], None),
    ('clip', r'(?i)^(reloadcount|clipsize|magsize|clip|magazine)$', [(2, 'Clip size x2'), (3, 'Clip size x3')], None),
    ('no_ammo', r'(?i)^needsammo$', [(0, 'No ammo needed')], None),
    ('fire_rate', r'(?i)^(fireinterval|refiretime|firedelay|fire_?rate_?delay)$', [(0.5, 'Fire rate x2')], None),
    ('knockback', r'(?i)^knockback$', [(3, 'Knockback x3')], None),
    ('health', r'(?i)^(max)?(health|hitpoints|hp)$', [(2, 'Health x2')], None),
    ('speed', r'(?i)^(max|run|walk|move)?_?speed$', [(1.5, 'Speed x1.5')], r'(?i)aim|turn|scope|anim|cursor|camera'),
    ('autoaim', r'(?i)^autoaim_(angle_[hv]|lockonmul|easymul|normalmul)$', [(2, 'Auto-aim x2')], None),
]


def same_len(old, v):
    ""
    L = len(old)
    if '.' in old:
        dec = len(old) - old.index('.') - 1
        for d in range(dec, -1, -1):
            t = f'{v:.{d}f}' if d else f'{v:.0f}.'
            if t.startswith('0.') and old.startswith('.'):
                t = t[1:]
            if len(t) <= L:
                return t.rjust(L)
        return None
    t = str(int(round(v)))
    return t.rjust(L) if len(t) <= L else None


def parse_block(text, base, meta=None):
    ""

    out = []
    marks = sorted([(m.start(), 'S', '', m.group(1).decode()) for m in SECTION.finditer(text)] +
                   [(m.start(), 'N', m.group(1).decode(), m.group(2).decode()) for m in NAME.finditer(text)])
    for m in LINE.finditer(text):
        key = m.group(1).decode()
        if key.lower() in ('index', 'type', 'slot', 'level', 'numattacks', 'numweapons', 'subtype'):
            continue
        sec = rec = rtype = ''; rpos = -1
        for pos, kind, tag, val in marks:
            if pos > m.start():
                break
            if kind == 'S':
                sec, rec, rtype, rpos = val, '', '', -1
            elif tag == 'TypeName':
                rec = rtype = val; rpos = base + pos
            elif tag in ('SubTypeName', 'ItemName', 'CharName') or not rec:
                rec = val
        out.append((key, m.group(3).decode(), base + m.start(3), sec, rec))
        if meta is not None:
            meta[base + m.start(3)] = (rtype, rpos, key)
    return out


def classify(key):
    for fam, rx, mults, ex in FAMILIES:
        if re.search(rx, key) and not (ex and re.search(ex, key)):
            return fam
    return None


def scan_bytes(data, meta=None):
    vals = []
    for m in TXT.finditer(data):
        vals += parse_block(m.group(0), m.start(), meta)
    return vals



OPPONENT = re.compile(r'(?i)(^|[/_ ])(ai|cpu|enemy|enemies|opponent|drones?|bots?)([/_. ]|racers|$)')
WEAPON_FAMS = {'damage', 'range', 'clip', 'no_ammo', 'fire_rate', 'knockback'}


def player_side(fam, info, meta, typed=False):
    ""


    if not info or not info[0]:
        return not typed
    rtype, rpos, key = info
    if fam in WEAPON_FAMS:
        if rtype.lower() == 'weapon':
            return True
        keys = {k for (t, p, k) in meta.values() if p == rpos}
        return 'Slot' in keys
    return False


FILES = {}


_PROG = {}


def program_text(files):
    ""


    if files not in _PROG:
        out = []
        for p in [os.path.join(os.path.dirname(files), 'sys', 'main.dol')] + [os.path.join(dp, f) for dp, dn, fn in walk(files)
                                                                           for f in fn if f.lower().endswith(('.dol', '.elf', '.rel', '.rso'))]:
            try:
                out.append(open(p, 'rb').read().lower())
            except OSError:
                pass
        _PROG[files] = b'\0'.join(out)
    return _PROG[files]


def game_reads(game, files, rel):
    ""

    base = os.path.basename(rel).lower().encode()
    if base in program_text(files):
        return True
    seen, names = seen_reads(game)
    return rel.lower() in seen or os.path.basename(rel).lower() in names


_SEEN = {}


def seen_reads(game):
    ""

    p = os.path.join(ROOT, 'config', 'gamefiles', game + '.txt')
    try:
        st = os.stat(p)
        key = (p, st.st_mtime_ns, st.st_size)
        if _SEEN.get(game, (None,))[0] != key:
            seen = {l.strip().lower() for l in open(p, encoding='utf-8')}
            _SEEN[game] = (key, seen, {os.path.basename(x) for x in seen})
        return _SEEN[game][1], _SEEN[game][2]
    except OSError:
        return set(), set()


def record_reads(game, log):
    ""
    paths = set()
    for line in open(log, encoding='utf-8', errors='replace'):
        m = re.search(r'\[stats\] file paths read \(\d+, separated by \|\): (.*)', line)
        if m:
            paths |= {x.strip() for x in m.group(1).split('|') if x.strip()}
    d = os.path.join(ROOT, 'config', 'gamefiles'); os.makedirs(d, exist_ok=True)
    f = os.path.join(d, game + '.txt')
    try:
        paths |= {l.strip() for l in open(f, encoding='utf-8') if l.strip()}
    except OSError:
        pass
    open(f, 'w', encoding='utf-8').write(''.join(x + '\n' for x in sorted(paths)))
    return len(paths)


def scan(game, files=None):
    files = files or f'/home/user/import/{game}/files'
    FILES[game] = files
    UNREAD[game] = []
    if not os.path.isdir(files):
        raise SystemExit(f'gamedata.py: error: no files folder {files}')
    found = {}
    game_typed = False
    tables = []
    for dp, dn, fn in walk(files):
        for f in sorted(fn):
            p = os.path.join(dp, f)
            try:
                if os.path.getsize(p) > 80_000_000:
                    continue
                data = open(p, 'rb').read()
            except OSError:
                continue
            meta = {}
            vals = scan_bytes(data, meta)
            fam_vals = [(classify(k), k, v, o, s, r) for k, v, o, s, r in vals]
            typed = any(t for t, p, k in meta.values())
            game_typed = game_typed or typed
            fam_vals = [x + (typed,) for x in fam_vals if x[0] and player_side(x[0], meta.get(x[3]), meta, typed)
                        and not (x[0] != 'damage_taken' and OPPONENT.search(os.path.relpath(p, files) + '/' + x[4]))]
            if len(vals) >= 5 and fam_vals:
                rel = os.path.relpath(p, files).replace(os.sep, '/')
                if not game_reads(game, files, rel):
                    UNREAD[game].append(rel); continue
                tables.append({'file': rel, 'values': len(vals), 'cheat_values': len(fam_vals)})
                for fam, k, v, o, s, r, ty in fam_vals:
                    found.setdefault(fam, []).append((rel, o, v, k, s, r, ty))


    found = {f: [x[:6] for x in v if x[6] or not game_typed] for f, v in found.items()}
    found = {f: v for f, v in found.items() if v}
    return tables, found


def cheat_lines(found):
    ""
    out = {}
    for fam, rx, mults, ex in FAMILIES:
        vals = found.get(fam, [])
        for mult, label in mults:
            lines = []
            for rel, off, old, key, sec, rec in vals:
                try:
                    v = float(old)
                except ValueError:
                    continue
                if fam == 'no_ammo':
                    if v != 1:
                        continue
                    new = same_len(old, 0)
                elif v == 0 or v * mult == v:
                    continue
                else:
                    new = same_len(old, v * mult)
                if new and new != old:
                    lines.append(f'FILE {rel} {off:X} {new.encode().hex().upper()}')
            if lines:
                out[label] = lines
    return out






LIST_FIELDS = ('Edge',)
HUNTER_NAMES = {'biker': 'Avenger', 'cop': 'Defender', 'priest': 'Judge', 'raver': 'Martyr'}


UNREAD = {}


def list_swaps(game, files=None):
    ""
    files = files or f'/home/user/import/{game}/files'
    out = {}
    for dp, dn, fn in walk(files):
        for f in sorted(fn):
            p = os.path.join(dp, f)
            try:
                if os.path.getsize(p) > 80_000_000:
                    continue
                data = open(p, 'rb').read()
            except OSError:
                continue
            if b'Edge "' not in data:
                continue
            rel = os.path.relpath(p, files).replace(os.sep, '/')
            if not game_reads(game, files, rel):
                continue
            for m in TXT.finditer(data):
                t = m.group(0)
                recs = []
                for r in re.finditer(rb'\n[ \t]*Character[ \t]*\r?\n[ \t]*\{(.*?)\n\}', t, re.S):
                    body, b0 = r.group(1), m.start() + r.start(1)
                    ty = re.search(rb'\bType "([^"]+)"', body); st = re.search(rb'\bSubType "([^"]+)"', body)
                    for fld in LIST_FIELDS:
                        items = list(re.finditer(rb'(?m)^[ \t]*' + fld.encode() + rb' "([^"]+)"[ \t]*\r?$', body))
                        if not (ty and st and items):
                            continue


                        a = items[0].start(); e = items[-1].end()
                        pre = body.rfind(b'\n', 0, max(0, a - 1))
                        while pre > 0 and body[pre + 1:a].strip() in (b'',) or (pre > 0 and body[pre + 1:a].lstrip().startswith(b'//')):
                            nxt = body.rfind(b'\n', 0, pre)
                            if nxt < 0 or not (body[nxt + 1:pre].strip() == b'' or body[nxt + 1:pre].lstrip().startswith(b'//')):
                                break
                            pre = nxt
                        a2 = pre + 1 if pre >= 0 else a
                        while e < len(body) and body[e:e + 1] in (b'\r', b'\n') and body[e + 1:e + 2] in (b'\r', b'\n'):
                            e += 1
                        recs.append({'type': ty.group(1), 'sub': st.group(1).decode(), 'field': fld,
                                     'items': [x.group(1).decode() for x in items], 'off': b0 + a2, 'len': e - a2,
                                     'nl': b'\r\n' if b'\r\n' in body[a:e + 2] else b'\n'})
                for A in recs:
                    for B in recs:
                        if A is B or A['type'] != B['type'] or A['field'] != B['field'] or A['items'] == B['items']:
                            continue
                        new = b''.join(b'\t' + A['field'].encode() + b' "' + x.encode() + b'"' + A['nl'] for x in B['items'])
                        if len(new) > A['len']:
                            continue
                        new = new[:-len(A['nl'])] + b' ' * (A['len'] - len(new)) + A['nl']
                        na, nb = HUNTER_NAMES.get(A['sub'], A['sub']), HUNTER_NAMES.get(B['sub'], B['sub'])
                        out.setdefault(f"Swap powers: {na} uses the {nb}'s {A['field'].lower()}s", []).append(f'FILE {rel} {A["off"]:X} {new.hex().upper()}')
    return out










OPP_CHEATS = (('health', 'HP', 0.5, 'Easier: enemies have half health', False), ('health', 'HP', 2.0, 'Harder: enemies have double health', False),
              ('health', 'HP', 0.5, 'Easier: bosses have half health', True), ('health', 'HP', 2.0, 'Harder: bosses have double health', True),
              ('damage', None, 0.5, 'Easier: enemies hit half as hard', None), ('damage', None, 2.0, 'Harder: enemies hit twice as hard', None),
              ('speed', 'Speed', 2 / 3, 'Easier: slower enemies', None), ('speed', 'Speed', 1.5, 'Harder: faster enemies', None))
ATTR = re.compile(rb'Name\s+"(\w+)"\s*\r?\n\s*BaseValue\s+([-\d.]+)')


def opponent_cheats(game, files=None, cfg=None):
    ""
    files = files or f'/home/user/import/{game}/files'
    if cfg is None:
        try:
            cfg = json.load(open(os.path.join(ROOT, 'config', 'players.json'))).get(game, {}).get('opponents')
        except (OSError, ValueError):
            cfg = None
    if not cfg:
        return {}
    read, unread = {}, []
    for dp, dn, fn in walk(files):
        for f in sorted(fn):
            p = os.path.join(dp, f); rel = os.path.relpath(p, files).replace(os.sep, '/')
            try:
                if os.path.getsize(p) > 80_000_000:
                    continue
            except OSError:
                continue
            (read.__setitem__(rel, p) if game_reads(game, files, rel) else unread.append((rel, p)))
    chars, weap = [], {}
    data_of = {rel: open(p, 'rb').read() for rel, p in read.items()}
    for rel, d in data_of.items():
        for m in re.finditer(rb'Character\r?\n\{(.*?)\r?\n\}', d, re.S):
            c = m.group(1)
            g = lambda k: (re.search(rb'\n\s*' + k + rb'\s+"?([^"\r\n]+)"?', c) or [None, b''])[1].decode().strip()
            chars.append((g(b'Type'), g(b'SubType'), g(b'Attributes'), [w.decode() for w in re.findall(rb'\n\s*Weapon\d\s+"([^"]+)"', c)]))
        if b'MinDamage' in d:
            for k, v, o, s, r in scan_bytes(d):
                if k in ('MinDamage', 'MaxDamage'):
                    weap.setdefault(r.lower(), []).append((rel, o, v))
    ex = re.compile(cfg.get('exclude') or r'^$')
    opp = [c for c in chars if c[0] == cfg.get('type', 'monster') and c[3] and not ex.search(c[2] or c[1])]

    attrs = {}
    names = {(c[2] or c[1]).lower() for c in opp}
    for rel, p in unread:
        n = os.path.splitext(os.path.basename(rel))[0].lower()
        if n not in names or n in attrs:
            continue
        txt = open(p, 'rb').read().rstrip(b'\x00')




        if not ATTR.search(txt):
            continue
        for arel, d in data_of.items():
            i = d.find(txt)
            if i >= 0:
                attrs[n] = [(arel, i + m.start(2), m.group(1).decode(), m.group(2).decode()) for m in ATTR.finditer(txt)]
                break
    boss = float(cfg.get('boss_hp', 1000))
    out = {}
    for fam, key, mult, label, bosses in OPP_CHEATS:
        lines = []
        for c in opp:
            n = (c[2] or c[1]).lower()
            hp = next((float(v) for a, o, k, v in attrs.get(n, []) if k == 'HP'), None)
            if bosses is not None and (hp is None or (hp >= boss) != bosses):
                continue
            if key:
                todo = [(a, o, v) for a, o, k, v in attrs.get(n, []) if k == key]
            else:
                todo = [x for w in c[3] for x in weap.get(w.lower(), [])]
            for a, o, v in todo:
                try:
                    f = float(v)
                except ValueError:
                    continue
                new = same_len(v, f * mult) if f else None
                line = f'FILE {a} {o:X} {new.encode().hex().upper()}' if new and new != v else None
                if line and line not in lines:
                    lines.append(line)
        if lines:
            out[label] = lines
    return out






INI_LINE = re.compile(rb'^[ \t]*([\w.]+)[ \t]*=[ \t]*([-]?\d*\.?\d+)', re.M)
INI_SEC = re.compile(rb'^[ \t]*\[([^\]\r\n]+)\]', re.M)


def tuning_cheats(game, files=None, rules=None):
    import fnmatch
    files = files or f'/home/user/import/{game}/files'
    if rules is None:
        try:
            rules = json.load(open(os.path.join(ROOT, 'config', 'players.json'))).get(game, {}).get('tuning') or []
        except (OSError, ValueError):
            rules = []
    if not rules:
        return {}
    paths = []
    for dp, dn, fn in walk(files):
        for f in fn:
            paths.append(os.path.relpath(os.path.join(dp, f), files).replace(os.sep, '/'))
    out = {}
    for r in rules:
        globs = r['files'].split('|')
        krx = re.compile(r['keys']); srx = re.compile(r['sections']) if r.get('sections') else None
        lines = []
        for rel in sorted(paths):
            if not any(fnmatch.fnmatch(rel.lower(), g.lower()) for g in globs) or not game_reads(game, files, rel):
                continue
            if r.get('with') and not os.path.exists(os.path.join(files, os.path.dirname(rel), r['with'])):
                continue
            d = open(os.path.join(files, rel), 'rb').read()
            secs = [(m.start(), m.group(1).decode('latin1')) for m in INI_SEC.finditer(d)]
            for m in INI_LINE.finditer(d):
                k, v = m.group(1).decode('latin1'), m.group(2).decode('latin1')
                if not krx.search(k):
                    continue
                if srx is not None:
                    sec = ''
                    for pos, s in secs:
                        if pos > m.start():
                            break
                        sec = s
                    if not srx.search(sec):
                        continue
                try:
                    f = float(v)
                except ValueError:
                    continue
                want = float(r['set']) if 'set' in r else f * float(r['mult'])
                new = same_len(v, want)
                if new is not None and new.strip() != v and float(new) != f:
                    lines.append(f'FILE {rel} {m.start(2):X} {new.encode().hex().upper()}')
        if lines:
            out[r['label']] = lines
    return out


def rarc_member_offsets(data):
    ""

    import struct
    if data[:4] != b'RARC':
        return {}
    data_off = struct.unpack('>I', data[12:16])[0] + 0x20
    nn, noff, ne, eoff, ssz, soff = struct.unpack('>IIIIII', data[0x20:0x38])
    noff += 0x20; eoff += 0x20; soff += 0x20
    name = lambda o: data[soff + o:data.index(b'\0', soff + o)].decode('latin-1')
    nodes = [struct.unpack('>4sIHHI', data[noff + 16 * i:noff + 16 * i + 16]) for i in range(nn)]
    out = {}
    def walk(ni, prefix, depth=0):
        if depth > 32:
            return
        _, _, _, cnt, first = nodes[ni]
        for k in range(first, first + cnt):
            _, _, fl_name, doff, size = struct.unpack('>HHIII', data[eoff + 20 * k:eoff + 20 * k + 16])
            flags, nm = fl_name >> 24, name(fl_name & 0xFFFFFF)
            if nm in ('.', '..'):
                continue
            if flags & 0x02:
                walk(doff, prefix + nm + '/', depth + 1)
            elif data[data_off + doff:data_off + doff + 4] != b'Yaz0':
                out[(prefix + nm).lower()] = (data_off + doff, size)
    walk(0, '')
    return out


ITEM_WHEN = {}


def dol_word(files, addr):
    ""
    import struct
    try:
        d = open(os.path.join(os.path.dirname(os.path.abspath(files)), 'sys', 'main.dol'), 'rb').read()
    except OSError:
        return None
    offs = struct.unpack('>18I', d[0:72]); addrs = struct.unpack('>18I', d[72:144]); sizes = struct.unpack('>18I', d[144:216])
    for o, ad, sz in zip(offs, addrs, sizes):
        if sz and ad <= addr and addr + 4 <= ad + sz:
            return struct.unpack('>I', d[o + addr - ad:o + addr - ad + 4])[0]
    return None


def slot_blocks(d):
    ""

    out, o = [], 1
    for _ in range(d[0] if d else 0):
        if o + 2 > len(d):
            return []
        n, m = d[o], d[o + 1]
        if o + 2 + n * m > len(d):
            return []
        out.append((o, n, m)); o += 2 + n * m
    return out if o == len(d) else []


def item_cheats(game, files=None, cfg=None):
    ""



    files = files or f'/home/user/import/{game}/files'
    if cfg is None:
        try:
            cfg = json.load(open(os.path.join(ROOT, 'config', 'players.json'))).get(game, {}).get('items')
        except (OSError, ValueError):
            cfg = None
    if not cfg:
        return {}
    arc_rel = cfg['archive']
    p = os.path.join(files, arc_rel)
    if not os.path.exists(p) or not game_reads(game, files, arc_rel):
        return {}
    data = open(p, 'rb').read()
    mem = rarc_member_offsets(data)
    rows = cfg['rows']
    cpu = set(cfg.get('cpu_tables', []))
    groups = {k: [i for i, r in enumerate(rows) if r == k] for k in set(rows) if k}
    special = [i for i, r in enumerate(rows) if r in set(cfg.get('specials', []))]
    def patch(want, who):
        ""
        lines = []
        for m_name in cfg['members']:
            if m_name.lower() not in mem:
                continue
            base, size = mem[m_name.lower()]
            d = data[base:base + size]
            for t, (o, n, m) in enumerate(slot_blocks(d)):
                if m < len(rows) - 8 or n < 1:
                    continue
                if (who == 'you' and t in cpu) or (who == 'cpu' and t not in cpu):
                    continue
                new = bytearray(d[o + 2:o + 2 + n * m]); mask = bytearray(n * m)
                for r in range(min(m, len(rows))):
                    for i in range(n):
                        v = want(r, i, n, new[r * n + i])
                        if v is not None:
                            new[r * n + i] = max(0, min(255, int(v))); mask[r * n + i] = 1





                k = 0
                while k < len(new):
                    if not mask[k]:
                        k += 1; continue
                    e = k
                    while e < len(new) and mask[e] and e - k < 96:
                        e += 1
                    lines.append(f'FILE {arc_rel} {base + o + 2 + k:X} {bytes(new[k:e]).hex().upper()}')
                    k = e
        return lines




    out = {}
    names = [k for k in dict.fromkeys(r for r in rows if r)]




    for pw in cfg.get('program_writes', []):
        lines = []


        if any(dol_word(files, int(a, 16)) != int(own, 16) for a, own in pw.get('guard', [])):
            continue
        for addr, own, val in pw.get('writes', []):
            a = int(addr, 16)
            if dol_word(files, a) != int(own, 16):
                lines = []; break

            lines.append(f'{"GECKO" if pw.get("lines") else "AR"} {0x04000000 | (a & 0x01FFFFFF):08X} {int(val, 16):08X}')
        if lines or (pw.get('guard') and pw.get('lines') and not pw.get('writes')):
            out[pw['label']] = lines + list(pw.get('lines', []))
            ITEM_WHEN[pw['label']] = pw.get('when', 'next race')
    MASTER = 'Boxes give ONLY what you pick below (switches on by itself)'
    out[MASTER] = patch(lambda r, i, n, v: 0, 'everyone')





    so = cfg.get('sold_out')
    if so and so in groups:
        sok = set(groups[so])
        SOLD = f'Sold-out picks give {so}, not bananas'
        out[SOLD] = patch(lambda r, i, n, v, sok=sok: 1 if r in sok else None, 'everyone')




        sw = cfg.get('sold_out_switch')
        if sw:
            EMPTY = f'Empty rolls give {so}, not bananas (double boxes, CPU racers)'
            out[EMPTY] = [f'AR {0x04000000 | (int(sw["word"], 16) & 0x01FFFFFF):08X} {int(sw["value"]):08X}']
            out[SOLD] = out[SOLD] + [f'NEEDS {EMPTY}']
    spn = set(cfg.get('specials', []))
    for item in names:
        keep = set(groups[item])


        tag = ' (a special)' if item in spn else ''
        out[f'Boxes give: {item}{tag}'] = patch(lambda r, i, n, v, keep=keep: 100 if r in keep else None, 'everyone')
    if special:
        sp = set(special)
        out['Boxes give: all character specials'] = patch(lambda r, i, n, v: 100 if r in sp else None, 'everyone')


    for item in (names if cfg.get('deselect') else []):
        drop = set(groups[item])
        out[f'No {item} in item boxes'] = patch(lambda r, i, n, v, drop=drop: 0 if r in drop else None, 'everyone')
    if groups.get('Spiny shells'):
        sp = set(groups['Spiny shells'])
        out['Harder: Spiny shells 3x as often (everyone)'] = patch(lambda r, i, n, v: v * 3 if r in sp else None, 'everyone')



    out['Your picks count for players only (CPU racers keep the normal items)'] = patch(lambda r, i, n, v: v, 'cpu')
    out['Your picks count for CPU racers only (you keep the normal items)'] = patch(lambda r, i, n, v: v, 'you')
    def last_place(who):
        lines = []
        for m_name in cfg['members']:
            if m_name.lower() not in mem:
                continue
            base, size = mem[m_name.lower()]
            d = data[base:base + size]
            for t, (o, n, m) in enumerate(slot_blocks(d)):
                if m < len(rows) - 8 or n < 2 or (who == 'you') == (t in cpu):
                    continue
                col = [d[o + 2 + r * n + (n - 1 if who == 'you' else 0)] for r in range(m)]
                new = bytes(col[r] for r in range(m) for _ in range(n))
                old = d[o + 2:o + 2 + n * m]
                if new != old and any(col):
                    for q in range(0, len(new), 96):
                        lines.append(f'FILE {arc_rel} {base + o + 2 + q:X} {new[q:q + 96].hex().upper()}')
        return lines
    out['Easier: you get the items of last place'] = last_place('you')
    out['Easier: CPU racers get the items of first place'] = last_place('cpu')
    out = {k: v for k, v in out.items() if v}




    nd = cfg.get('needs', {})
    def need(label, deps):
        if label in out:
            out[label] = out[label] + [f'NEEDS {d}' for d in dict.fromkeys(deps) if d in out and d != label]
    if cfg.get('sold_out') and f"Sold-out picks give {cfg['sold_out']}, not bananas" in out:
        need(MASTER, [f"Sold-out picks give {cfg['sold_out']}, not bananas"])
    for item in names:
        need(f'Boxes give: {item}{" (a special)" if item in spn else ""}',
             [MASTER] + (nd.get('special', []) if item in spn else []) + nd.get('items', {}).get(item, []))
    need('Boxes give: all character specials', [MASTER] + nd.get('special', []))


    def excl(a, b):
        if a in out and b in out:
            out[a] = out[a] + [f'EXCLUDES {b}']; out[b] = out[b] + [f'EXCLUDES {a}']
    excl('Your picks count for players only (CPU racers keep the normal items)', 'Your picks count for CPU racers only (you keep the normal items)')
    done = set()
    for pw in cfg.get('program_writes', []):
        for other in pw.get('excludes', []):
            if frozenset((pw['label'], other)) not in done:
                done.add(frozenset((pw['label'], other))); excl(pw['label'], other)


    def group(label, g):
        if label in out and g:
            out[label] = out[label] + [f'GROUP {g}']
    for pw in cfg.get('program_writes', []):
        group(pw['label'], pw.get('group'))
    for label in list(out):
        if label == MASTER or label.startswith(('Boxes give: ', 'No ', 'Sold-out picks give ', 'Empty rolls give ')):
            group(label, 'Pick what the item boxes give')
        elif label.startswith('Your picks count for '):
            group(label, 'Who your picks are for')
        elif label.startswith(('Harder: ', 'Easier: ')):
            group(label, 'Easier / harder')
    pre = {}
    for pr in cfg.get('presets', []):
        if all(d in out for d in pr['needs']):
            pre[pr['label']] = [f'NEEDS {d}' for d in pr['needs']]
    return {**pre, **out}








KART_WHEN = 'next race'


def kart_cheats(game, files=None, cfg=None):
    import fnmatch
    import struct
    files = files or f'/home/user/import/{game}/files'
    if cfg is None:
        try:
            cfg = json.load(open(os.path.join(ROOT, 'config', 'players.json'))).get(game, {}).get('kart_stats')
        except (OSError, ValueError):
            cfg = None
    if not cfg:
        return {}
    p = os.path.join(files, cfg['archive'])
    if not os.path.exists(p) or not game_reads(game, files, cfg['archive']):
        return {}
    data = open(p, 'rb').read()
    mem = sorted((k, o, n) for k, (o, n) in rarc_member_offsets(data).items() if fnmatch.fnmatch(k, cfg['glob']))
    if not mem:
        return {}
    top = [int(x, 16) for x in cfg['fields']['top']]; acc = [int(x, 16) for x in cfg['fields']['accel']]
    lo = min(top + acc); hi = max(top + acc) + 4
    def rf(o):
        return struct.unpack('>f', data[o:o + 4])[0]
    def cheat(fn, fields):
        ""

        a = min(fields); b = max(fields) + 4
        L = []
        for k, o, n in mem:
            new = bytearray(data[o + a:o + b])
            for f in fields:
                new[f - a:f - a + 4] = struct.pack('>f', fn(k, f, rf(o + f)))
            if bytes(new) != data[o + a:o + b]:
                L.append(f'FILE {cfg["archive"]} {o + a:X} {bytes(new).hex().upper()}')
        return L
    best = {}
    for k, o, n in mem:
        mini = k.endswith('_mini.set')
        for f in top + acc:
            best[(mini, f)] = max(best.get((mini, f), -1e9), rf(o + f))
    out = {}
    for x in (1.25, 1.5):
        out[f'Every kart: top speed x{x:g}'] = cheat(lambda k, f, v: v * x, top)
    for x in (1.5, 2):
        out[f'Every kart: acceleration x{x:g}'] = cheat(lambda k, f, v: v * x, acc)
    mx = 'Every kart: max stats (best top speed + best acceleration)'
    out[mx] = cheat(lambda k, f, v: best[(k.endswith('_mini.set'), f)], top + acc)
    out = {k: v for k, v in out.items() if v}
    if mx in out:
        for k in out:
            if k != mx:
                out[k] = out[k] + [f'EXCLUDES {mx}']; out[mx] = out[mx] + [f'EXCLUDES {k}']
    return out






def _fbits(x):
    import struct
    return struct.unpack('>I', struct.pack('>f', x))[0]




def ppc_asm(src):
    def reg(t):
        return int(t.strip().lstrip('r'))

    def num(t):
        return int(t.strip(), 0)

    def mem(t):
        d, r = t.strip().rstrip(')').split('(')
        return num(d) & 0xFFFF, reg(r)
    lines = [l.split('#')[0].strip() for l in src.strip().splitlines()]
    lines = [l for l in lines if l]
    lab, pc = {}, 0
    for l in lines:
        if l.endswith(':'):
            lab[l[:-1]] = pc
        else:
            pc += 4
    out, pc = [], 0
    D = lambda op, rt, ra, d: (op << 26) | (rt << 21) | (ra << 16) | (d & 0xFFFF)
    for l in lines:
        if l.endswith(':'):
            continue
        op, _, rest = l.partition(' ')
        a = [x.strip() for x in rest.split(',')] if rest else []
        if op == 'lis':
            w = D(15, reg(a[0]), 0, num(a[1]))
        elif op == 'li':
            w = D(14, reg(a[0]), 0, num(a[1]))
        elif op in ('addi', 'mulli', 'ori'):
            w = {'addi': D(14, reg(a[0]), reg(a[1]), num(a[2])), 'mulli': D(7, reg(a[0]), reg(a[1]), num(a[2])),
                 'ori': D(24, reg(a[1]), reg(a[0]), num(a[2]))}[op]
        elif op in ('lwz', 'lbz', 'lhz', 'stb', 'sth', 'stw'):
            d, ra = mem(a[1])
            w = D({'lwz': 32, 'lbz': 34, 'lhz': 40, 'stb': 38, 'sth': 44, 'stw': 36}[op], reg(a[0]), ra, d)
        elif op == 'add':
            w = (31 << 26) | (reg(a[0]) << 21) | (reg(a[1]) << 16) | (reg(a[2]) << 11) | (266 << 1)
        elif op == 'andi.':
            w = D(28, reg(a[1]), reg(a[0]), num(a[2]))
        elif op == 'cmpw':
            w = (31 << 26) | (reg(a[0]) << 16) | (reg(a[1]) << 11)
        elif op in ('cmpwi', 'cmplwi'):
            w = D(11 if op == 'cmpwi' else 10, 0, reg(a[0]), num(a[1]))
        elif op == 'srwi':
            n = num(a[2]); w = (21 << 26) | (reg(a[1]) << 21) | (reg(a[0]) << 16) | ((32 - n) << 11) | (n << 6) | (31 << 1)
        elif op in ('mtctr', 'mtlr', 'mflr'):
            spr = 9 if op == 'mtctr' else 8
            w = (31 << 26) | (reg(a[0]) << 21) | (spr << 16) | ((339 if op == 'mflr' else 467) << 1)
        elif op == 'bctrl':
            w = 0x4E800421
        elif op == 'blr':
            w = 0x4E800020
        elif op in ('b', 'beq', 'bne', 'blt', 'bge'):
            off = lab[a[0]] - pc
            if op == 'b':
                w = (18 << 26) | (off & 0x03FFFFFC)
            else:
                bo, bi = {'beq': (12, 2), 'bne': (4, 2), 'blt': (12, 0), 'bge': (4, 0)}[op]
                w = (16 << 26) | (bo << 21) | (bi << 16) | (off & 0xFFFC)
        else:
            raise ValueError(f'ppc_asm: {op} not known')
        out.append(w); pc += 4
    return out


def gecko_c0(words):
    ""



    calls = any(x == 0x4E800421 or (x >> 26 == 18 and x & 1) for x in words)
    if calls and not any((x & 0xFC1FFFFF) == 0x7C0802A6 for x in words):
        raise ValueError('gecko_c0: the routine calls a function but never saves LR (mflr): its blr would loop')
    w = list(words) + ([0x60000000] if len(words) % 2 else [])
    return [f'GECKO C0000000 {len(w) // 2:08X}'] + [f'GECKO {w[i]:08X} {w[i + 1]:08X}' for i in range(0, len(w), 2)]


def j_ok(cfg):
    return bool(cfg.get('jump'))


def player_cheats(game, cfg=None):
    if cfg is None:
        try:
            cfg = json.load(open(os.path.join(ROOT, 'config', 'players.json'))).get(game, {})
        except (OSError, ValueError):
            cfg = {}
    ptr = cfg.get('player_ptr')
    if not ptr:
        return {}, {}
    head = [f'GECKO 48000000 {int(ptr, 16):08X}', 'GECKO DE000000 80008180']
    out, grp = {}, {}
    hl = cfg.get('health') or {}
    fall_guard = []
    fg = hl.get('fall_guard')
    if fg and j_ok(cfg):









        ho = int(hl['offset'], 16); hw = int(fg['word'], 16); cw = int(fg['count'], 16); sp = int(cfg['jump']['speed'], 16)
        pp = int(ptr, 16)
        src = f"""
            lis r12, {(pp >> 16) + (1 if pp & 0x8000 else 0):#x}
            lwz r11, {pp & 0xFFFF:#x}(r12)
            srwi r0, r11, 23
            cmplwi r0, 0x100
            blt out
            cmplwi r0, 0x103
            bge out
            lwz r10, {sp:#x}(r11)
            lwz r9, {ho:#x}(r11)
            lis r12, {(hw >> 16) + (1 if hw & 0x8000 else 0):#x}
            lwz r8, {hw & 0xFFFF:#x}(r12)
            lwz r7, {cw & 0xFFFF:#x}(r12)
            cmpwi r10, 0
            bne air
            cmplwi r7, 0
            beq ground
            addi r7, r7, -1
            stw r7, {cw & 0xFFFF:#x}(r12)
            b keep
        ground:
            cmpwi r9, 1
            blt out
            stw r9, {hw & 0xFFFF:#x}(r12)
            b out
        air:
            li r7, {fg['frames']}
            stw r7, {cw & 0xFFFF:#x}(r12)
        keep:
            cmpwi r8, 1
            blt out
            cmpw r9, r8
            bge out
            stw r8, {ho:#x}(r11)
        out:
            blr"""
        if hw >> 16 != cw >> 16:
            raise ValueError('fall_guard: word and count must share their upper half')
        fall_guard = gecko_c0(ppc_asm(src))
    if hl:
        lab = "Can't be hurt (health stays full)"
        out[lab] = head + [f'GECKO {0x14000000 | int(hl["offset"], 16):08X} {_fbits(hl["full"]):08X}', 'GECKO E0000000 80008000']
        grp[lab] = 'Bond'
    j = cfg.get('jump')
    if j:
        sp = int(j['speed'], 16); fl = int(j['flag'], 16) & 0x01FFFFFF
        for h in j['heights']:
            v = j['v0'] * h ** 0.5
            lab = f'Jump height {round(h * 100):d}%'
            out[lab] = head + [f'GECKO {0x20000000 | fl:08X} 00000000',
                               f'GECKO {0x34000000 | sp:08X} {_fbits(j["first_min"]):08X}',
                               f'GECKO {0x36000000 | sp:08X} {_fbits(j["v0"]) + 1:08X}',
                               f'GECKO {0x14000000 | sp:08X} {_fbits(v):08X}',
                               f'GECKO {0x04000000 | fl:08X} 00000001', 'GECKO E2000003 00000000',
                               f'GECKO {0x30000000 | sp:08X} 00000000',
                               f'GECKO {0x04000000 | fl:08X} 00000000', 'GECKO E0000000 80008000'] + fall_guard
            grp[lab] = 'Jump'
    mj = (j or {}).get('midair')
    if mj:
        pad = int(mj['pad'], 16) & 0x01FFFFFF; bit = int(mj['bit'], 16); prev = int(mj['prev'], 16) & 0x01FFFFFF
        msk = (~bit & 0xFFFF) << 16
        for h in mj['heights']:
            lab = f'Mid-air jump (press jump in the air) {round(h * 100):d}%'



            used = int(mj['used'], 16) & 0x01FFFFFF






            air = int(mj['air'], 16); pa = 0x80000000 | pad; pv = 0x80000000 | prev; us = 0x80000000 | used
            if len({pa >> 16, pv >> 16, us >> 16, air >> 16}) != 1 and not (pa >> 16 != pv >> 16 and len({pv >> 16, us >> 16, air >> 16}) == 1):
                raise ValueError('midair: prev / used / air must share their upper half')
            vb = _fbits(j["v0"] * h ** 0.5); pp = int(ptr, 16)
            hi = lambda a: (a >> 16) + (1 if a & 0x8000 else 0)
            src = f"""
                lis r12, {hi(pp):#x}
                lwz r11, {pp & 0xFFFF:#x}(r12)
                srwi r0, r11, 23
                cmplwi r0, 0x100
                blt out
                cmplwi r0, 0x103
                bge out
                lwz r10, {sp:#x}(r11)
                lis r12, {hi(pa):#x}
                lhz r9, {pa & 0xFFFF:#x}(r12)
                lis r12, {hi(pv):#x}
                lhz r8, {pv & 0xFFFF:#x}(r12)
                lwz r7, {us & 0xFFFF:#x}(r12)
                lwz r6, {air & 0xFFFF:#x}(r12)
                sth r9, {pv & 0xFFFF:#x}(r12)
                cmpwi r10, 0
                bne up
                li r0, 0
                stw r0, {us & 0xFFFF:#x}(r12)
                stw r0, {air & 0xFFFF:#x}(r12)
                b out
            up:
                li r0, 1
                stw r0, {air & 0xFFFF:#x}(r12)
                cmpwi r6, 0
                beq out
                cmpwi r7, 0
                bne out
                andi. r0, r9, {bit:#x}
                beq out
                andi. r0, r8, {bit:#x}
                bne out
                lis r5, {vb >> 16:#x}
                ori r5, r5, {vb & 0xFFFF:#x}
                cmpw r10, r5
                bge out
                stw r5, {sp:#x}(r11)
                li r0, 1
                stw r0, {us & 0xFFFF:#x}(r12)
            out:
                blr"""
            out[lab] = gecko_c0(ppc_asm(src)) + fall_guard
            grp[lab] = 'Jump'
    gv = cfg.get('gravity')
    j = cfg.get('jump') or {}
    sp = int(j.get('speed', '0'), 16)
    if gv:
        ga = int(gv['addr'], 16) & 0x01FFFFFF
        for k in gv['levels']:
            lab = f'Gravity {round(k * 100):d}%'


            tk = []
            if j and k != 1:




                gf = int(gv['flag'], 16) & 0x01FFFFFF; v0k = j['v0'] * k
                tk = head + [f'GECKO {0x20000000 | gf:08X} 00000000',
                             f'GECKO {0x34000000 | sp:08X} {_fbits(v0k - 9.8 * k * 0.05):08X}',
                             f'GECKO {0x36000000 | sp:08X} {_fbits(v0k) + 1:08X}',
                             f'GECKO {0x14000000 | sp:08X} {_fbits(j["v0"]):08X}',
                             f'GECKO {0x04000000 | gf:08X} 00000001', 'GECKO E2000003 00000000',
                             f'GECKO {0x30000000 | sp:08X} 00000000',
                             f'GECKO {0x04000000 | gf:08X} 00000000', 'GECKO E0000000 80008000']
            out[lab] = [f'GECKO {0x04000000 | ga:08X} {_fbits(gv["value"] * k):08X}'] + tk + (fall_guard if k > 1 else [])
            grp[lab] = 'World'
    a = cfg.get('ammo_slots')
    if a:
        L = list(head)
        first = int(a['first'], 16); sc = int(a['scratch'], 16); fg = int(a['flags'], 16) & 0x01FFFFFF
        for i in range(a['count']):
            s = first + a['stride'] * i; F = fg + 2 * i
            L += [f'GECKO {0x3A000000 | (s + a["owned"]):08X} 00000100', f'GECKO {0x02000000 | F:08X} 00000000',
                  'GECKO E2000001 00000000',
                  f'GECKO {0x38000000 | (s + a["owned"]):08X} 00000100',
                  f'GECKO {0x28000000 | F:08X} 00000000', f'GECKO 82010000 {s + a["clip"]:08X}',
                  f'GECKO 84000000 {sc + i:08X}', f'GECKO {0x02000000 | F:08X} 00000001', 'GECKO E2000001 00000000',
                  f'GECKO 82000000 {sc + i:08X}', f'GECKO 84010000 {s + a["clip"]:08X}', 'GECKO E2000001 00000000']
        L += [f'GECKO {0x14000000 | int(r, 16):08X} 00000063' for r in a.get('reserve', [])]
        out['Unlimited ammo (clips stay full, no reloads)'] = L + ['GECKO E0000000 80008000']
        grp['Unlimited ammo (clips stay full, no reloads)'] = 'Weapons'
    w = cfg.get('weapons')
    if w:



        hi, lo = (int(cfg['player_ptr'], 16) + 0x8000) >> 16, int(cfg['player_ptr'], 16) & 0xFFFF
        dh, dl = (int(w['defs'], 16) + 0x8000) >> 16, int(w['defs'], 16) & 0xFFFF
        fh, fl = int(w['loaded_fn'], 16) >> 16, int(w['loaded_fn'], 16) & 0xFFFF
        src = f'''
            mflr r26                       # (the call below changes LR: kept for the blr)
            lis r31, {hi:#x}
            lwz r31, {lo:#x}(r31)          # the player object
            srwi r0, r31, 25
            cmpwi r0, 0x40                 # in RAM (80000000-81FFFFFF)?
            bne end
            addi r31, r31, {int(w['inv'], 16):#x}
            lis r30, {dh:#x}
            addi r30, r30, {dl:#x}         # the weapon definitions
            li r29, {w['first']}
        loop:
            mulli r28, r29, {w['stride']}
            add r28, r28, r30
            lbz r0, {int(w['is_weapon'], 16):#x}(r28)
            cmpwi r0, 0
            beq next
            lhz r27, {int(w['slot'], 16):#x}(r28)
            mulli r27, r27, 12
            add r27, r27, r31
            lbz r0, {int(w['owned'], 16):#x}(r27)
            cmpwi r0, 0
            bne next
            lwz r3, {int(w['skin'], 16):#x}(r28)
            cmpwi r3, 0
            beq next
            lis r12, {fh:#x}
            ori r12, r12, {fl:#x}
            mtctr r12
            bctrl                          # the game's own "is this model loaded"
            cmpwi r3, 0
            beq next
            li r0, 1
            stb r0, {int(w['owned'], 16):#x}(r27)
            lhz r0, {int(w['clip_size'], 16):#x}(r28)
            sth r0, {int(w['clip'], 16):#x}(r27)
        next:
            addi r29, r29, 1
            cmpwi r29, {w['last'] + 1}
            blt loop
        end:
            mtlr r26
            blr'''
        out['All weapons (those this level has)'] = gecko_c0(ppc_asm(src)) + (
            [f'GECKO {0x04000000 | (int(w["spawn_word"], 16) & 0x01FFFFFF):08X} 00000001'] if w.get('spawn_word') else [])
        grp['All weapons (those this level has)'] = 'Weapons'
        cs = []
        for i, c in sorted((int(k), v) for k, v in (w.get('clip_sizes') or {}).items()):
            a2 = int(w['defs'], 16) + w['stride'] * i + int(w['clip_size'], 16)
            cs.append(f'AR {0x02000000 | (a2 & 0x01FFFFFF):08X} {2 * c:08X}')
        if cs:
            out['Clips hold twice as much'] = cs
            grp['Clips hold twice as much'] = 'Weapons'
    return out, grp


def write(game, tables, found):
    os.makedirs(os.path.join(ROOT, 'config', 'gamedata'), exist_ok=True)
    os.makedirs(os.path.join(ROOT, 'config', 'tablecheats'), exist_ok=True)
    rep = {'game': game, 'tables': tables,
           'families': {f: [{'file': a, 'offset': f'{b:X}', 'value': c, 'key': d, 'section': e, 'record': g}
                            for a, b, c, d, e, g in v] for f, v in found.items()}}
    json.dump(rep, open(os.path.join(ROOT, 'config', 'gamedata', game + '.json'), 'w'), indent=1)


    grp = {}
    ch = cheat_lines(found); grp.update({k: 'Weapons' for k in ch})
    part = list_swaps(game, FILES.get(game)); grp.update({k: 'Swap powers' for k in part}); ch.update(part)
    part = tuning_cheats(game, FILES.get(game)); grp.update({k: 'Tuning' for k in part}); ch.update(part)
    part = opponent_cheats(game, FILES.get(game)); grp.update({k: 'Easier / harder' for k in part}); ch.update(part)
    grp.update({k: 'Easier / harder' for k in ch if k.startswith(('Easier: ', 'Harder: '))})
    items = item_cheats(game, FILES.get(game))
    ch.update(items)
    karts = kart_cheats(game, FILES.get(game))
    grp.update({k: 'Kart speed' for k in karts}); ch.update(karts)
    pch, pgrp = player_cheats(game); grp.update(pgrp); ch.update(pch)
    ch = clean_list(game, ch)
    dst = os.path.join(ROOT, 'config', 'tablecheats', game + '.txt')
    if ch:
        with open(dst, 'w') as f:
            f.write(f'# written by tools/gamedata.py scan {game}: cheats from the game\'s own tables (each takes effect when the game next loads the file)\n')
            for label, lines in ch.items():
                when = ITEM_WHEN.get(label, 'next race') if label in items else KART_WHEN if label in karts else 'next level'
                when = 'at once' if label in pch else when
                if label in grp and not any(l.startswith('GROUP ') for l in lines):
                    lines = list(lines) + [f'GROUP {grp[label]}']
                f.write(f'${label} {{{when}}}\n' + '\n'.join(lines) + '\n')
    elif os.path.exists(dst):
        os.remove(dst)
    return ch






IMPORT_STAMP = 'gamedata_stamp.json'





PC_MADE = (r'config/[^/]+\.sdk\.names', r'config/gamedata/[^/]+', r'config/tablecheats/[^/]+', r'config/gamefiles/[^/]+')


def pc_made(rel):
    return any(re.fullmatch(p, rel.replace(os.sep, '/')) for p in PC_MADE)


def settings_name(game):
    ""

    try:
        rows = json.load(open(os.path.join(ROOT, 'config', 'games.json'), encoding='utf-8'))['games']
        return next((g['pc'] for g in rows if g.get('cloud') == game and g.get('pc')), game)
    except (OSError, ValueError, KeyError, TypeError):
        return game


def wanted(game):
    ""


    try:
        if isinstance(json.load(open(os.path.join(ROOT, 'config', 'players.json'), encoding='utf-8')).get(game), dict):
            return True
    except (OSError, ValueError):
        pass
    return os.path.exists(os.path.join(ROOT, 'config', 'gamefiles', game + '.txt'))


def import_key(game, files):
    ""

    h = hashlib.sha1(open(os.path.abspath(__file__), 'rb').read())
    try:
        cfg = json.load(open(os.path.join(ROOT, 'config', 'players.json'), encoding='utf-8')).get(game)
    except (OSError, ValueError):
        cfg = None
    h.update(json.dumps(cfg, sort_keys=True).encode())
    for sub in ('gamefiles', 'gamecheats', 'autocheats'):
        try:
            h.update(b'\0' + sub.encode() + b'\0' + open(os.path.join(ROOT, 'config', sub, game + '.txt'), 'rb').read())
        except OSError:
            h.update(b'\0' + sub.encode() + b'\0-')
    discs = [(os.path.join(os.path.dirname(files), 'sys', 'main.dol'), 'sys/main.dol')]
    discs += [(os.path.join(dp, f), os.path.relpath(os.path.join(dp, f), files).replace(os.sep, '/')) for dp, dn, fn in walk(files) for f in fn]
    for p, rel in discs:
        try:
            st = os.stat(p)
        except OSError:
            continue
        h.update(f'{rel}|{st.st_size}|{st.st_mtime_ns}\n'.encode())
    return h.hexdigest()


def at_import(game, files, stamp_dir=None):
    ""

    if not wanted(game):
        return None
    lists = (os.path.join(ROOT, 'config', 'gamedata', game + '.json'), os.path.join(ROOT, 'config', 'tablecheats', game + '.txt'))
    sp = os.path.join(stamp_dir, IMPORT_STAMP) if stamp_dir else None
    key = import_key(game, files)
    try:
        st = json.load(open(sp)) if sp else {}
    except (OSError, ValueError):
        st = {}
    n = st.get('cheats') if isinstance(st, dict) else None
    if isinstance(n, int) and st.get('key') == key and os.path.exists(lists[0]) and os.path.exists(lists[1]) == (n > 0):
        return 'kept', n
    tables, found = scan(game, files)
    ch = write(game, tables, found)
    if sp:
        try:
            json.dump({'key': key, 'cheats': len(ch), 'game': game}, open(sp, 'w'), indent=0)
        except OSError:
            pass
    return 'made', len(ch)








def _strength(label):
    ""

    if not re.search(r' x[\d.]+$| \d+%$|^(Easier|Harder): |^Swap powers: ', label):
        return None
    m = re.match(r"Swap powers: (\w+) uses the ", label)
    if m:
        return 'sw:' + m.group(1)
    t = re.sub(r' x[\d.]+$', ' xN', label)
    t = re.sub(r' \d+%$', ' N%', t)
    t = re.sub(r'^(Easier|Harder): ', 'EH: ', t)
    t = re.sub(r'\b(half|double|twice)\b', 'AMT', t)
    t = re.sub(r'\b(slower|faster)\b', 'SPD', t)
    return t if t != label else None


def clean_list(game, ch):
    cfg = json.load(open(os.path.join(ROOT, 'config', 'players.json'))).get(game, {})
    fam = {}
    for k in ch:
        f = _strength(k)
        if f:
            fam.setdefault(f, []).append(k)
    for f, ks in fam.items():
        for a in ks:
            have = {l for l in ch[a] if l.startswith('EXCLUDES ')}
            add = [f'EXCLUDES {b}' for b in ks if b != a and f'EXCLUDES {b}' not in have]
            if add:
                ch[a] = list(ch[a]) + add
    names = set(ch)
    for sub in ('gamecheats', 'autocheats'):
        p = os.path.join(ROOT, 'config', sub, game + '.txt')
        if os.path.exists(p):
            names |= {l[1:].split(' {')[0].strip() for l in open(p, errors='replace') if l.startswith('$')}
    pre = {}
    for pr in cfg.get('presets', []) if 'items' not in cfg else []:
        if all(d in names for d in pr['needs']):
            pre['PRESET: ' + pr['label'] if not pr['label'].startswith('PRESET: ') else pr['label']] = [f'NEEDS {d}' for d in pr['needs']]
    return {**pre, **ch}


def show(game):
    p = os.path.join(ROOT, 'config', 'gamedata', game + '.json')
    if not os.path.exists(p):
        print(f'gamedata: no scan for {game} yet (gamedata.py scan {game})'); return 1
    rep = json.load(open(p))
    print(f'{game}: {len(rep["tables"])} table file(s)')
    for t in rep['tables'][:12]:
        print(f'  {t["file"]}: {t["values"]} values, {t["cheat_values"]} for cheats')
    for fam, vals in rep['families'].items():
        ex = ', '.join(sorted({(v['record'] + ':' if v['record'] else '') + v['key'] + '=' + v['value'] for v in vals})[:4])
        print(f'  {fam:13} {len(vals):5} value(s)  e.g. {ex}')
    return 0


def selftest():
    bad = []
    ini = (b'# header\n[GLOBAL]\nPlr_AimSpeed_X\t\t= 0.1275\nAutoaim_Range\t\t= 25.0\n[CASTLE]\n# THEIR damage to YOU\n'
           b'Plr_DMod_Easy\t\t= 0.6\nPlr_DMod_Hard\t\t= 1.0\nDrone_DMod_Easy = 1.5\nDroneDamage_Easy \t= 1.5\nDroneFiring_TooClose_Damage = 2.0\nRunSpeed = 4.0\n' + b' ' * 120)
    blk = (b'NumWeapons 187\n\nWeapon\n{\n\tIndex 0\n\tTypeName "weapon"\n\tSubTypeName "cosbow"\n\tMinDamage 1.0\n'
           b'\tMaxDamage 4.0\n\tMaxRange 20.0\n\tFireInterval .5\n\tReloadCount 12.0\n\tNeedsAmmo 1\n\tKnockback 15.0\n}\n' + b' ' * 80)
    data = b'\x00\x01BIN' + ini + b'\x00\x00\xff' + blk
    vals = scan_bytes(data)
    keys = {k: (v, o, s, r) for k, v, o, s, r in vals}
    for k, want in (('Plr_DMod_Easy', '0.6'), ('MaxDamage', '4.0'), ('ReloadCount', '12.0'), ('FireInterval', '.5'), ('NeedsAmmo', '1')):
        if keys.get(k, ('',))[0] != want:
            bad.append(f'parse {k}: {keys.get(k)}')
    if 'Index' in keys or 'NumWeapons' in keys:
        bad.append('Index / NumWeapons taken as values')
    if keys.get('MaxDamage', ('', 0, '', ''))[3] != 'cosbow' or keys.get('Plr_DMod_Easy', ('', 0, '', ''))[2] != 'CASTLE':
        bad.append(f'record / section names: {keys.get("MaxDamage")} {keys.get("Plr_DMod_Easy")}')
    o = keys['MaxDamage'][1]
    if data[o:o + 3] != b'4.0':
        bad.append('offset of a value')
    fam = {k: classify(k) for k in keys}
    want = {'Plr_DMod_Easy': 'damage_taken', 'Drone_DMod_Easy': 'damage', 'DroneDamage_Easy': 'damage', 'DroneFiring_TooClose_Damage': None, 'MaxDamage': 'damage', 'MaxRange': 'range',
            'Autoaim_Range': 'range', 'ReloadCount': 'clip', 'NeedsAmmo': 'no_ammo', 'FireInterval': 'fire_rate',
            'Knockback': 'knockback', 'RunSpeed': 'speed', 'Plr_AimSpeed_X': None}
    for k, w in want.items():
        if fam.get(k) != w:
            bad.append(f'family of {k}: {fam.get(k)} (want {w})')
    for old, v, w in (('4.0', 8, '8.0'), ('4.0', 20, '20.'), ('12.0', 36, '36.0'), ('.5', 0.25, '.25'[:2].rjust(2)),
                      ('0.6', 0.3, '0.3'), ('1', 0, '0'), ('20.0', 40, '40.0'), ('15.0', 45, '45.0'), ('9', 99, None)):
        got = same_len(old, v)
        if (w is None and got is not None) or (w is not None and (got is None or len(got) != len(old) or abs(float(got) - v) > 0.06)):
            bad.append(f'same_len({old!r}, {v}) = {got!r}')
    tabs, found = [], {}
    for k, v, o, s, r in vals:
        f = classify(k)
        if f:
            found.setdefault(f, []).append(('Data/x.txt', o, v, k, s, r))
    ch = cheat_lines(found)
    for label in ('Weapon damage x2', 'Damage you take x0 (no damage)', 'Clip size x3', 'No ammo needed', 'Fire rate x2'):
        if label not in ch:
            bad.append(f'cheat {label!r} missing ({list(ch)})')
    nl = ch.get('No ammo needed', [''])[0].split()
    if nl[:2] != ['FILE', 'Data/x.txt'] or int(nl[2], 16) != keys['NeedsAmmo'][1] or nl[3] != '30':
        bad.append(f'FILE line {nl}')
    d2 = next((l for l in ch.get('Weapon damage x2', []) if int(l.split()[2], 16) == keys['MaxDamage'][1]), '')
    if not d2 or bytes.fromhex(d2.split()[3]) != b'8.0':
        bad.append(f'damage x2 line for MaxDamage 4.0: {d2!r}')
    if any(int(l.split()[2], 16) == keys['Plr_DMod_Easy'][1] for l in ch.get('Weapon damage x2', [])):
        bad.append('"damage you take" changed by Weapon damage x2')

    import tempfile
    td = tempfile.mkdtemp(prefix='gamedata_'); os.makedirs(os.path.join(td, 'Media'))
    recs = (b'\x00\x00NumCharacters 2\r\n\r\nCharacter\r\n{\r\n\tIndex 0\r\n\tType "hunter"\r\n\tSubType "biker"\r\n\tSightConeLength 30\r\n\r\n'
            b'\tEdge "CLEAV01"\r\n\tEdge "SMITE01"\r\n\tEdge "WARD01"\r\n\r\n\tCombatValue 105\r\n}\r\nCharacter\r\n{\r\n\tIndex 2\r\n\tType "hunter"\r\n'
            b'\tSubType "priest"\r\n\tSightConeLength 30\r\n\r\n\tEdge "REJU202"\r\n\tEdge "WPOW01"\r\n\tEdge "BURDN01"\r\n\r\n\tCombatValue 100\r\n}\r\n' + b' ' * 200)
    open(os.path.join(td, 'Media', 'K.JAM'), 'wb').write(recs)
    open(os.path.join(td, 'Media', 'OLDK.TXT'), 'wb').write(recs + data)
    open(os.path.join(td, 'Media', 'W.TXT'), 'wb').write(data)
    open(os.path.join(td, 'game.dol'), 'wb').write(b'\x00\x00%s/K.JAM\x00w.txt\x00open failed\x00')
    sw = list_swaps('x', td)
    if any('OLDK.TXT' in l for v in sw.values() for l in v):
        bad.append('a file the game never opens (named in no program) gave cheats (NightFire TuningVars.txt, 02 #373)')
    try:
        tb, fd = scan('x', td)
    except SystemExit:
        tb, fd = [], {}
    if any(x['file'].endswith('OLDK.TXT') for x in tb) or UNREAD.get('x') != ['Media/OLDK.TXT'] or not any(x['file'] == 'Media/W.TXT' for x in tb):
        bad.append(f'scan: the unopened table is not left out ({tb}, {UNREAD.get("x")})')
    jl = sw.get("Swap powers: Judge uses the Avenger's edges", [])
    if len(jl) != 1:
        bad.append(f'list swaps: {list(sw)}')
    else:
        _, f, off, hx = jl[0].split(); b2 = bytearray(recs); nb = bytes.fromhex(hx); o = int(off, 16)
        b2[o:o + len(nb)] = nb
        pri = bytes(b2).split(b'SubType "priest"')[1]
        if f != 'Media/K.JAM' or len(b2) != len(recs) or re.findall(rb'Edge "([^"]+)"', pri) != [b'CLEAV01', b'SMITE01', b'WARD01'] \
                or b'CombatValue 100' not in pri or bytes(b2).split(b'SubType "priest"')[0] != recs.split(b'SubType "priest"')[0]:
            bad.append(f'list swap applied: {pri[:160]!r}')


    att = b'///\r\n\tAttribute\r\n\t{\r\n\t\tName "HP"\r\n\t\tBaseValue 35.0\r\n\t}\r\n\tAttribute\r\n\t{\r\n\t\tName "Speed"\r\n\t\tBaseValue 6.0\r\n\t}\r\n'
    bos = att.replace(b'35.0', b'1500.0')
    inn = att.replace(b'35.0', b'125.0')
    od = tempfile.mkdtemp(prefix='gamedata_opp_'); os.makedirs(os.path.join(od, 'Media', 'Attribs'))
    arch = (b'Character\r\n{\r\n\tType "monster"\r\n\tSubType "zomb"\r\n\tAttributes "zomb"\r\n\tWeapon1 "claw"\r\n}\r\n'
            b'Character\r\n{\r\n\tType "monster"\r\n\tSubType "ghoul"\r\n\tAttributes "ghoul"\r\n\tWeapon1 "claw"\r\n}\r\n'
            b'Character\r\n{\r\n\tType "monster"\r\n\tSubType "i_man"\r\n\tAttributes "i_man"\r\n\tWeapon1 "slap"\r\n}\r\n'
            b'Character\r\n{\r\n\tType "hunter"\r\n\tSubType "biker"\r\n\tAttributes "biker"\r\n\tWeapon1 "gun"\r\n}\r\n'
            b'\x00Weapon\r\n{\r\n\tIndex 1\r\n\tTypeName "melee"\r\n\tSubTypeName "claw"\r\n\tMinDamage 10.0\r\n\tMaxDamage 20.0\r\n}\r\n'
            b'Weapon\r\n{\r\n\tIndex 2\r\n\tTypeName "weapon"\r\n\tSubTypeName "gun"\r\n\tMinDamage 30.0\r\n\tMaxDamage 40.0\r\n}\r\n' + b' ' * 200 + b'\x00'
            + att + b'\x00' + bos + b'\x00' + inn + b'\x00' + att.replace(b'35.0', b'100.0') + b' ' * 64)
    open(os.path.join(od, 'Media', 'K.JAM'), 'wb').write(arch)
    for n, txt in (('zomb', att), ('ghoul', bos), ('i_man', inn), ('biker', att.replace(b'35.0', b'100.0'))):
        open(os.path.join(od, 'Media', 'Attribs', n + '.att'), 'wb').write(txt)
    open(os.path.join(od, 'game.dol'), 'wb').write(b'\x00k.jam\x00')
    oc = opponent_cheats('x', od, {'type': 'monster', 'exclude': '^i_', 'boss_hp': 1000})
    def patched(label):
        b2 = bytearray(arch)
        for l in oc.get(label, []):
            _, f, off, hx = l.split(); nb = bytes.fromhex(hx); o = int(off, 16); b2[o:o + len(nb)] = nb
        return bytes(b2)
    hh = patched('Harder: enemies have double health'); bh = patched('Easier: bosses have half health'); dm = patched('Easier: enemies hit half as hard')
    if b'BaseValue 70.0' not in hh or hh.count(b'1500.0') != 1 or b'125.0' not in hh or b'100.0' not in hh:
        bad.append(f'opponents: enemy health doubled wrong ({sorted(oc)})')
    if b' 750.0' not in bh or b'BaseValue 35.0' not in bh:
        bad.append('opponents: boss health halved wrong (or the normal enemy touched)')
    if b'MinDamage  5.0' not in dm or b'MaxDamage 10.0' not in dm or b'MinDamage 30.0' not in dm:
        bad.append('opponents: enemy damage halved wrong (or the player\'s gun touched)')

    td = tempfile.mkdtemp(prefix='gamedata_tune_'); os.makedirs(os.path.join(td, 'Cars', 'f50'), exist_ok=True)
    os.makedirs(os.path.join(td, 'Cars', 'tbus'), exist_ok=True)
    car = b'[Engine]\r\ntorqueCurve_0 = 420.0\r\nMass = 1200\r\n'
    for c in ('f50', 'tbus'):
        open(os.path.join(td, 'Cars', c, 'car.ini'), 'wb').write(car)
    open(os.path.join(td, 'Cars', 'f50', 'carracer.ini'), 'wb').write(b'x=1\r\n')
    open(os.path.join(td, 'race.ini'), 'wb').write(b'[Beginner]\r\nOverallSpeedFactor = 1.00\r\n[Pro]\r\nOverallSpeedFactor = 1.00\r\n')
    open(os.path.join(td, 'game.dol'), 'wb').write(b'\x00car.ini\x00race.ini\x00')
    tc = tuning_cheats('x', td, [
        {'label': 'P', 'files': 'Cars/*/car.ini', 'keys': '^torqueCurve_', 'mult': 2, 'with': 'carracer.ini'},
        {'label': 'S', 'files': 'race.ini', 'keys': '^OverallSpeedFactor$', 'mult': 0.85, 'sections': '^Beginner$'},
        {'label': 'M', 'files': 'Cars/*/car.ini', 'keys': '^Mass$', 'set': 1, 'with': 'carracer.ini'}])
    def tpatch(rel, label):
        b2 = bytearray(open(os.path.join(td, rel), 'rb').read())
        for l in tc.get(label, []):
            _, f, off, hx = l.split()
            if f == rel:
                nb = bytes.fromhex(hx); o = int(off, 16); b2[o:o + len(nb)] = nb
        return bytes(b2)
    if b'= 840.0' not in tpatch('Cars/f50/car.ini', 'P') or tpatch('Cars/tbus/car.ini', 'P') != car:
        bad.append(f'tuning: engine x2 wrong, or a traffic car (no carracer.ini) touched ({tc.get("P")})')
    r2 = tpatch('race.ini', 'S')
    if b'[Beginner]\r\nOverallSpeedFactor = 0.85' not in r2 or b'[Pro]\r\nOverallSpeedFactor = 1.00' not in r2:
        bad.append(f'tuning: section filter wrong ({tc.get("S")})')
    m2 = tpatch('Cars/f50/car.ini', 'M')
    if len(m2) != len(car) or not re.search(rb'Mass = +1\r\n', m2):
        bad.append(f'tuning: set value wrong or length changed ({tc.get("M")})')
    for k in ('DamageVersion', 'DamageZoneID'):
        if classify(k):
            bad.append(f'families: "{k}" taken as {classify(k)}')

    cl = clean_list('_selftest_', {k: ['FILE x 0 00'] for k in ('Weapon damage x2', 'Weapon damage x5', 'Clip size x2',
          'Easier: enemies have half health', 'Harder: enemies have double health', 'Easier: enemies hit half as hard',
          'Harder: enemies hit twice as hard', 'Easier: slower enemies', 'Harder: faster enemies',
          "Swap powers: Judge uses the Avenger's edges", "Swap powers: Judge uses the Martyr's edges", "Swap powers: Martyr uses the Judge's edges")})
    def ex(a):
        return {l[9:] for l in cl[a] if l.startswith('EXCLUDES ')}
    if ex('Weapon damage x2') != {'Weapon damage x5'} or ex('Clip size x2') or ex('Easier: enemies have half health') != {'Harder: enemies have double health'} \
            or ex('Easier: enemies hit half as hard') != {'Harder: enemies hit twice as hard'} or ex('Easier: slower enemies') != {'Harder: faster enemies'} \
            or ex("Swap powers: Judge uses the Avenger's edges") != {"Swap powers: Judge uses the Martyr's edges"} or ex("Swap powers: Martyr uses the Judge's edges"):
        bad.append(f'clean list: opposites do not exclude each other, or unrelated cheats do ({ {k: sorted(ex(k)) for k in cl} })')
    print('gamedata selftest: ' + ('FAIL ' + '; '.join(bad) if bad else
          'PASS (INI + block tables inside binary data, sections / record names, families, same-length numbers, FILE lines, edge swaps, files the game never opens left out, Easier / Harder opponents, tuning rules, opposite strengths exclude each other)'))
    return 1 if bad else 0


def main(a):
    if a and a[0] == 'reads' and len(a) >= 3:
        print(f'gamedata reads {a[1]}: {record_reads(a[1], a[2])} disc path(s) known to be read'); return 0
    if a and a[0] == 'import' and len(a) >= 2 and '--files' in a[:-1]:
        g = settings_name(a[1])
        r = at_import(g, a[a.index('--files') + 1], a[a.index('--stamp') + 1] if '--stamp' in a[:-1] else None)
        print(f'gamedata import {g}: ' + ('no cheat settings for this game - nothing to make' if r is None else
                                          f'{r[1]} cheat(s) ' + ('kept (nothing they are made from changed)' if r[0] == 'kept'
                                                                 else 'made from this disc')))
        return 0
    if not a or a[0] not in ('scan', 'show', 'selftest'):
        print(__doc__); return 2
    if a[0] == 'selftest':
        return selftest()
    if len(a) < 2:
        print(__doc__); return 2
    if a[0] == 'show':
        return show(a[1])
    files = a[a.index('--files') + 1] if '--files' in a else None
    tables, found = scan(a[1], files)
    ch = write(a[1], tables, found)
    print(f'gamedata scan {a[1]}: {len(tables)} table file(s), {sum(len(v) for v in found.values())} value(s) in '
          f'{len(found)} famil{"y" if len(found) == 1 else "ies"} -> {len(ch)} cheat(s): {", ".join(ch)}')
    if UNREAD.get(a[1]):
        print(f'  left out: {len(UNREAD[a[1]])} table file(s) the game never opens (named in no program, not seen read): ' + ', '.join(UNREAD[a[1]][:8]))
    return 0 if ch else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
