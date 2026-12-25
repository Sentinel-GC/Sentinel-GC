#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""











import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import os, shutil, subprocess, sys, time, urllib.parse

IS_WIN = os.name == 'nt'


def trash_dir():
    ""
    base = os.environ.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return os.path.join(base, 'Trash')


def _put_win(paths):
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [('hwnd', wintypes.HWND), ('wFunc', wintypes.UINT), ('pFrom', wintypes.LPCWSTR), ('pTo', wintypes.LPCWSTR),
                    ('fFlags', ctypes.c_uint16), ('fAnyOperationsAborted', wintypes.BOOL), ('hNameMappings', ctypes.c_void_p),
                    ('lpszProgressTitle', wintypes.LPCWSTR)]
    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400


    FOF_WANTNUKEWARNING = 0x4000
    op = SHFILEOPSTRUCTW(None, FO_DELETE, '\0'.join(os.path.abspath(p) for p in paths) + '\0\0', None,
                         FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_WANTNUKEWARNING, False, None, None)
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc or op.fAnyOperationsAborted:
        raise OSError(f'the Recycle Bin did not take the files (code {rc})')


def _put_xdg(paths):
    t = trash_dir()
    os.makedirs(os.path.join(t, 'files'), exist_ok=True); os.makedirs(os.path.join(t, 'info'), exist_ok=True)
    for p in paths:
        p = os.path.abspath(p)
        base, k = os.path.basename(p), 1
        name = base
        while os.path.exists(os.path.join(t, 'files', name)) or os.path.exists(os.path.join(t, 'info', name + '.trashinfo')):
            k += 1; name = f'{base}.{k}'
        with open(os.path.join(t, 'info', name + '.trashinfo'), 'w', encoding='utf-8') as f:
            f.write(f'[Trash Info]\nPath={urllib.parse.quote(p)}\nDeletionDate={time.strftime("%Y-%m-%dT%H:%M:%S")}\n')
        shutil.move(p, os.path.join(t, 'files', name))


def put(paths):
    ""
    paths = [p for p in paths if os.path.isfile(p) or os.path.isdir(p)]
    if not paths:
        return 0
    (_put_win if IS_WIN else _put_xdg)(paths)
    return len(paths)


def _restore_xdg(paths):
    t = trash_dir(); want = {os.path.abspath(p) for p in paths}; back = []
    info = os.path.join(t, 'info')
    for f in sorted(os.listdir(info), reverse=True) if os.path.isdir(info) else []:
        if not f.endswith('.trashinfo'):
            continue
        try:
            lines = dict(l.split('=', 1) for l in open(os.path.join(info, f), encoding='utf-8').read().splitlines() if '=' in l)
        except OSError:
            continue
        orig = urllib.parse.unquote(lines.get('Path', ''))
        src = os.path.join(t, 'files', f[:-len('.trashinfo')])
        if orig in want and orig not in back and os.path.isfile(src) and not os.path.exists(orig):
            os.makedirs(os.path.dirname(orig), exist_ok=True)
            shutil.move(src, orig); os.remove(os.path.join(info, f)); back.append(orig)
    return back


PS_RESTORE = r'''$want = @{}; foreach ($l in [IO.File]::ReadAllLines($args[0])) { if ($l) { $want[$l.ToLower()] = $l } }
$sh = New-Object -ComObject Shell.Application; $bin = $sh.NameSpace(10)
foreach ($it in @($bin.Items())) {
  $from = $it.ExtendedProperty('System.Recycle.DeletedFrom'); if (-not $from) { $from = $bin.GetDetailsOf($it, 1) }
  if (-not $from) { continue }
  $nm = $it.Name.ToLower(); $hit = $null
  foreach ($k in @($want.Keys)) {
    if ((Split-Path $k -Parent) -eq $from.ToLower() -and ([IO.Path]::GetFileName($k) -eq $nm -or [IO.Path]::GetFileNameWithoutExtension($k) -eq $nm)) { $hit = $k; break }
  }
  if ($hit -and -not (Test-Path -LiteralPath $want[$hit])) {
    New-Item -ItemType Directory -Force -Path $from | Out-Null
    $sh.NameSpace($from).MoveHere($it, 0x14); Write-Output $want[$hit]; $want.Remove($hit)
  }
}'''


def _restore_win(paths):
    import tempfile
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8') as f:
        f.write('\n'.join(os.path.abspath(p) for p in paths)); lst = f.name
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', PS_RESTORE, lst], capture_output=True,
                           text=True, timeout=300, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return [l.strip() for l in r.stdout.splitlines() if l.strip() and os.path.isfile(l.strip())]
    finally:
        os.remove(lst)


def restore(paths):
    ""
    return (_restore_win if IS_WIN else _restore_xdg)(list(paths))


def main(a):
    if len(a) >= 2 and a[0] == 'put':
        print(f'{put(a[1:])} file(s) moved to the bin'); return 0
    if len(a) >= 2 and a[0] == 'restore':
        print(f'{len(restore(a[1:]))} file(s) brought back'); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
