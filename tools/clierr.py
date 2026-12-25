#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""





import os
import sys






NO_WINDOW = 0x08000000
if sys.platform == 'win32':
    import subprocess as _sp
    if not getattr(_sp.Popen.__init__, '_sentinel_nowin', False):
        _popen_init = _sp.Popen.__init__

        def _nowin_init(self, *a, **k):
            if not k.get('creationflags') and len(a) < 14:
                k['creationflags'] = NO_WINDOW
            _popen_init(self, *a, **k)
        _nowin_init._sentinel_nowin = True
        _sp.Popen.__init__ = _nowin_init


def run(main):
    prog = os.path.basename(sys.argv[0])
    try:
        r = main()
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError) as e:
        sys.stderr.write(f'{prog}: error: {e.strerror}: {e.filename}\n')
        sys.exit(1)
    sys.exit(r if isinstance(r, int) else 0)


def need(*paths):
    ""
    for p in paths:
        if not os.path.exists(p):
            sys.stderr.write(f'{os.path.basename(sys.argv[0])}: error: No such file or directory: {p}\n')
            sys.exit(1)


def contain_tmp():
    ""




    import atexit
    import shutil
    import tempfile
    if os.environ.get('SENTINEL_TMP_JAIL'):
        return os.environ['SENTINEL_TMP_JAIL']
    d = tempfile.mkdtemp(prefix='sentinel_jail_')
    os.environ['SENTINEL_TMP_JAIL'] = os.environ['TMPDIR'] = d
    tempfile.tempdir = None
    atexit.register(shutil.rmtree, d, True)
    return d


def parsed_options(path):
    ""




    import ast
    import re
    try:
        src = open(path, errors='replace').read()
    except OSError:
        return set(), set()
    try:
        doc = ast.get_docstring(ast.parse(src)) or ''
    except SyntaxError:
        doc = ''
    O = r"""['"](--[a-z0-9][a-z0-9-]*)['"]"""
    val = set(re.findall(r"""(?:\.index\(\s*|\bopt\w*\(\s*)""" + O, src))
    val |= {m for m, rest in re.findall(r"""add_argument\(\s*""" + O + r"""([^)]*)\)""", src) if 'store_' not in rest}
    known = set(re.findall(r'(--[a-z0-9][a-z0-9-]*)', doc)) | val | {'--help'}
    known |= set(re.findall(O + r"""\s*(?:not\s+)?in\s+(?:_?sys\.argv|a|args|argv|rest|opts)\b""", src))
    known |= set(re.findall(r"""(?:==|!=)\s*""" + O, src))
    known |= set(re.findall(r"""add_argument\(\s*""" + O, src))


    known |= set(re.findall(r"""startswith\(\s*['"](--[a-z0-9][a-z0-9-]*)=['"]""", src))
    for grp in re.findall(r"""(?:\bin|=)\s*[\(\[\{]((?:\s*['"]--[a-z0-9-]+['"]\s*,?)+)[\)\]\}]""", src):
        known |= set(re.findall(r'(--[a-z0-9][a-z0-9-]*)', grp))
    val -= set(re.findall(r'(--[a-z0-9][a-z0-9-]*) \[', doc))
    return known, val


def known_options(path):
    return parsed_options(path)[0]


def usage_forms(doc, prog):
    ""
    import re
    out = []
    for line in (doc or '').splitlines():
        m = re.match(r'\s*(?:usage:\s*)?(?:python3\s+)?(?:tools/)?' + re.escape(prog) + r'\b(.*)', line, re.I)
        if m:
            out.append(m.group(1))
    return out


def takes_no_positional(doc, prog):
    ""

    import re
    forms = usage_forms(doc, prog)
    if not forms:
        return False
    for f in forms:
        f = re.split(r'\s{2,}|#|\(', f)[0]
        if '|' in f and not re.fullmatch(r'[^\[]*\[[^\]]*\|[^\]]*\][^\[]*', f):
            return False
        r = re.sub(r'\[-[^\]]*\]', '', f)
        r = re.sub(r'--?[A-Za-z0-9][\w-]*(\s+[A-Z][A-Za-z_]*\b|\s+<[^>]*>)?', '', r)
        if r.strip():
            return False
    return True


def guard(doc, strict=True):
    ""







    import traceback
    a = sys.argv[1:]
    prog = os.path.basename(sys.argv[0])
    if a[:1] in (['-h'], ['--help']) or any(x in ('-h', '--help') for x in a[1:]):
        try:
            print(doc); sys.stdout.flush()
        except BrokenPipeError:
            os._exit(0)
        sys.exit(0)
    if strict:
        known, takes = parsed_options(sys.argv[0])
        for i, x in enumerate(a):
            if x == '--':
                break
            if x.startswith('--') and x.split('=', 1)[0] not in known:
                sys.stderr.write(f'{prog}: error: unknown option {x} (see {prog} --help)\n'); sys.exit(2)


            if x in takes and (i + 1 >= len(a) or a[i + 1].startswith('--')):
                sys.stderr.write(f'{prog}: error: option {x} needs a value (see {prog} --help)\n'); sys.exit(2)



        if takes_no_positional(doc, prog):
            for i, x in enumerate(a):
                if x == '--':
                    break
                if not x.startswith('-') and not (i and (a[i - 1] in takes or (a[i - 1][:1] == '-' and a[i - 1][:2] != '--'))):
                    sys.stderr.write(f'{prog}: error: unexpected argument {x} (this tool takes options only - see '
                                     f'{prog} --help)\n'); sys.exit(2)
    me = os.path.abspath(sys.argv[0])


    argline = __import__('re').compile(r'argv|\ba\[|\b(?:a|argv|args)\.index\(|\bopt\(|\bargs?\[')

    def hook(t, e, tb):
        if issubclass(t, (FileNotFoundError, NotADirectoryError, IsADirectoryError)) and getattr(e, 'filename', None):
            sys.stderr.write(f'{prog}: error: {e.strerror}: {e.filename}\n'); sys.stderr.flush(); os._exit(1)
        if issubclass(t, (IndexError, ValueError, KeyError)):
            frames = [f for f in traceback.extract_tb(tb) if os.path.abspath(f.filename) == me]
            if frames and argline.search(frames[-1].line or ''):
                sys.stderr.write(f'{prog}: error: a missing or bad argument / option value ({t.__name__}: {e}) - see '
                                 f'{prog} --help\n'); sys.stderr.flush(); os._exit(2)
        sys.__excepthook__(t, e, tb)
    sys.excepthook = hook


if __name__ == '__main__':
    print(__doc__)


SKIP_EXIT = 77


def skip(msg):
    ""
    import os, sys
    print(f'{os.path.basename(sys.argv[0])[:-3]}: SKIP ({msg})', flush=True)
    sys.exit(SKIP_EXIT)
