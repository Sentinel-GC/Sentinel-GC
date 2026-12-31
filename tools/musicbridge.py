#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --help env: -"""


















import hashlib
import json
import os
import re
import unicodedata
import sys
import threading
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ENGINE_READS = ('.wav', '.flac', '.mp3', '.ogg', '.m4a', '.aac')


def engine_reads(path):
    return os.path.splitext(str(path or ''))[1].lower() in ENGINE_READS


_MARKS = dict.fromkeys(map(ord, '\u2122\u00ae\u00a9\u2120'), None)
_PLAIN = {0x2018: "'", 0x2019: "'", 0x201c: '"', 0x201d: '"', 0x2013: '-', 0x2014: '-', 0x2026: '...', 0x00d7: 'x', 0x00df: 'ss',
          0x00e6: 'ae', 0x00c6: 'AE', 0x00f8: 'o', 0x00d8: 'O', 0x0142: 'l', 0x0141: 'L'}


def _clean(s, n=120):
    ""


    s = re.sub(r'[\t\r\n]+', ' ', str(s or '')).translate(_MARKS).translate(_PLAIN)
    s = ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))
    s = s.encode('ascii', 'replace').decode('ascii')
    return re.sub(r' {2,}', ' ', re.sub(r' +([:;,.!?])', r'\1', s)).strip()[:n]


def songs_of(game, st, title, names=None):
    ""

    names = names or {}
    out = []
    if not st or st.get('state') in (None, 'none', 'failed'):
        return out
    if st.get('state') == 'mine':
        if engine_reads(st.get('file', '')):
            out.append((f'{game}|0', title, title, 0))
    elif st.get('source') == 'disc':
        if st.get('title'):
            out.append((f'{game}|title', title, 'Start menu (recorded from the game)', int(float(st.get('title_secs') or 0))))
        for i, t in enumerate(st.get('tracks') or []):
            lab = ' - '.join(x for x in (t.get('artist'), t.get('title')) if x) or f'Track {i + 1}'
            out.append((f'{game}|{i}', title, lab, int(float(t.get('secs') or 0))))
    else:
        out.append((f'{game}|0', title, title, 0))
    return [(k, _clean(g), _clean(names.get(k) or s), sec) for k, g, s, sec in out]


def own_songs(items, names=None):
    ""
    names = names or {}
    return [(s['key'], _clean(s['album']), _clean(names.get(s['key']) or s['title']), 0) for s in items if engine_reads(s['file'])]


def lib_text(songs, playlists, covers=None, recent=None, song_covers=None, resume=None):
    ""


    have, lines = set(), []
    for k, g, t, sec in songs:
        if not k or ' ' in k or '\t' in k or k in have:
            continue
        have.add(k)
        lines.append(f'S\t{k}\t{_clean(g) or "?"}\t{_clean(t) or "?"}\t{int(sec or 0)}')
    for pl in playlists or []:
        name = _clean(pl.get('name'), 80) if isinstance(pl, dict) else ''
        keys = [k for k in (pl.get('songs') or []) if k in have] if name else []
        if name:
            lines.append(f'P\t{name}\t' + ' '.join(keys))
    rec = [k for k in (recent or []) if isinstance(k, str) and k in have][:64]
    if rec:
        lines.append('R\t' + ' '.join(rec))
    titles = {_clean(g) or '?' for _, g, _, _ in songs}
    for g, path in sorted((covers or {}).items()):
        g = _clean(g) or '?'
        if g in titles and path and '\t' not in path and '\n' not in path and os.path.isfile(path):
            lines.append(f'C\t{g}\t{path}')
    for k, path in sorted((song_covers or {}).items()):
        if k in have and path and '\t' not in path and '\n' not in path and os.path.isfile(path):
            lines.append(f'K\t{k}\t{path}')
    for k, at in (resume or {}).items():
        if k in have and isinstance(at, (int, float)) and not isinstance(at, bool) and 1 <= at < 400000:
            lines.append(f'T\t{k}\t{int(at)}')
    return '\n'.join(lines) + '\n'


def source(menumusic, game, which, own=None):
    ""

    if game == '_mymusic':
        f = own(which) if own else None
        return ('file', f) if f and engine_reads(f) and os.path.isfile(f) else None
    st = menumusic.status(game)
    if st.get('state') == 'mine':
        p = os.path.join(menumusic.folder(game), st.get('file', ''))
        return ('file', p) if which == '0' and engine_reads(p) and os.path.isfile(p) else None
    if which == 'title':
        p = os.path.join(menumusic.folder(game), 'title.wav')
        return ('file', p) if os.path.isfile(p) else None
    if st.get('source') == 'disc':
        tr = st.get('tracks') or []
        if not which.isdigit() or int(which) >= len(tr):
            return None
        t = tr[int(which)]
        if st.get('codec') == 'wav':
            p = os.path.join(st['music_dir'], os.path.basename(t['file']))
            return ('file', p) if os.path.isfile(p) else None
        n, gen = menumusic.track_stream(st, t)
        return ('stream', n, gen, f"{game}|{which}|{st.get('codec')}|{t.get('file')}|{t.get('offset')}|{t.get('size')}|{n}")
    p = os.path.join(menumusic.folder(game), 'full.wav')
    return ('file', p) if which == '0' and os.path.isfile(p) else None


def _cache_plain(folder):
    ""
    def cache(key, n, gen):
        p = os.path.join(folder, 'song_' + hashlib.sha1(key.encode('utf-8', 'replace')).hexdigest()[:16] + '.wav')
        if os.path.isfile(p) and os.path.getsize(p) == n:
            return p
        open(p, 'wb').close()

        def work():
            with open(p, 'r+b') as f:
                for b in gen:
                    f.write(b); f.flush()
        threading.Thread(target=work, daemon=True).start()
        return p
    return cache


class Bridge:
    ""

    def __init__(self, folder, resolve, cache=None, log=None, on_add=None, on_pos=None):
        self.dir, self.resolve, self.log, self.on_add, self.on_pos = folder, resolve, log or (lambda m: None), on_add, on_pos
        self.cache = cache or _cache_plain(folder)
        self.stopped = threading.Event()
        self.answered = 0
        os.makedirs(folder, exist_ok=True)
        for nm in ('want.txt', 'want.tmp', 'ready.txt', 'ready.tmp', 'add.txt', 'add.txt.taking', 'pos.txt', 'pos.tmp'):
            try:
                os.remove(os.path.join(folder, nm))
            except OSError:
                pass

    def write(self, text):
        p = os.path.join(self.dir, 'lib.txt')
        with open(p + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        os.replace(p + '.tmp', p)
        return p

    def answer(self, key):
        ""
        game, _, which = key.partition('|')
        if not re.match(r'^[\w.-]+$', game) or not which:
            return False
        try:
            s = self.resolve(game, which)
        except Exception as e:
            self.log(f'music in the game: {key} could not be read: {e}')
            s = None
        if not s:
            return False
        if s[0] == 'file':
            path, size = s[1], os.path.getsize(s[1])
        else:
            path, size = self.cache(s[3], s[1], s[2]), s[1]
        tmp = os.path.join(self.dir, 'ready.tmp')
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'{key}\t{path}\t{size}\n')
        os.replace(tmp, os.path.join(self.dir, 'ready.txt'))
        self.answered += 1
        return True

    def adds(self):
        ""
        p = os.path.join(self.dir, 'add.txt')
        try:
            os.replace(p, p + '.taking')
            lines = open(p + '.taking', encoding='utf-8').read().splitlines()
            os.remove(p + '.taking')
        except OSError:
            return []
        out = []
        for ln in lines:
            name, _, key = ln.partition('\t')
            if name and key and ' ' not in key and '\t' not in key:
                out.append((name, key))
        return out

    def place(self):
        ""
        p = os.path.join(self.dir, 'pos.txt')
        try:
            ln = open(p, encoding='utf-8').read().strip()
            os.remove(p)
        except OSError:
            return None
        key, _, sec = ln.partition('\t')
        if not key or ' ' in key or len(key) > 200 or not sec.isdigit() or int(sec) >= 400000:
            return None
        return key, int(sec)

    def poll(self):
        if self.on_add:
            for name, key in self.adds():
                try:
                    self.on_add(name, key)
                except Exception as e:
                    self.log(f'music in the game: not added to {name!r} ({e!r})')
        if self.on_pos:
            at = self.place()
            if at:
                try:
                    self.on_pos(*at)
                except Exception as e:
                    self.log(f'music in the game: the place in {at[0]!r} was not saved ({e!r})')
        w = os.path.join(self.dir, 'want.txt')
        try:
            key = open(w, encoding='utf-8').read().strip()
            os.remove(w)
        except OSError:
            return None
        if key and not self.answer(key):
            self.log(f'music in the game: no song {key!r}')
        return key

    def start(self):
        def run():
            while not self.stopped.wait(0.08):
                self.poll()
        threading.Thread(target=run, daemon=True).start()
        return self

    def stop(self):
        self.stopped.set()


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    if argv[0] == 'lib' and len(argv) in (2, 3):
        sys.path.insert(0, TOOLS)
        import menumusic
        games = argv[1]
        menumusic.gdir = lambda g: os.path.join(games, g)
        songs = []
        for g in sorted(os.listdir(games)) if os.path.isdir(games) else []:
            songs += songs_of(g, menumusic.status(g), g)
        try:
            s = json.load(open(argv[2], encoding='utf-8')).get('music') or {} if len(argv) == 3 else {}
        except (OSError, ValueError, AttributeError):
            s = {}
        sys.stdout.write(lib_text(songs, s.get('playlists') or []))
        return 0
    print(f'musicbridge: unknown command {argv[0]!r} (see --help)', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
