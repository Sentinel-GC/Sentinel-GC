#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""



















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import array, io, os, re, struct, sys, wave

import haldat

_SEM, _SSM = {}, {}

CMD_LEN = {0x00: 4, 0x01: 4, 0x02: 4, 0x03: 4, 0x04: 4, 0x05: 8, 0x06: 4, 0x07: 8, 0x08: 4, 0x09: 4, 0x0A: 0x14, 0x0B: 0x14,
           0x0C: 4, 0x0D: 4, 0x0E: 4, 0x0F: 4, 0x10: 4, 0x11: 0xC, 0x12: 4, 0x13: 4, 0x14: 4, 0x15: 4, 0x16: 4, 0x17: 4,
           0x18: 4, 0x19: 4, 0x1A: 4, 0x1B: 4, 0x1C: 4, 0x1D: 4, 0x1E: 8, 0x1F: 4, 0x20: 4, 0x21: 4, 0x22: 0xC, 0x23: 4,
           0x24: 4, 0x25: 4, 0x26: 0x1C, 0x27: 0x10, 0x28: 4, 0x29: 4, 0x2A: 4, 0x2B: 8, 0x2C: 4, 0x2D: 4, 0x2E: 4,
           0x2F: 4, 0x30: 4, 0x31: 4, 0x32: 4, 0x33: 4, 0x34: 4, 0x35: 4, 0x36: 0xC, 0x37: 0xC, 0x38: 8, 0x39: 4}


def sem(folder):
    ""
    p = os.path.join(folder, 'audio', 'smash2.sem')
    if p not in _SEM:
        b = open(p, 'rb').read()
        n = struct.unpack('>I', b[8:12])[0]
        ends = list(struct.unpack(f'>{n}I', b[0x10:0x10 + 4 * n]))
        so = 0x10 + 4 * n
        offs = list(struct.unpack(f'>{ends[-1]}I', b[so:so + 4 * ends[-1]])) + [len(b)]
        _SEM[p] = (ends, offs, b)
    return _SEM[p]


def recording_of(folder, number):
    ""
    ends, offs, b = sem(folder)
    bank, k = divmod(number, 10000)
    if bank >= len(ends):
        return None
    g = (ends[bank - 1] if bank else 0) + k
    if g >= ends[bank] or g + 1 >= len(offs):
        return None
    rec, vol = None, 1.0
    for q in range(offs[g], offs[g + 1], 4):
        op, v = b[q], int.from_bytes(b[q + 1:q + 4], 'big')
        if op == 1 and rec is None:
            rec = v
        elif op == 8:
            vol = min(1.0, v / 127.0)
        elif op == 0x0E:
            break
    return (rec, vol) if rec is not None else None


def banks(folder):
    ""
    d = os.path.join(folder, 'audio')
    if d not in _SSM:
        out = {}
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.lower().endswith('.ssm'):
                h = open(os.path.join(d, f), 'rb').read(16)
                if len(h) == 16:
                    _hl, _dl, cnt, first = struct.unpack('>4I', h)
                    out[f[:-4].lower()] = (first, cnt, os.path.join(d, f))
        _SSM[d] = out
    return _SSM[d]


def key_of(folder, rec):
    ""
    for name, (first, cnt, _p) in banks(folder).items():
        if first <= rec < first + cnt:
            return f'{name}:{rec - first}'
    return None


def entries(path):
    ""
    b = open(path, 'rb').read()
    hl = struct.unpack('>I', b[:4])[0]
    o, out = 0x10, []
    while o + 8 <= 0x10 + hl:
        nch, rate = struct.unpack('>II', b[o:o + 8])
        if nch not in (1, 2) or not 4000 <= rate <= 96000:
            break
        o += 8; chans = []
        for _ in range(nch):
            loop, fmt, ls, end, cur = struct.unpack('>HHIII', b[o:o + 16])
            coefs = list(struct.unpack('>16h', b[o + 16:o + 48]))
            ps, h1, h2 = struct.unpack('>Hhh', b[o + 50:o + 56])
            chans.append({'end': end, 'cur': cur, 'coefs': coefs, 'h': [h1, h2], 'ps': ps})
            o += 0x40
        out.append((rate, chans))
    return out, b, (0x10 + hl + 0x1F) & ~0x1F


def wav(folder, key):
    ""
    import discmusic
    name, idx = key.split(':')
    first, cnt, path = banks(folder)[name]
    E, b, data0 = entries(path)
    rate, chans = E[int(idx)]
    pcm = []
    for ch in chans:
        a, e = ch['cur'], ch['end']
        ns = (e - a + 1) // 16 * 14 + max(0, ((e - a + 1) % 16) - 2)
        raw = b[data0 + (a & ~15) // 2:data0 + (e // 2) + 8]
        if raw[:1] != bytes([ch['ps'] & 0xFF]):
            raise ValueError(f'{key}: the recording does not start where the bank says')
        pcm.append(discmusic._dsp_decode(raw, ns, ch['coefs'], list(ch['h'])))
    n = min(len(p) for p in pcm)
    out = array.array('h', [0]) * (n * len(pcm))
    for c, p in enumerate(pcm):
        out[c::len(pcm)] = array.array('h', p[:n])
    if sys.byteorder != 'little':
        out.byteswap()
    bio = io.BytesIO()
    w = wave.open(bio, 'wb'); w.setnchannels(len(pcm)); w.setsampwidth(2); w.setframerate(rate); w.writeframes(out.tobytes()); w.close()
    return bio.getvalue()


def fighter_file(rel):
    ""
    m = re.match(r'(Pl[A-Z][a-z])', os.path.basename(rel))
    return os.path.join(os.path.dirname(rel), m.group(1) + '.dat') if m else None


def scripts(folder, rel):
    ""
    ff = fighter_file(rel)
    if not ff or not os.path.isfile(os.path.join(folder, ff)):
        return {}, None
    d = haldat.Dat(open(os.path.join(folder, ff), 'rb').read())
    ro = next((r for n, r in d.roots if n.startswith('ftData')), None)
    if ro is None:
        return {}, None
    t, out, bad = d.u32(ro + 0xC), {}, 0
    for k in range(600):
        try:
            nm, off, size, sc = struct.unpack('>IIII', d.at(t + k * 0x18, 16))
        except struct.error:
            break
        if not nm:
            continue
        name = d.b[0x20 + nm:0x20 + nm + 96].split(b'\0')[0] if 0 < nm < len(d.b) else b''
        if not name.endswith(b'_figatree'):
            bad += 1
            if bad > 3:
                break
            continue
        if size and sc:
            out.setdefault(off, sc)
    return out, d


def sounds_in(d, sc, limit=800, charge=None, fx=None):
    ""

    q, fr, out, loop = sc, 0, [], None
    for _ in range(limit):
        try:
            w = d.u32(q)
        except struct.error:
            return out, 'outside'
        op = w >> 26
        if op == 0:
            return out, 'end'
        n = CMD_LEN.get(op)
        if n is None:
            return out, f'unknown {op:#x}'
        if op == 1:
            fr += w & 0x3FFFFFF
        elif op == 2:
            fr = max(fr, (w & 0x3FFFFFF) - 1)
        elif op == 3:
            loop = [q + 4, w & 0x3FFFFFF]
        elif op == 4 and loop and loop[1] > 1:
            loop[1] -= 1; q = loop[0]; continue
        elif op in (5, 7):
            if op == 7:
                return out, 'end'
        elif op == 0x11:
            num, v = d.u32(q + 4) & 0xFFFFF, d.u32(q + 8)
            out.append((fr, num, ((v >> 8) & 0xFF) / 127.0 if v >> 8 & 0xFF else 1.0))
        elif op == 0x26:
            ids = [d.u32(q + 4 + 4 * j) & 0xFFFFF for j in range(6)]
            ids = [x for x in ids if x and x != 540000]
            if ids:
                out.append((fr, ids[0], 1.0))
        elif op == 0x38 and charge is not None:
            charge.append(fr)
        elif op in (0x0A, 0x0B) and fx is not None:
            fx.append((fr, d.u32(q + 4) & 0xFFFFFF))
        q += n
    return out, 'long'


def move_sounds(folder, rel):
    ""
    S, d = scripts(folder, rel)
    out = {}
    for off, sc in S.items():
        ev = []
        for fr, num, vol in sounds_in(d, sc)[0]:
            r = recording_of(folder, num)
            k = r and key_of(folder, r[0])
            if k:
                ev.append((fr, k, round(min(1.0, vol * r[1]), 3)))
        if ev:
            out[off] = ev
    return out


def move_effects(folder, rel):
    ""

    S, d = scripts(folder, rel)
    out = {}
    for off, sc in S.items():
        fx = []
        sounds_in(d, sc, fx=fx)
        if fx:
            out[off] = fx
    return out





POKE_JP = ['Tosakinto', 'Chicorita', 'Kabigon', 'Kamex', 'Matadogas', 'Lizardon', 'Fire', 'Thunder', 'Freezer', 'Sonans', 'Hassam',
           'Unknown', 'Entei', 'Raikou', 'Suikun', 'Kireihana', 'Marumine', 'Lugia', 'Houou', 'Metamon', 'Pippi', 'Togepy', 'Mew',
           'Cerebi', 'Hitodeman', 'Lucky', 'Porygon2', 'Hinoarashi', 'Maril', 'Fushigibana']


def dol_reader(path):
    b = open(path, 'rb').read()
    offs, addrs, sizes = struct.unpack('>18I', b[0:72]), struct.unpack('>18I', b[72:144]), struct.unpack('>18I', b[144:216])

    def rd(a):
        for o, ad, sz in zip(offs, addrs, sizes):
            if ad <= a < ad + sz:
                return struct.unpack('>I', b[o + a - ad:o + a - ad + 4])[0]
        return None
    return rd


def pokemon_cries(folder, names_file=None):
    ""
    names_file = names_file or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config', 'melee.decomp.names')
    dol = os.path.join(os.path.dirname(os.path.abspath(folder)), 'sys', 'main.dol')
    if not (os.path.isfile(names_file) and os.path.isfile(dol) and 'pokemon' in banks(folder)):
        return {}
    rd = dol_reader(dol)
    fn = sorted((int(a, 16), n) for a, n in (ln.split()[:2] for ln in open(names_file) if ln.strip() and not ln.startswith('#')))
    ends = sem(folder)[0]
    pb = next((bk for bk in range(len(ends)) for k in range(2) if (lambda r: r and (key_of(folder, r[0]) or '').startswith('pokemon:'))(recording_of(folder, bk * 10000 + k))), None)
    if pb is None:
        return {}
    lo, hi = pb * 10000, pb * 10000 + (ends[pb] - (ends[pb - 1] if pb else 0))
    out = {}
    for i, (a, n) in enumerate(fn):
        m = re.match(r'it([A-Z][a-z0-9]+)_', n)
        if not m or m.group(1) not in POKE_JP:
            continue
        end = fn[i + 1][0] if i + 1 < len(fn) else a + 0x400
        for q in range(a, min(end, a + 0x4000), 4):
            w = rd(q)
            if w is not None and w >> 26 == 14 and (w >> 16) & 31 == 0 and lo <= (w & 0xFFFF) < hi:
                r = recording_of(folder, w & 0xFFFF)
                k = r and key_of(folder, r[0])
                L = out.setdefault(POKE_JP.index(m.group(1)), [])
                if k and k not in L:
                    L.append(k)
    return out



BANK_NAMES = {'captain': 'Captain Falcon', 'clink': 'Young Link', 'dk': 'Donkey Kong', 'drmario': 'Dr. Mario', 'falco': 'Falco',
              'fox': 'Fox', 'ganon': 'Ganondorf', 'gkoopa': 'Giga Bowser', 'gw': 'Mr. Game & Watch', 'ice': 'Ice Climbers',
              'kirby': 'Kirby', 'koopa': 'Bowser', 'link': 'Link', 'luigi': 'Luigi', 'mario': 'Mario', 'mewtwo': 'Mewtwo',
              'ness': 'Ness', 'peach': 'Peach', 'pichu': 'Pichu', 'pikachu': 'Pikachu', 'purin': 'Jigglypuff', 'samus': 'Samus',
              'yoshi': 'Yoshi', 'zs': 'Zelda / Sheik', 'main': 'Common sounds', 'nr_name': 'Announcer: names',
              'nr_select': 'Announcer: menus', 'nr_title': 'Announcer: title', 'nr_vs': 'Announcer: versus',
              'nr_1p': 'Announcer: 1-player', 'bigblue': 'Big Blue', 'corneria': 'Corneria', 'fourside': 'Fourside',
              'greatbay': 'Great Bay', 'mutecity': 'Mute City', 'onett': 'Onett', 'pstadium': 'Pokemon Stadium',
              'pupupu': 'Dream Land', 'venom': 'Venom', 'zebes': 'Brinstar', 'castle': "Peach's Castle", 'kongo': 'Kongo Jungle'}
FIGHTERS = {'captain', 'clink', 'dk', 'drmario', 'falco', 'fox', 'ganon', 'gkoopa', 'gw', 'ice', 'kirby', 'koopa', 'link', 'luigi',
            'mario', 'mewtwo', 'ness', 'peach', 'pichu', 'pikachu', 'purin', 'samus', 'yoshi', 'zs'}
STAGES = {'bigblue', 'corneria', 'fourside', 'greatbay', 'mutecity', 'onett', 'pstadium', 'pupupu', 'venom', 'zebes', 'castle', 'kongo'}


def bank_kind(name):
    return ('Fighters' if name in FIGHTERS else 'Stages' if name in STAGES else 'Announcer' if name.startswith('nr_')
            else 'Common' if name == 'main' else 'Other')


def recordings(folder):
    ""
    out = {}
    for name, (_first, _cnt, path) in banks(folder).items():
        try:
            E, _b, _d0 = entries(path)
        except (OSError, struct.error):
            continue
        out[name] = [(i, rate, len(ch), round(((ch[0]['end'] - ch[0]['cur'] + 1) // 16 * 14) / rate, 2)) for i, (rate, ch) in enumerate(E)]
    return out


def sound_uses(folder):
    ""

    out = {}
    for f in sorted(os.listdir(folder)):
        if not re.match(r'^Pl[A-Z][a-z]\.dat$', f):
            continue
        try:
            d = haldat.Dat(open(os.path.join(folder, f), 'rb').read())
        except (OSError, ValueError, struct.error):
            continue
        ro = next((r for n, r in d.roots if n.startswith('ftData')), None)
        if ro is None:
            continue
        t, bad = d.u32(ro + 0xC), 0
        for k in range(600):
            try:
                nm, _off, size, sc = struct.unpack('>IIII', d.at(t + k * 0x18, 16))
            except (struct.error, ValueError, IndexError):
                break
            if not nm:
                continue
            name = d.b[0x20 + nm:0x20 + nm + 96].split(b'\0')[0] if 0 < nm < len(d.b) else b''
            if not name.endswith(b'_figatree'):
                bad += 1
                if bad > 3:
                    break
                continue
            if not sc:
                continue
            move = name.decode('ascii', 'replace').split('_ACTION_')[-1][:-len('_figatree')]
            try:
                evs = sounds_in(d, sc)[0]
            except (struct.error, ValueError, IndexError):
                continue
            for _fr, num, _vol in evs:
                r = recording_of(folder, num)
                key = r and key_of(folder, r[0])
                if key and [f[2:4], move] not in out.setdefault(key, []):
                    out[key].append([f[2:4], move])
    return out


def charges(folder, rel):
    ""

    S, d = scripts(folder, rel)
    out = {}
    for off, sc in S.items():
        ch = []
        sounds_in(d, sc, charge=ch)
        if ch:
            out[off] = ch[0]
    return out


def main(a):
    if len(a) >= 3 and a[0] == 'moves':
        import halanim
        M = move_sounds(a[1], a[2])
        for mv, off, _sz in halanim.bank(halanim.bank_path(a[1], a[2])):
            if off in M:
                print(f'{mv:28s} {M[off]}')
        return 0
    if len(a) >= 4 and a[0] == 'wav':
        open(a[3], 'wb').write(wav(a[1], a[2]))
        print(a[3])
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
