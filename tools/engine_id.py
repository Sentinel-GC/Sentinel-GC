#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""




import glob
import hashlib
import os
import sys


def runtime_id(root):
    h = hashlib.sha1()
    files = sorted(glob.glob(os.path.join(root, 'runtime', '*.c')) + glob.glob(os.path.join(root, 'runtime', '*.h')) +
                   glob.glob(os.path.join(root, 'runtime', '*.inc')), key=os.path.basename)
    for f in files:
        h.update(os.path.basename(f).encode() + b'\0' + open(f, 'rb').read().replace(b'\r\n', b'\n') + b'\0')
    return 'rt:' + h.hexdigest()[:7]


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    if len(sys.argv) > 1 and not sys.argv[1].startswith('-') and not os.path.isdir(sys.argv[1]):
        sys.stderr.write(f'engine_id.py: error: No such directory: {sys.argv[1]}\n'); sys.exit(1)
    if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help'):
        print(__doc__); sys.exit(0)
    print(runtime_id(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
