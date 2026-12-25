#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""





















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ('tools/discmodel_view.js',)
BEGIN = re.compile(r'/\*\s*VIEWER-UI BEGIN\b')
END = re.compile(r'/\*\s*VIEWER-UI END\s*\*/')
DRAW_CALLS = re.compile(r'\b(drawArrays|drawElements|texImage2D|texSubImage2D|compressedTexImage2D|bufferData|shaderSource|'
                        r'uniform(Matrix)?[1-4][fi]v?|blendFunc|depthFunc|enable|disable|clearColor|viewport|useProgram)\s*\(')
HUNK = re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')


def regions(text):
    ""

    out, start = [], None
    for n, line in enumerate(text.split('\n'), 1):
        if BEGIN.search(line):
            if start is not None:
                return None
            start = n
        elif END.search(line):
            if start is None:
                return None
            if n - 1 >= start + 1:
                out.append((start + 1, n - 1))
            start = None
    return None if start is not None else out


def _inside(rs, first, last):


    return any(a - 0.5 <= first and last <= b + 0.5 for a, b in rs)


def hunks(diff):
    ""

    out, cur = [], None
    for line in diff.split('\n'):
        m = HUNK.match(line)
        if m:
            a, b, c, d = int(m[1]), int(m[2] if m[2] is not None else 1), int(m[3]), int(m[4] if m[4] is not None else 1)
            cur = [a, a + b - 1, c, c + d - 1, []]
            if b == 0:
                cur[0] = cur[1] = a + 0.5
            if d == 0:
                cur[2] = cur[3] = c + 0.5
            out.append(cur)
        elif cur is not None and line.startswith('+') and not line.startswith('+++'):
            cur[4].append(line[1:])
    return [tuple(h) for h in out]


def classify(old_text, new_text, diff):
    ""
    if old_text is None or new_text is None:
        return False, 'the viewer file was added or removed'
    ro, rn = regions(old_text), regions(new_text)
    if ro is None or rn is None:
        return False, 'the VIEWER-UI markers are unbalanced (the whole viewer counts as drawing)'
    hs = hunks(diff)
    if not hs:
        return True, 'no change'
    for o1, o2, n1, n2, added in hs:
        if not (_inside(ro, o1, o2) and _inside(rn, n1, n2)):
            return False, f'lines {n1}-{n2} are model-drawing code (outside the VIEWER-UI parts)'
        for t in added:
            if DRAW_CALLS.search(t):
                return False, f'an interface line calls a drawing function: {t.strip()[:80]}'
    return True, f'{len(hs)} change(s), all in the viewer\'s interface parts'


def _git(*a):
    return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True)


def interface_only(base, files=FILES, worktree=True):
    ""

    for f in files:
        old = _git('show', f'{base}:{f}')
        old_text = old.stdout if old.returncode == 0 else None
        if worktree:
            p = os.path.join(ROOT, f)
            new_text = open(p, encoding='utf-8').read() if os.path.exists(p) else None
            diff = _git('diff', '-U0', base, '--', f).stdout
        else:
            new = _git('show', f'HEAD:{f}')
            new_text = new.stdout if new.returncode == 0 else None
            diff = _git('diff', '-U0', base, 'HEAD', '--', f).stdout
        ok, why = classify(old_text, new_text, diff)
        if not ok:
            return False, f'{f}: {why}'
    return True, why


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__)
        return 0 if a else 2
    if a[0] == 'regions':
        for f in FILES:
            rs = regions(open(os.path.join(ROOT, f), encoding='utf-8').read())
            print(f, 'UNBALANCED' if rs is None else ', '.join(f'{x}-{y}' for x, y in rs) or '(none marked)')
        return 0
    if a[0] == 'check':
        base = a[1] if len(a) > 1 else 'HEAD~1'
        ok, why = interface_only(base)
        print(('interface-only: ' if ok else 'drawing: ') + why)
        return 0 if ok else 1
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
