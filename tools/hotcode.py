#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --asm --from --funcs --profile --runtime --to --top env: -"""













import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.path.join(ROOT, 'games') if os.path.isdir(os.path.join(ROOT, 'games')) else '/home/user/nfrecomp/games'
HINTS = {
    'f32_from_bits': 'single -> double: F32-FAST (v2.00f) takes the host instruction for normal values',
    'f32_from_bits_exact': 'the out-of-line exact conversion (zero / denormal / inf / NaN only)',
    'psq_load_inl': 'paired-single load: unpacks two values - SIMD (both at once) is the next step',
    'psq_store_inl': 'paired-single store',
    'psq_ptr': 'host pointer for a guest address (+ range check): repeated per access - one check per block is cheaper',
    'psq_q': 'quantised paired-single type lookup (GQR): constant per block in practice',
    'rd32': 'guest memory read (address translation + byte swap)', 'wr32': 'guest memory write',
    'rd16': 'guest memory read', 'wr16': 'guest memory write', 'rd8': 'guest memory read', 'wr8': 'guest memory write',
    'f32_bits_ftz': 'double -> single store (flush to zero)', 'fma_hw': 'fused multiply-add (exact)',
}


def helper_ranges(path):
    ""
    out = []
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    rx = re.compile(r'^(?:static\s+)?(?:inline\s+)?(?:__attribute__\(\([^)]*\)\)\s+)?(?:static\s+)?(?:inline\s+)?'
                    r'[A-Za-z_][\w\s\*]*?\b([A-Za-z_]\w*)\s*\([^;]*$')
    one = re.compile(r'^(?:static\s+)?(?:inline\s+)?(?:__attribute__\(\([^)]*\)\)\s+)?[A-Za-z_][\w\s\*]*?\b([A-Za-z_]\w*)\s*\([^)]*\)\s*\{.*\}\s*(?:/\*.*\*/)?\s*$')
    cur = None
    for i, l in enumerate(lines, 1):
        o = one.match(l) if not l.startswith((' ', '\t', '#', '/', '*')) else None
        if o:
            if cur:
                out.append((cur[0], i - 1, cur[1])); cur = None
            out.append((i, i, o.group(1)))
            continue
        m = rx.match(l)
        if m and not l.startswith((' ', '\t', '#', '/', '*')) and '=' not in l.split('(')[0]:
            if cur:
                out.append((cur[0], i - 1, cur[1]))
            cur = (i, m.group(1))
        elif cur and l.startswith('}'):
            out.append((cur[0], i, cur[1])); cur = None
        elif cur is None and l.startswith('#define '):
            pass
    if cur:
        out.append((cur[0], len(lines), cur[1]))
    return out


def find_func(game, name):
    src = os.path.join(GAMES, game, 'src')
    for f in sorted(os.listdir(src)):
        if not f.endswith('.c'):
            continue
        t = open(os.path.join(src, f), encoding='utf-8', errors='replace').read()
        i = t.find(f'\nvoid {name}(Ctx *c) {{')
        if i >= 0:
            j = t.find('\n}\n', i)
            return t[i + 1:j + 3]
    return None


def analyse(game, name, top=12, asm_out=None, quiet=False, runtime=None):
    if not name.startswith('f_'):
        name = 'f_' + name.lower()
    body = find_func(game, name)
    if not body:
        print(f'hotcode: {name} is not in games/{game}/src'); return None
    import ast
    cc, flags = ast.literal_eval(open(os.path.join(GAMES, game, 'obj', 'flags.txt')).read())
    flags = [f for f in flags if f != '-g0'] + ['-g', '-S']
    if os.environ.get('CPU_TUNE') == 'native' and '-march=native' not in flags:
        flags = flags + ['-march=native']
    if runtime:
        flags = ['-I' + os.path.abspath(runtime)] + [f for f in flags if not (f.startswith('-I') and f.rstrip('/').endswith('runtime'))]
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, 'one.c'); s = os.path.join(d, 'one.s')
        open(c, 'w').write('#include "funcs.h"\n\n' + body)
        p = subprocess.run([cc] + flags + ['-o', s, c], capture_output=True, text=True)
        if p.returncode:
            print('hotcode: compile failed: ' + p.stderr[-400:]); return None
        asm = open(s).read()
        if asm_out:
            open(asm_out, 'w').write(asm)
    files, ranges = {}, {}
    for m in re.finditer(r'^\s*\.file\s+(\d+)\s+"([^"]+)"(?:\s+"([^"]+)")?', asm, re.M):
        n, a, b = m.group(1), m.group(2), m.group(3)
        files[n] = os.path.join(a, b) if b else a
    guest_lines = {}
    for i, l in enumerate(body.split('\n'), 3):
        m = re.search(r'/\* ([0-9a-f]{8}) ([0-9a-f]{8}) \*/', l)
        if m:
            guest_lines[i] = m.group(1)
    count, per_guest, total, cur, cur_line = {}, {}, 0, '?', 0
    in_func = False
    for l in asm.split('\n'):
        s = l.strip()
        if s.startswith(f'{name}:'):
            in_func = True
        if not in_func:
            continue
        if s.startswith('.cfi_endproc'):
            break
        m = re.match(r'\.loc\s+(\d+)\s+(\d+)', s)
        if m:
            f = files.get(m.group(1), '?'); ln = int(m.group(2))
            base = os.path.basename(f)
            if base in ('one.c',) or base == 'guest' or f.endswith('one.c'):
                cur = 'guest code (its own work)'; cur_line = ln
            else:
                if f not in ranges:
                    ranges[f] = helper_ranges(f) if os.path.exists(f) else []
                cur = next((nm for a, b, nm in ranges[f] if a <= ln <= b), base + ':' + str(ln))
                if base.startswith('string_fortified'):
                    cur = 'memcpy (byte copies, part of the helper around it)'
            continue
        if not s or s.startswith(('.', '#')) or s.endswith(':'):
            continue
        total += 1
        count[cur] = count.get(cur, 0) + 1

    blocks = re.split(r'\n(?=#line \d+ "guest")', body)
    if quiet:
        return total, count
    print(f'hotcode: {game} {name}: {total} machine instructions')
    for k, v in sorted(count.items(), key=lambda x: -x[1])[:top]:
        print(f'  {v:7d}  {v * 100 / max(1, total):5.1f} %  {k}' + (f'   - {HINTS[k]}' if k in HINTS else ''))
    return total, count


def profile_funcs(prof, frm, to, n):
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'profreport.py'), prof, '--top', '60']
                       + (['--from', frm] if frm else []) + (['--to', to] if to else []), capture_output=True, text=True)
    fs = re.findall(r'^\s+([\d.]+)%\s+(f_[0-9a-f]{8})', p.stdout, re.M)
    return fs[:n]


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a and a[0] in ('-h', '--help') else 2
    game = a[0]
    top = int(a[a.index('--top') + 1]) if '--top' in a else 12
    rt = a[a.index('--runtime') + 1] if '--runtime' in a else None
    if '--profile' in a:
        prof = a[a.index('--profile') + 1]
        n = int(a[a.index('--funcs') + 1]) if '--funcs' in a else 5
        fs = profile_funcs(prof, a[a.index('--from') + 1] if '--from' in a else None, a[a.index('--to') + 1] if '--to' in a else None, n)
        if not fs:
            print('hotcode: no guest function in the profile\'s top list'); return 1
        for share, fn in fs:
            print(f'== {fn}: {share} % of the samples')
            analyse(game, fn, top, runtime=rt)
        return 0
    asm = a[a.index('--asm') + 1] if '--asm' in a else None
    return 0 if analyse(game, a[1], top, asm, runtime=rt) else 1


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
