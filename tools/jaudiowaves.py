#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json env: -"""














import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import io, json, os, struct, sys, wave

CLASS = {0: 'music', 1: 'voices', 2: 'effects', -1: 'unknown'}
GROUP = {0: (9, 16), 1: (5, 16)}
MAX_WAVES = 20000


def name_class(path):
    ""
    n = path.replace('\\', '/').lower(); base = n.rsplit('/', 1)[-1]
    if any(w in base for w in ('voice', 'vox', 'speech', 'serif', 'talk')):
        return 1
    if any(w in base for w in ('bgm', 'music', 'song', 'jingle')):
        return 0
    if (len(base) > 4 and base.endswith('.ast')) or '/stream/' in n or n.startswith('stream/'):
        return 0
    if any(w in base for w in ('sewave', 'sound_effect', 'sfx')):
        return 2
    if base[:2] == 'se' and len(base) > 2 and (base[2] == '_' or base[2].isdigit()):
        return 2
    return -1


def _walk(files, ext):
    out = []
    for dp, _dn, fn in os.walk(files):
        out += [os.path.join(dp, f) for f in fn if f.lower().endswith(ext)]
    return sorted(out)


def tables(files):
    ""

    aw = {os.path.basename(p).lower(): p for p in _walk(files, '.aw')}
    out = []; seen = set()
    for baa in _walk(files, '.baa') + _walk(files, '.aaf'):
        b = open(baa, 'rb').read()
        pos = b.find(b'WSYS')
        while pos >= 0:
            t = _wsys(b, pos)
            for g in t:
                if g['archive'].lower() in seen:
                    continue
                seen.add(g['archive'].lower())
                g['path'] = aw.get(g['archive'].lower())
                g['cls'] = name_class('Waves/' + g['archive'])
                out.append(g)
            pos = b.find(b'WSYS', pos + 4)
    return out


def _wsys(b, ws):
    ""
    u = lambda o: struct.unpack_from('>I', b, o)[0]
    if ws + 0x18 > len(b):
        return []
    winf = ws + u(ws + 0x10)
    if winf + 8 > len(b) or b[winf:winf + 4] != b'WINF':
        return []
    out = []
    for g in range(min(u(winf + 4), 4096)):
        if winf + 12 + 4 * g > len(b):
            break
        go = ws + u(winf + 8 + 4 * g)
        if go + 0x74 > len(b):
            break
        name = b[go:go + 0x70].split(b'\0')[0].decode('ascii', 'replace')
        n = u(go + 0x70)
        if not name or n > MAX_WAVES or go + 0x74 + 4 * n > len(b):
            continue
        ws_list = []
        for i in range(n):
            e = ws + u(go + 0x74 + 4 * i)
            if e + 0x28 > len(b):
                break
            _ff, fmt, key, _p, rate, off, size, loop, ls, le, cnt, last, penult = struct.unpack_from('>BBBBfIIiIIIhh', b, e)
            ws_list.append({'n': i, 'format': fmt, 'key': key, 'rate': int(round(rate)) if 1000 <= rate <= 96000 else 0, 'offset': off,
                            'size': size, 'loop': loop != 0, 'loop_start': ls, 'loop_end': le, 'samples': cnt, 'last': last, 'penult': penult})
        out.append({'archive': name, 'waves': ws_list})
    return out


def afc_table(files):
    ""

    key = struct.pack('>8h', 0, 0, 0x800, 0, 0, 0x800, 0x400, 0x400)
    for p in (os.path.join(os.path.dirname(os.path.abspath(files).rstrip('/\\')), 'sys', 'main.dol'), os.path.join(files, '..', 'sys', 'main.dol')):
        try:
            d = open(p, 'rb').read()
        except OSError:
            continue
        i = d.find(key)
        if i >= 0 and i + 64 <= len(d):
            t = struct.unpack_from('>32h', d, i)
            return [(t[2 * k], t[2 * k + 1]) for k in range(16)]
    return None


def decode(data, fmt, samples, coef, hist=(0, 0), want_hist_at=None):
    ""

    out = []
    if fmt in GROUP:
        gb, _gs = GROUP[fmt]
        h1, h2 = hist; at = None
        for g in range(len(data) // gb):
            if want_hist_at is not None and len(out) == want_hist_at:
                at = (h1, h2)
            if len(out) >= samples:
                break
            head = data[g * gb]; scale = 1 << (head >> 4)
            if scale >= 0x8000:
                scale -= 0x10000
            c0, c1 = coef[head & 15]
            for i in range(16):
                if gb == 9:
                    x = data[g * gb + 1 + i // 2]; code = (x if i & 1 else x >> 4) & 15
                    code = (code - 16 if code >= 8 else code) * 2048
                else:
                    x = data[g * gb + 1 + i // 4]; code = (x >> (6 - 2 * (i & 3))) & 3
                    code = (code - 4 if code >= 2 else code) * 8192
                acc = (scale * code + c0 * h1 + c1 * h2) & 0xffffffff
                if acc & 0x80000000:
                    acc -= 1 << 32
                s = max(-32768, min(32767, acc >> 11))
                out.append(s); h2 = h1; h1 = s
        out = out[:samples]
        return (out, at) if want_hist_at is not None else out
    if fmt == 2:
        out = [(x - 256 if x >= 128 else x) << 8 for x in data[:samples]]
    elif fmt == 3:
        n = min(samples, len(data) // 2); out = list(struct.unpack_from(f'>{n}h', data, 0))
    return (out, None) if want_hist_at is not None else out


def _bytes(g, w):
    with open(g['path'], 'rb') as f:
        f.seek(w['offset']); return f.read(w['size'])


def find(T, key):
    ""
    a, _, n = key.rpartition(':')
    for g in T:
        if g['archive'].lower() in (a.lower(), a.lower() + '.aw') and n.isdigit() and int(n) < len(g['waves']):
            return g, g['waves'][int(n)]
    return None


def wav(files, key, T=None, coef=None):
    ""
    T = tables(files) if T is None else T
    hit = find(T, key)
    if not hit or not hit[0]['path'] or not hit[1]['rate']:
        return None
    g, w = hit
    coef = coef or afc_table(files)
    if w['format'] in GROUP and not coef:
        return None
    pcm = decode(_bytes(g, w), w['format'], w['samples'], coef)
    o = io.BytesIO()
    with wave.open(o, 'wb') as W:
        W.setnchannels(1); W.setsampwidth(2); W.setframerate(w['rate']); W.writeframes(struct.pack(f'<{len(pcm)}h', *pcm))
    return o.getvalue()


def summary(files, T=None):
    ""
    T = tables(files) if T is None else T
    rows = []; by = {}
    for g in T:
        sec = sum(w['samples'] / w['rate'] for w in g['waves'] if w['rate'])
        rows.append({'archive': g['archive'], 'cls': g['cls'], 'class': CLASS[g['cls']], 'waves': len(g['waves']), 'seconds': round(sec, 1), 'on_disc': bool(g['path'])})
        by[CLASS[g['cls']]] = by.get(CLASS[g['cls']], 0) + len(g['waves'])
    return {'archives': rows, 'count': sum(r['waves'] for r in rows), 'by_class': by}


def check(files, limit=None):
    ""

    T = tables(files); coef = afc_table(files); tried = exact = 0; miss = []
    if not coef:
        return 0, 0, ['the decoder\'s numbers were not found in sys/main.dol']
    for g in T:
        if not g['path']:
            continue
        for w in g['waves']:
            if not w['loop'] or w['format'] not in GROUP or not w['loop_start'] or w['loop_start'] % 16 or (limit and tried >= limit):
                continue
            _pcm, at = decode(_bytes(g, w), w['format'], w['loop_start'] + 16, coef, want_hist_at=w['loop_start'])
            tried += 1
            if at == (w['last'], w['penult']):
                exact += 1
            elif len(miss) < 5:
                miss.append(f'{g["archive"]}:{w["n"]} decoder {at}, stored {(w["last"], w["penult"])}')
    return tried, exact, miss


def main(a):
    if len(a) < 2 or a[0] not in ('list', 'wav', 'check'):
        print(__doc__); return 1
    files = a[1]
    T = tables(files)
    if not T:
        print(f'jaudiowaves: no sound archive with wave tables under {files}'); return 1
    if a[0] == 'list':
        S = summary(files, T)
        if '--json' in a:
            print(json.dumps(S, indent=1)); return 0
        for r in S['archives']:
            print(f'  {r["archive"]:<28} {r["class"]:<8} {r["waves"]:>5} recordings  {r["seconds"] / 60:6.1f} min{"" if r["on_disc"] else "   (file not on the disc)"}')
        print(f'jaudiowaves: {S["count"]} recordings in {len(S["archives"])} archives: ' + ', '.join(f'{v} {k}' for k, v in sorted(S['by_class'].items())))
        return 0
    if a[0] == 'wav':
        if len(a) < 4:
            print(__doc__); return 1
        b = wav(files, a[2], T)
        if not b:
            print(f'jaudiowaves: no such recording, or it cannot be decoded: {a[2]}'); return 1
        open(a[3], 'wb').write(b); print(f'jaudiowaves: {a[3]} ({len(b):,} bytes)'); return 0
    tried, exact, miss = check(files)
    for m in miss:
        print('  ' + m)
    print(f'jaudiowaves: {exact} of {tried} looping recordings decode to exactly the samples stored at their loop point')
    return 0 if tried and exact == tried else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
