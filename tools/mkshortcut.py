#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --args --crop --desc --game --ico --icon --icon-from --out --show --target --workdir env: -"""











import os
import struct
import sys
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

HAS_IDLIST, HAS_LINK_INFO, HAS_NAME, HAS_WORKING_DIR, HAS_ARGUMENTS, HAS_ICON, IS_UNICODE = 0x1, 0x2, 0x4, 0x10, 0x20, 0x40, 0x80
SHOW = {'normal': 1, 'max': 3, 'min': 7}


def string_data(s):
    return struct.pack('<H', len(s)) + s.encode('utf-16-le')


def id_list(target):
    ""

    items = [bytes.fromhex('14001f50e04fd020ea3a6910a2d808002b30309d')]
    drive, rest = target[:3], target[3:]
    items.append(struct.pack('<HB', 0x19, 0x2F) + drive.encode('ascii') + b'\0' * 19)
    parts = [x for x in rest.split('\\') if x]
    for i, name in enumerate(parts):
        is_file = i == len(parts) - 1
        body = struct.pack('<BBIHHH', 0x32 if is_file else 0x31, 0, 0, 0, 0, 0x20 if is_file else 0x10)
        body += name.encode('latin-1') + b'\0'
        if (len(body) + 2) % 2:
            body += b'\0'
        items.append(struct.pack('<H', len(body) + 2) + body)
    data = b''.join(items) + b'\0\0'
    return struct.pack('<H', len(data)) + data


def make_lnk(target, workdir=None, icon=None, args=None, desc=None, show='normal'):
    flags = HAS_IDLIST | HAS_LINK_INFO | IS_UNICODE
    strings = b''
    for flag, val in ((HAS_NAME, desc), (HAS_WORKING_DIR, workdir), (HAS_ARGUMENTS, args), (HAS_ICON, icon)):
        if val:
            flags |= flag
            strings += string_data(val)
    header = struct.pack('<I16sIIQQQIiIHHII', 0x4C, uuid.UUID('00021401-0000-0000-C000-000000000046').bytes_le,
                         flags, 0x20 if target.lower().endswith(('.bat', '.exe', '.cmd')) else 0, 0, 0, 0, 0, 0,
                         SHOW[show], 0, 0, 0, 0)
    assert len(header) == 0x4C
    volume = struct.pack('<IIII', 0x11, 3, 0, 0x10) + b'\0'
    base = target.encode('mbcs' if os.name == 'nt' else 'latin-1') + b'\0'
    hdr_size = 0x1C
    vol_off = hdr_size
    base_off = vol_off + len(volume)
    suffix_off = base_off + len(base)
    body = volume + base + b'\0'
    info = struct.pack('<IIIIIII', hdr_size + len(body), hdr_size, 1, vol_off, base_off, 0, suffix_off) + body
    return header + id_list(target) + info + strings + b'\0\0\0\0'


def make_ico(frame, crop, out, logo_crop=None):
    ""
    from PIL import Image
    im = Image.open(frame).convert('RGB').crop(crop)
    side = max(im.size)
    sq = Image.new('RGB', (side, side), (0, 0, 0))
    sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    sq = sq.resize((256, 256), Image.LANCZOS)
    sq.save(out, sizes=[(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)])


def main():
    a = sys.argv[1:]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    if not a:
        print(__doc__); sys.exit(2)
    if opt('--icon-from'):
        make_ico(opt('--icon-from'), tuple(int(v) for v in opt('--crop').split(',')), opt('--ico'))
        print('wrote', opt('--ico'))
        return
    if '--game' in a:
        import gameprofile
        g = opt('--game') if opt('--game') and not opt('--game').startswith('--') else None
        prof = gameprofile.load(g)
        pc = prof['pc_port_dir'].rstrip('\\')
        out = os.path.join(opt('--out', 'work'), f'{prof["title"].replace(":", "")}.lnk')
        data = make_lnk(f'{pc}\\Play {prof["short_title"]}.bat', workdir=pc, icon=f'{pc}\\{prof["game"]}.ico',
                        desc=f'{prof["title"]} (PC recompilation)', show=opt('--show', 'min'))
    else:
        if not opt('--target') or a[0].startswith('--'):
            sys.stderr.write('mkshortcut.py: error: give <out.lnk> --target <file> (or --game; see --help)\n'); sys.exit(2)
        out = a[0]
        data = make_lnk(opt('--target'), opt('--workdir'), opt('--icon'), opt('--args'), opt('--desc'),
                        opt('--show', 'normal'))
    open(out, 'wb').write(data)
    print(f'wrote {out} ({len(data)} bytes)')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); sys.exit(0)
    main()
