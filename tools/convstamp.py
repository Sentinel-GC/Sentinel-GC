"""Part of Sentinel GC (see README.md). usage: options:  env: -"""











import atexit
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = 'SENTINEL_CONVERT_TRACE'
STAMP = 'convert_stamp.json'
VERSION = 2








V1_DRIVERS = ('sha1:1a8f4cb96fd1249dae6de738fb880cb00458b0e9',)
ORCHESTRATION = ('gcport.py', 'clierr.py', 'libpaths.py', 'convstamp.py')

_seen = set()
_hooked = False


def _hook(event, args):
    if event != 'open' or not args:
        return
    p, mode = args[0], args[1] if len(args) > 1 else None
    flags = args[2] if len(args) > 2 else 0
    if not isinstance(p, str):
        return
    if isinstance(mode, str):
        if any(ch in mode for ch in 'wax+'):
            return
    elif isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR):
        return
    _seen.add(os.path.abspath(p))


def _install():
    global _hooked
    if not _hooked:
        sys.addaudithook(_hook)
        _hooked = True


def _modules():
    out = set()
    for m in list(sys.modules.values()):
        f = getattr(m, '__file__', None)
        if f and f.endswith('.py') and os.path.abspath(f).startswith(ROOT + os.sep):
            out.add(os.path.abspath(f))
    return out


def child():
    ""
    out = os.environ.get(ENV)
    if not out:
        return
    _install()

    def dump():
        try:
            with open(out, 'a', encoding='utf-8') as f:
                for p in sorted(_seen | _modules()):
                    f.write(p + '\n')
        except OSError:
            pass
    atexit.register(dump)


def _wanted(p, gdir):
    p = os.path.abspath(p)
    if p.endswith(('.pyc', '.tmp')) or os.sep + '__pycache__' + os.sep in p:
        return False
    for out in ('src', 'obj', 'vdisc'):
        if p.startswith(os.path.join(os.path.abspath(gdir), out) + os.sep):
            return False
    if p.endswith(STAMP) or p.endswith('.trace'):
        return False
    if os.path.dirname(p) == os.path.join(ROOT, 'tools') and os.path.basename(p) in ORCHESTRATION:
        return False



    if not os.path.exists(p) and p.startswith(os.path.abspath(gdir) + os.sep):
        return True
    return os.path.isfile(p)


def _base(p):
    ""
    return p.replace('\\', '/').rsplit('/', 1)[-1]


def _sig(p):
    ""
    try:
        if p.startswith(ROOT + os.sep) and not p.startswith(os.path.join(ROOT, 'games') + os.sep) \
                and os.path.getsize(p) < 64 * 2**20:
            with open(p, 'rb') as f:
                return 'sha1:' + hashlib.sha1(f.read()).hexdigest()
        st = os.stat(p)
        return f'stat:{st.st_size}:{st.st_mtime_ns}'
    except OSError:
        return 'missing'








EQUIV_FILE = os.path.join(ROOT, 'tools', 'convert_equiv.json')
_equiv_cache = {}


def _equiv():
    try:
        m = os.path.getmtime(EQUIV_FILE)
    except OSError:
        return {}
    if _equiv_cache.get('m') != m:
        try:
            _equiv_cache.update(m=m, pairs=json.load(open(EQUIV_FILE, encoding='utf-8')).get('pairs') or {})
        except (OSError, ValueError):
            _equiv_cache.update(m=m, pairs={})
    return _equiv_cache['pairs']


def same(path, recorded):
    ""

    cur = _sig(path)
    if cur == recorded:
        return 1
    eq, s = _equiv(), recorded
    for _ in range(8):
        s = eq.get(s)
        if s is None:
            return 0
        if s == cur:
            return 2
    return 0


def canon(sig):
    ""

    back = {}
    for a, b in _equiv().items():
        back.setdefault(b, a)
    for _ in range(8):
        if sig not in back:
            break
        sig = back[sig]
    return sig


def is_equiv_new(sig):
    ""
    return sig in set(_equiv().values())


def start(gdir):
    trace = os.path.join(gdir, STAMP + '.trace')
    try:
        os.remove(trace)
    except OSError:
        pass
    os.environ[ENV] = trace
    _seen.clear()
    _install()


def finish(gdir, key):
    ""
    trace = os.path.join(gdir, STAMP + '.trace')
    files = set(_seen) | _modules()
    try:
        files |= {l.strip() for l in open(trace, encoding='utf-8') if l.strip()}
    except OSError:
        pass
    os.environ.pop(ENV, None)
    try:
        os.remove(trace)
    except OSError:
        pass
    entries = {p: _sig(p) for p in sorted(files) if _wanted(p, gdir)}
    json.dump({'version': VERSION, 'key': key, 'files': entries}, open(os.path.join(gdir, STAMP), 'w'), indent=0)
    return len(entries)


def unchanged(gdir, key):
    p = os.path.join(gdir, STAMP)
    try:
        st = json.load(open(p))
    except (OSError, ValueError):
        return False, 'no record of the last conversion'
    migrated = False
    if st.get('version') == 1 and any(_base(f) == 'gcport.py' and s in V1_DRIVERS for f, s in (st.get('files') or {}).items()):
        migrated = True
    elif st.get('version') != VERSION:
        return False, 'record from an older Sentinel'
    if st.get('key') != key:
        return False, 'the disc or the game\'s settings changed'
    if not os.path.exists(os.path.join(gdir, 'src', 'table.c')):
        return False, 'no converted code'
    files = st.get('files') or {}
    if not any(os.path.basename(f) == 'emit.py' for f in files):
        return False, 'incomplete record (the translator was not in it)'
    if not migrated and not any(_base(f) == 'convert_game.py' for f in files):
        return False, 'incomplete record (convert_game.py was not in it)'
    moved = 0
    for f, sig in files.items():
        if _base(f) in ORCHESTRATION:
            continue
        k = same(f, sig)
        if not k:
            return False, f'changed: {os.path.relpath(f, ROOT) if f.startswith(ROOT) else f}'
        moved += k == 2
    if moved and not migrated:
        try:
            st['files'] = {f: (sig if _base(f) in ORCHESTRATION else _sig(f)) for f, sig in files.items()}
            json.dump(st, open(p, 'w'), indent=0)
        except OSError:
            pass
        return True, f'{len(files)} files the conversion reads are unchanged ({moved} differ only in comment wording)'
    return True, f'{len(files)} files the conversion reads are unchanged'


NOTE_KEY = re.compile(r'^_|(?:^|_)(?:why|note|notes|doc|comment)$')


def _json_same_data(old_b, new_b):
    ""


    def data(x):
        if isinstance(x, dict):
            return {k: data(v) for k, v in x.items() if not NOTE_KEY.search(k)}
        if isinstance(x, list):
            return [data(v) for v in x]
        return x
    try:
        return data(json.loads(old_b.decode('utf-8'))) == data(json.loads(new_b.decode('utf-8')))
    except (ValueError, UnicodeDecodeError):
        return False


def make_equiv(old_commit, run=None):
    ""

    import subprocess
    import scrub
    run = run or subprocess.run
    names = run(['git', 'diff', '--name-only', old_commit, 'HEAD', '--', 'tools', 'config'], cwd=ROOT, capture_output=True, text=True).stdout.split('\n')
    try:
        doc = json.load(open(EQUIV_FILE, encoding='utf-8'))
    except (OSError, ValueError):
        doc = {}
    pairs = doc.get('pairs') or {}
    added, refused = 0, []
    for n in [x for x in names if x]:
        new_p = os.path.join(ROOT, n)
        old_b = run(['git', 'show', f'{old_commit}:{n}'], cwd=ROOT, capture_output=True).stdout
        if not os.path.isfile(new_p) or not old_b:
            continue
        new_b = open(new_p, 'rb').read()
        try:
            ok = scrub.scrub_text(old_b.decode('utf-8')) == new_b.decode('utf-8')
        except UnicodeDecodeError:
            ok = False
        if not ok and n.endswith('.json'):
            ok = _json_same_data(old_b, new_b)
        if not ok:
            refused.append(n); continue
        a, b = 'sha1:' + hashlib.sha1(old_b).hexdigest(), 'sha1:' + hashlib.sha1(new_b).hexdigest()
        if a != b and pairs.get(a) != b:
            pairs[a] = b; added += 1
    doc = {'_doc': 'tools/convstamp.py: a file content a conversion record may hold -> a later content that converts '
                   'identically (only names in comments / notes differ). Written ONLY by `convstamp.py equiv <old commit>`.',
           'pairs': dict(sorted(pairs.items()))}
    json.dump(doc, open(EQUIV_FILE, 'w', encoding='utf-8'), indent=1)
    return added, refused


def main():
    ""
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == 'equiv':
        added, refused = make_equiv(a[1])
        print(f'convstamp: {added} file version(s) added to tools/convert_equiv.json (only names changed since {a[1]}); '
              f'{len(refused)} file(s) changed in other ways - their games convert again if a conversion read them'
              + (': ' + ', '.join(refused[:12]) + (' ...' if len(refused) > 12 else '') if refused else ''))
        sys.exit(0)
    if len(a) != 2 or a[0] != 'show':
        print(__doc__ + '\nusage: convstamp.py show <games/name>\n       convstamp.py equiv <old commit>'); sys.exit(2)
    gdir = os.path.abspath(a[1])
    try:
        st = json.load(open(os.path.join(gdir, STAMP)))
    except (OSError, ValueError):
        sys.exit(f'convstamp: no {STAMP} in {gdir} (not converted since v1.68)')
    files = st.get('files') or {}
    changed = [f for f, s in files.items() if _sig(f) != s]
    for f in sorted(files):
        print(('CHANGED ' if f in changed else '        ') + (os.path.relpath(f, ROOT) if f.startswith(ROOT) else f))
    print(f'convstamp: {len(files)} files read by the last conversion, {len(changed)} changed since'
          + (' -> the next port converts again' if changed else ' (the plan key is checked by gcport)'))


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__ + '\nusage: convstamp.py show <games/name>')
    main()
