#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""










import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import os, re, sys

SEP = r'(?:\\\\|\\|/)+'
TEXT_EXT = ('.txt', '.json', '.jsonl', '.log', '.tsv', '.syms', '.md', '.ini', '.cfg', '.csv')
_RX = {}


def home_rx(home=None, windows=None):
    ""

    home = os.path.expanduser('~') if home is None else home
    windows = (os.name == 'nt') if windows is None else windows
    key = (home, windows)
    if key not in _RX:
        parts = [p for p in re.split(r'[\\/]+', (home or '').strip()) if p]
        drive = bool(parts) and re.fullmatch(r'[A-Za-z]:', parts[0]) is not None
        if not parts or (drive and len(parts) == 1) or home.strip() in ('~', ''):
            _RX[key] = None
        else:
            lead = r'(?<![A-Za-z0-9])' if drive else r'(?<![\w.~-])' + SEP
            _RX[key] = re.compile(lead + SEP.join(re.escape(p) for p in parts) + r'(?![\w-])', re.I if windows else 0)
    return _RX[key]


def stand_in(windows=None):
    return '%USERPROFILE%' if ((os.name == 'nt') if windows is None else windows) else '~'


def scrub(text, home=None, windows=None):
    ""
    rx = home_rx(home, windows)
    if not rx or not text:
        return text
    s = stand_in(windows)
    return rx.sub(lambda m: s, text)


def scrub_bytes(data, name='', home=None, windows=None):
    ""

    if not str(name).lower().endswith(TEXT_EXT):
        return data
    try:
        t = data.decode('utf-8')
    except UnicodeDecodeError:
        return data
    new = scrub(t, home, windows)
    return data if new == t else new.encode('utf-8')


def zip_add(zf, src, arc, compress_type=None, home=None, windows=None):
    ""

    if str(src).lower().endswith(TEXT_EXT) and os.path.getsize(src) <= 64 * 2 ** 20:
        with open(src, 'rb') as f:
            data = f.read()
        new = scrub_bytes(data, src, home, windows)
        if new is not data:
            if compress_type is None:
                zf.writestr(arc, new)
            else:
                zf.writestr(arc, new, compress_type=compress_type)
            return len(new)
    if compress_type is None:
        zf.write(src, arc)
    else:
        zf.write(src, arc, compress_type=compress_type)
    return os.path.getsize(src)


def main(a):
    if not a:
        print(__doc__.split('usage:')[1].join(['usage:', ''])); return 2
    for p in a:
        try:
            with open(p, 'rb') as f:
                sys.stdout.write(scrub(f.read().decode('utf-8', 'replace')))
        except OSError as ex:
            print(f'pathscrub: {p}: {ex.strerror or ex}'); return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
