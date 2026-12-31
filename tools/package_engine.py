#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --no-installer --out --release --version env: -"""














import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import os
import subprocess
import sys
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
TOPS = ('tools', 'runtime', 'config', 'refs/hwcov', 'README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'CREDITS.md',
        'COMPATIBILITY.md', 'FEATURES.md', 'BUILDING.md', 'LICENSES')
STAMP = (2026, 12, 25, 12, 0, 0)


def engine_zip(src, z, ver, release=''):
    ""

    missing = [t for t in TOPS if not os.path.exists(os.path.join(src, t))]
    if missing:
        raise SystemExit(f'package_engine: {src} is not a complete source tree - missing: {", ".join(missing)}')
    n = 0
    os.makedirs(os.path.dirname(os.path.abspath(z)), exist_ok=True)
    sys.path.insert(0, os.path.join(src, 'tools'))
    import gamedata
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        def put(path, arc):
            zi = zipfile.ZipInfo(arc, STAMP)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, open(path, 'rb').read())
        for top in TOPS:
            base = os.path.join(src, top)
            if os.path.isfile(base):
                put(base, top); n += 1
                continue
            for dp, dirs, fs in os.walk(base):
                dirs[:] = sorted(d for d in dirs if d != '__pycache__')
                for f in sorted(fs):
                    if f.endswith('.pyc'):
                        continue
                    p = os.path.join(dp, f)
                    rel = os.path.relpath(p, src).replace(os.sep, '/')
                    if gamedata.pc_made(rel):
                        continue
                    put(p, rel); n += 1
        import engine_id
        zf.writestr(zipfile.ZipInfo('VERSION', STAMP), f'Sentinel GC engine {ver} {engine_id.runtime_id(src)}\n')
        if release:
            zf.writestr(zipfile.ZipInfo('RELEASE', STAMP), release + '\n')
    return n


def installer(src, z, exe, ver, toolchains=None):
    ""
    env = dict(os.environ, GC_TOOLCHAINS=toolchains) if toolchains else None
    return subprocess.run([sys.executable, os.path.join(src, 'tools', 'installer', 'build_installer.py'), '--engine-zip', z,
                           '--out', exe, '--version', ver], capture_output=True, text=True, env=env)


def tree_version(src):
    try:
        r = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=src, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else 'source'
    except OSError:
        return 'source'


def main(a):
    if '--out' not in a[:-1]:
        print(__doc__); return 2
    opt = lambda k, d='': a[a.index(k) + 1] if k in a[:-1] else d
    out = opt('--out')
    if os.path.isdir(os.path.join(ROOT, 'docs', 'public')):

        sys.exit('package_engine: this is the maintainer\'s tree (docs/public is here) - its download is made by the release tools')
    ver = opt('--version') or tree_version(ROOT)
    rel = opt('--release').lstrip('v')
    z = os.path.join(out, 'engine.zip')
    n = engine_zip(ROOT, z, ver, rel)
    print(f'package_engine: {z} ({n} files, {os.path.getsize(z)} bytes)' + (f', release {rel}' if rel else ''))
    if '--no-installer' in a:
        return 0
    exe = os.path.join(out, 'SentinelSetup.exe')
    r = installer(ROOT, z, exe, ver)
    if r.returncode:
        print(f'package_engine: SentinelSetup.exe not built: {(r.stdout + r.stderr).strip()[-400:]}')
        return 1
    print(f'package_engine: {exe} ({os.path.getsize(exe)} bytes)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
