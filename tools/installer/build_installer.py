#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --ai --engine-zip --out --posix --version env: -"""











import io
import os
import struct
import subprocess
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'tools', 'installer')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
MAGIC = b'SNTLPAY1'
MANIFEST = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <assemblyIdentity type="win32" name="ProjectSentinel.{name}" version="1.0.0.0"/>
  <description>Sentinel GC {name}</description>
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
    <requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo>
  <dependency><dependentAssembly><assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0"
    processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/></dependentAssembly></dependency>
  <application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>
    <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true/pm</dpiAware>
    <dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2</dpiAwareness>
  </windowsSettings></application>
</assembly>
"""


def wincc():
    for d in (os.environ.get('GC_TOOLCHAINS') or os.path.join(ROOT, '..', 'toolchains'), os.path.join(ROOT, '..', 'toolchains'), '/home/user/toolchains', '/tmp/toolchains'):
        p = os.path.join(d, 'llvm-mingw', 'bin', 'x86_64-w64-mingw32-clang')
        if os.path.exists(p):
            return p
    sys.exit('build_installer: llvm-mingw not found - python3 tools/fetch_toolchains.py')


def make_icon(path):
    ""

    from PIL import Image
    im = Image.open(os.path.join(HERE, 'sentinel_logo.png')).convert('RGBA')
    im.resize((256, 256), Image.LANCZOS).save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def pins(version, P=None):
    import setup_sentinel
    P = P or setup_sentinel.PYTHON
    return (f'#define PY_URL "{P["url"]}"\n#define PY_SHA256 "{P["sha256"]}"\n#define PY_SIZE {int(P["size"])}LL\n'
            f'#define SETUP_VERSION "{version}"\n')


def version_text():
    v = subprocess.run(['git', 'log', '-1', '--format=%h %cd', '--date=short'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return v or 'dev'


def build_posix(out, version, py=None):
    with tempfile.TemporaryDirectory() as t:
        open(os.path.join(t, 'pins.h'), 'w').write(pins(version, py))
        r = subprocess.run(['cc', '-O1', '-Wall', '-Wno-format-truncation', '-I', t, '-o', out, os.path.join(HERE, 'setup.c')], capture_output=True, text=True)
        if r.returncode:
            sys.exit('build_installer: posix build failed:\n' + r.stderr[-2000:])
    return out


def build_win(t, version):
    cc = wincc(); rc = cc.replace('clang', 'windres')
    ico = os.path.join(t, 'Sentinel.ico'); make_icon(ico)
    open(os.path.join(t, 'pins.h'), 'w').write(pins(version))
    exes = {}
    for name, src, libs in (('SentinelSetup', 'setup.c', ['-lole32', '-luuid', '-lshell32', '-lcomctl32']), ('Sentinel', 'launcher.c', [])):
        open(os.path.join(t, name + '.manifest'), 'w').write(MANIFEST.format(name=name))
        open(os.path.join(t, name + '.rc'), 'w').write(f'1 ICON "Sentinel.ico"\n1 24 "{name}.manifest"\n')
        r = subprocess.run([rc, name + '.rc', '-O', 'coff', '-o', name + '.res.o'], cwd=t, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'build_installer: resources of {name} failed:\n{r.stderr[-1500:]}')
        exe = os.path.join(t, name + '.exe')
        r = subprocess.run([cc, '-O2', '-s', '-static', '-Wl,--no-insert-timestamp', '-municode', '-mwindows', '-Wall', '-Wno-missing-field-initializers', '-I', t,
                            '-o', exe, os.path.join(HERE, src), os.path.join(t, name + '.res.o')] + libs, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'build_installer: {name}.exe failed:\n{r.stderr[-2000:]}')
        exes[name] = exe
    gciso = os.path.join(t, 'gciso.exe')
    r = subprocess.run([cc, '-O2', '-s', '-static', '-Wl,--no-insert-timestamp', '-o', gciso, os.path.join(ROOT, 'tools', 'gciso.c')], capture_output=True, text=True)
    if r.returncode:
        sys.exit('build_installer: gciso.exe failed:\n' + r.stderr[-1500:])
    return exes['SentinelSetup'], {'Sentinel.exe': exes['Sentinel'], 'Sentinel.ico': ico, 'gciso.exe': gciso}


def append_payload(setup_exe, files, out):
    ""
    prog = open(setup_exe, 'rb').read()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w', format=tarfile.USTAR_FORMAT) as tf:
        for name, src in sorted(files.items()):
            ti = tf.gettarinfo(src, arcname=name); ti.uid = ti.gid = 0; ti.uname = ti.gname = ''; ti.mode = 0o644
            with open(src, 'rb') as f:
                tf.addfile(ti, f)
    with open(out, 'wb') as f:
        f.write(prog); f.write(buf.getvalue()); f.write(struct.pack('<Q', len(prog))); f.write(MAGIC)
    return len(prog), len(buf.getvalue())


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    version = a[a.index('--version') + 1] if '--version' in a else version_text()
    if '--posix' in a:
        print('build_installer: ' + build_posix(a[a.index('--posix') + 1], version)); return 0
    ez = a[a.index('--engine-zip') + 1] if '--engine-zip' in a else sys.exit('build_installer: --engine-zip PATH needed')
    out = a[a.index('--out') + 1] if '--out' in a else sys.exit('build_installer: --out PATH needed')
    if not os.path.isfile(ez):
        sys.exit(f'build_installer: {ez} not found')
    with tempfile.TemporaryDirectory() as t:
        setup, parts = build_win(t, version)
        files = dict(parts); files['engine.zip'] = ez
        if '--ai' in a:
            ai = a[a.index('--ai') + 1]
            pieces = sorted(f for f in os.listdir(ai) if f.startswith('Sentinel AI upscaler.7z.'))
            if not pieces:
                sys.exit(f'build_installer: --ai: no "Sentinel AI upscaler.7z.0NN" pieces in {ai}')
            for f in pieces:
                files[f] = os.path.join(ai, f)
        n_prog, n_pay = append_payload(setup, files, out)
        od = os.path.dirname(os.path.abspath(out))
        for name in ('Sentinel.exe', 'Sentinel.ico', 'gciso.exe'):
            with open(parts[name], 'rb') as s, open(os.path.join(od, name), 'wb') as d:
                d.write(s.read())
    print(f'build_installer: {out} ({os.path.getsize(out) >> 20} MB: setup {n_prog >> 10} KB + {len(files)} files {n_pay >> 20} MB: '
          f'{", ".join(sorted(files))}) version {version}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
