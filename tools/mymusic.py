#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --help env: -"""













import hashlib
import json
import os
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
EXTS = ('.mp3', '.ogg', '.oga', '.opus', '.flac', '.m4a', '.aac', '.wav')
TYPES = {'.wav': 'audio/wav', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.oga': 'audio/ogg', '.opus': 'audio/ogg',
         '.flac': 'audio/flac', '.m4a': 'audio/mp4', '.aac': 'audio/aac'}
MAX_SONG = 400 * 1024 * 1024
GAME_ALBUM = 'My music'


def folder(prog):
    return os.path.join(prog, 'Music')


def song_id(rel):
    return hashlib.sha1(rel.replace('\\', '/').lower().encode('utf-8', 'replace')).hexdigest()[:12]


def songs(prog):
    ""
    d, out = folder(prog), []
    if not os.path.isdir(d):
        return out
    for root, dirs, files in os.walk(d):
        dirs[:] = sorted(x for x in dirs if not x.startswith('.'))
        rel_root = os.path.relpath(root, d)
        depth = 0 if rel_root == '.' else rel_root.count(os.sep) + 1
        if depth > 1:
            dirs[:] = []
        for f in sorted(files):
            if f.startswith('.') or os.path.splitext(f)[1].lower() not in EXTS:
                continue
            p = os.path.join(root, f)
            rel = os.path.relpath(p, d).replace('\\', '/')
            try:
                st = os.stat(p)
            except OSError:
                continue
            sid = song_id(rel)
            out.append({'id': sid, 'key': f'_mymusic|{sid}', 'title': os.path.splitext(f)[0], 'rel': rel, 'file': p,
                        'album': rel.split('/')[0] if '/' in rel else GAME_ALBUM, 'size': st.st_size, 'mtime': int(st.st_mtime)})
    return out


def find(prog, sid):
    return next((s for s in songs(prog) if s['id'] == sid), None) if re.fullmatch(r'[0-9a-f]{12}', sid or '') else None


def _safe(name):
    name = re.sub(r'[\x00-\x1f<>:"|?*]+', '', name.replace('\\', '/')).strip().strip('.')
    return re.sub(r'\s+', ' ', name)[:120].strip()


def add(prog, name, data):
    ""
    parts = [p for p in (_safe(x) for x in str(name or '').replace('\\', '/').split('/')) if p and p not in ('.', '..')]
    if not parts:
        raise ValueError('no file name')
    fn = parts[-1]
    base, ext = os.path.splitext(fn)
    if ext.lower() not in EXTS:
        raise ValueError(f'not a song Sentinel can play: {fn} (MP3, OGG, FLAC, M4A, AAC or WAV)')
    if not data or len(data) > MAX_SONG:
        raise ValueError('the file is empty or too large')
    sub = parts[-2] if len(parts) >= 2 else ''
    d = os.path.join(folder(prog), sub) if sub else folder(prog)
    os.makedirs(d, exist_ok=True)
    p, n = os.path.join(d, fn), 2
    while os.path.exists(p):
        p = os.path.join(d, f'{base} ({n}){ext}'); n += 1
    with open(p + '.part', 'wb') as f:
        f.write(data)
    os.replace(p + '.part', p)
    rel = os.path.relpath(p, folder(prog)).replace('\\', '/')
    return next(s for s in songs(prog) if s['rel'] == rel)


def remove(prog, sid):
    s = find(prog, sid)
    if not s:
        return False
    os.remove(s['file'])
    d = os.path.dirname(s['file'])
    if d != folder(prog) and not os.listdir(d):
        os.rmdir(d)
    return True


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    if argv[0] == 'list' and len(argv) == 2:
        sys.path.insert(0, TOOLS)
        import musicbridge
        for s in songs(argv[1]):
            print(f"{s['key']}\t{s['album']}\t{s['title']}\t{'in the game too' if musicbridge.engine_reads(s['file']) else 'Music page only (yet)'}")
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
