#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""















import os
import re
import sys

ACTIONS = [('A', 'A button'), ('B', 'B button'), ('X', 'X button'), ('Y', 'Y button'), ('Z', 'Z button'),
           ('L', 'L trigger'), ('R', 'R trigger'), ('Start', 'Start / Pause'), ('DpadUp', 'D-pad up'),
           ('DpadDown', 'D-pad down'), ('DpadLeft', 'D-pad left'), ('DpadRight', 'D-pad right'),
           ('StickUp', 'Main stick up'), ('StickDown', 'Main stick down'), ('StickLeft', 'Main stick left'),
           ('StickRight', 'Main stick right'), ('CUp', 'C-stick up'), ('CDown', 'C-stick down'),
           ('CLeft', 'C-stick left'), ('CRight', 'C-stick right')]
PAD_ACTIONS = [a for a, _ in ACTIONS[:12]]
DEF_KEYS = {'A': 'Space', 'B': 'Left Shift', 'X': 'R', 'Y': 'F', 'Z': 'Q', 'L': 'Left Ctrl', 'R': 'E', 'Start': 'Return',
            'DpadUp': '1', 'DpadDown': '2', 'DpadLeft': '3', 'DpadRight': '4', 'StickUp': 'W', 'StickDown': 'S',
            'StickLeft': 'A', 'StickRight': 'D', 'CUp': 'Up', 'CDown': 'Down', 'CLeft': 'Left', 'CRight': 'Right'}
DEF_PAD = {'A': 'a', 'B': 'x', 'X': 'b', 'Y': 'y', 'Z': 'rightshoulder', 'L': 'lefttrigger', 'R': 'righttrigger',
           'Start': 'start', 'DpadUp': 'dpup', 'DpadDown': 'dpdown', 'DpadLeft': 'dpleft', 'DpadRight': 'dpright'}
DEF_STICK, DEF_DEADZONE = 'left', 21

PAD = ['a', 'b', 'x', 'y', 'leftshoulder', 'rightshoulder', 'lefttrigger', 'righttrigger', 'back', 'start',
       'leftstick', 'rightstick', 'dpup', 'dpdown', 'dpleft', 'dpright', 'guide']
PAD_NAMES = {'a': 'A', 'b': 'B', 'x': 'X', 'y': 'Y', 'leftshoulder': 'LB', 'rightshoulder': 'RB', 'lefttrigger': 'LT',
             'righttrigger': 'RT', 'back': 'Back / View', 'start': 'Start / Menu', 'leftstick': 'Left stick click',
             'rightstick': 'Right stick click', 'dpup': 'D-pad up', 'dpdown': 'D-pad down', 'dpleft': 'D-pad left',
             'dpright': 'D-pad right', 'guide': 'Guide', 'none': '(not on the controller)'}
PAD_CHOICES = [p for p in PAD if p != 'guide'] + ['none']
RESERVED_KEYS = {'Escape': 'opens the pause menu', 'F11': 'fullscreen', 'F8': 'marks "looks wrong" for the developer (Ctrl+F8: "slowdown")',
                 'F9': 'marks "sounds wrong" for the developer (Ctrl+F9: "something happened")'}
MARK_PAD = {'back': 'marks a moment for the developer (player 1, a short press)'}


HOT_ACTIONS = [('Mark', 'Mark "looks wrong" for the developer (short press; hold it + D-pad: Up slowdown, Down looks wrong, Left sounds wrong, Right something happened)'), ('MarkSound', 'Mark "sounds wrong" for the developer (short press)'),
               ('Pause', 'Pause menu (hold 4 seconds)')]
DEF_HOT = {'Mark': 'back', 'MarkSound': 'none', 'Pause': 'start'}
HOT_CHOICES = [p for p in PAD if p not in ('guide', 'lefttrigger', 'righttrigger')] + ['none']


DEF_GC_PAD = {'A': 'a', 'B': 'b', 'X': 'x', 'Y': 'y', 'Z': 'rightshoulder', 'L': 'lefttrigger', 'R': 'righttrigger',
              'Start': 'start', 'DpadUp': 'dpup', 'DpadDown': 'dpdown', 'DpadLeft': 'dpleft', 'DpadRight': 'dpright'}
DEF_GC_HOT = {'Mark': 'none', 'MarkSound': 'none', 'Pause': 'start'}



KEY_HOT = [('HdCycle', 'HD textures: next mode (Pack + AI, Pack only, AI only, Original)'),
           ('HdToggle', 'HD textures: Original <-> the last HD mode'),
           ('HdPackAi', 'HD textures: Pack + AI'), ('HdPack', 'HD textures: Pack only'),
           ('HdAi', 'HD textures: AI only'), ('HdOff', 'HD textures: Original')]
DEF_KEY_HOT = {'HdCycle': 'T', 'HdToggle': 'Y', 'HdPackAi': '5', 'HdPack': '6', 'HdAi': '7', 'HdOff': '8'}
KEY_MODS = ('Shift', 'Ctrl', 'Alt')
MOD_KEYS = {'Shift': ('Left Shift', 'Right Shift'), 'Ctrl': ('Left Ctrl', 'Right Ctrl'), 'Alt': ('Left Alt', 'Right Alt')}


def key_combo(v):
    ""
    v = (v or '').strip()
    if v.lower() == 'none':
        return (), 'none'
    parts = [x.strip() for x in v.split('+')]
    if v.endswith('+'):
        return None
    mods, key = parts[:-1], parts[-1]
    namel = {n.lower(): n for n in KEY_NAMES}
    ml = {m.lower(): m for m in KEY_MODS}
    if not key or key.lower() not in namel or any(m.lower() not in ml for m in mods) or len(set(m.lower() for m in mods)) != len(mods):
        return None
    key = namel[key.lower()]
    if any(key in MOD_KEYS[m] for m in MOD_KEYS):
        return None
    return tuple(m for m in KEY_MODS if m.lower() in {x.lower() for x in mods}), key


def combo_text(mods, key):
    return key if key == 'none' else '+'.join(list(mods) + [key])
GC_NAMES = {'a': 'A', 'b': 'B', 'x': 'X', 'y': 'Y', 'rightshoulder': 'Z', 'lefttrigger': 'L (analog)', 'righttrigger': 'R (analog)',
            'start': 'Start', 'dpup': 'D-pad up', 'dpdown': 'D-pad down', 'dpleft': 'D-pad left', 'dpright': 'D-pad right',
            'none': '(not on the controller)'}

KEYS = {f'Key{c}': c for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'}
KEYS.update({f'Digit{d}': str(d) for d in range(10)})
KEYS.update({f'Numpad{d}': f'Keypad {d}' for d in range(10)})
KEYS.update({f'F{n}': f'F{n}' for n in range(1, 13)})
KEYS.update({'Space': 'Space', 'Enter': 'Return', 'Tab': 'Tab', 'Backspace': 'Backspace', 'Escape': 'Escape',
             'ShiftLeft': 'Left Shift', 'ShiftRight': 'Right Shift', 'ControlLeft': 'Left Ctrl', 'ControlRight': 'Right Ctrl',
             'AltLeft': 'Left Alt', 'AltRight': 'Right Alt', 'CapsLock': 'CapsLock', 'ArrowUp': 'Up', 'ArrowDown': 'Down',
             'ArrowLeft': 'Left', 'ArrowRight': 'Right', 'Insert': 'Insert', 'Delete': 'Delete', 'Home': 'Home', 'End': 'End',
             'PageUp': 'PageUp', 'PageDown': 'PageDown', 'Minus': '-', 'Equal': '=', 'BracketLeft': '[', 'BracketRight': ']',
             'Backslash': '\\', 'Semicolon': ';', 'Quote': "'", 'Backquote': '`', 'Comma': ',', 'Period': '.', 'Slash': '/',
             'NumpadAdd': 'Keypad +', 'NumpadSubtract': 'Keypad -', 'NumpadMultiply': 'Keypad *', 'NumpadDivide': 'Keypad /',
             'NumpadEnter': 'Keypad Enter', 'NumpadDecimal': 'Keypad .'})
KEY_NAMES = set(KEYS.values())
ALL_FILE, GAME_FILE = 'controls_all.txt', 'controls_game.txt'

QUICK_CHOICES, DEF_QUICK = ('start', 'x', 'y', 'off'), 'start'


def defaults():
    return {'keys': dict(DEF_KEYS), 'pad': dict(DEF_PAD), 'stick': DEF_STICK, 'deadzone': DEF_DEADZONE,
            'players': {}, 'keyboard_player': 1, 'hot': dict(DEF_HOT), 'gc': {'pad': dict(DEF_GC_PAD), 'hot': dict(DEF_GC_HOT)},
            'keyhot': dict(DEF_KEY_HOT), 'quick': DEF_QUICK}


def _layout(c):
    return {'pad': dict(c['pad']), 'stick': c['stick'], 'deadzone': c['deadzone']}


def parse(text):
    ""
    c = defaults()
    keyl = {a.lower(): a for a, _ in ACTIONS}
    namel = {n.lower(): n for n in KEY_NAMES}
    own = {}
    for line in text.splitlines():
        if line.startswith('#') or '=' not in line:
            continue
        k, v = (x.strip() for x in line.split('=', 1))
        g = re.match(r'[Gg][Cc]\s+[Pp]ad\s+(.*)', k)
        if g:
            _apply_pad(c['gc'], g.group(1).strip(), v, keyl); continue
        m = re.match(r'[Pp]([2-4])\s+(.*)', k)
        if m:
            own.setdefault(m.group(1), []).append((m.group(2).strip(), v)); continue
        if k.lower() == 'quick panel':
            if v.lower() in QUICK_CHOICES:
                c['quick'] = v.lower()
            continue
        if k.lower() == 'keyboard player' and v.isdigit() and 1 <= int(v) <= 4:
            c['keyboard_player'] = int(v); continue
        s = re.match(r'[Ss]hortcut\s+(.*)', k)
        if s:
            kh = {x.lower(): x for x, _ in KEY_HOT}.get(s.group(1).strip().lower())
            cb = key_combo(v)
            if kh and cb:
                c['keyhot'][kh] = combo_text(*cb)
            continue
        _apply(c, k, v, keyl, namel)
    for n, lines in sorted(own.items()):
        lay = _layout(c)
        for k, v in lines:
            if k.lower().startswith('pad ') or k.lower() == 'deadzone':
                _apply(lay, k, v, keyl, namel)
        c['players'][n] = lay
    return c


def _apply_pad(lay, k, v, keyl):
    ""
    hotl = {a.lower(): a for a, _ in HOT_ACTIONS}
    if k.lower() in hotl and 'hot' in lay and v.lower() in HOT_CHOICES:
        lay['hot'][hotl[k.lower()]] = v.lower()
    elif k.lower() in keyl and keyl[k.lower()] in PAD_ACTIONS and v.lower() in PAD_CHOICES:
        lay['pad'][keyl[k.lower()]] = v.lower()


def _apply(c, k, v, keyl, namel):
    if k.lower().startswith('pad ') and k[4:].strip().lower() in {a.lower() for a, _ in HOT_ACTIONS}:
        if 'hot' in c:
            _apply_pad(c, k[4:].strip(), v, keyl)
        return
    if True:
        pad = k.lower().startswith('pad ')
        k = k[4:].strip() if pad else k
        if pad and k.lower() == 'stick' and v.lower() in ('left', 'right'):
            c['stick'] = v.lower()
        elif not pad and k.lower() == 'deadzone' and v.isdigit() and 0 <= int(v) <= 60:
            c['deadzone'] = int(v)
        elif pad and k.lower() in keyl and keyl[k.lower()] in PAD_ACTIONS and v.lower() in PAD_CHOICES:
            c['pad'][keyl[k.lower()]] = v.lower()
        elif not pad and k.lower() in keyl and v.lower() in namel and 'keys' in c:
            c['keys'][keyl[k.lower()]] = namel[v.lower()]


def validate(c):
    ""
    out, bad = defaults(), []
    if 'quick' in c:
        if c['quick'] in QUICK_CHOICES:
            out['quick'] = c['quick']
        else:
            bad.append(f"Quick panel: {c['quick']!r} is not one of {', '.join(QUICK_CHOICES)}")
    for a, v in (c.get('keys') or {}).items():
        if a not in DEF_KEYS:
            bad.append(f'unknown action {a}')
        elif v not in KEY_NAMES:
            bad.append(f'{a}: unknown key {v!r}')
        elif v in RESERVED_KEYS:
            bad.append(f'{a}: {v} {RESERVED_KEYS[v]} - choose another key')
        else:
            out['keys'][a] = v
    for a, v in (c.get('pad') or {}).items():
        if a not in DEF_PAD:
            bad.append(f'unknown controller action {a}')
        elif v not in PAD_CHOICES:
            bad.append(f'{a}: unknown controller button {v!r}')
        else:
            out['pad'][a] = v
    if c.get('stick', DEF_STICK) not in ('left', 'right'):
        bad.append('main stick must be left or right')
    else:
        out['stick'] = c.get('stick', DEF_STICK)
    try:
        dz = int(c.get('deadzone', DEF_DEADZONE))
        if not 0 <= dz <= 60:
            raise ValueError
        out['deadzone'] = dz
    except (TypeError, ValueError):
        bad.append('dead zone must be 0-60 %')
    try:
        kp = int(c.get('keyboard_player', 1))
        if not 1 <= kp <= 4:
            raise ValueError
        out['keyboard_player'] = kp
    except (TypeError, ValueError):
        bad.append('the keyboard plays as player 1-4')
    for a, v in (c.get('hot') or {}).items():
        if a not in DEF_HOT:
            bad.append(f'unknown shortcut {a}')
        elif v not in HOT_CHOICES:
            bad.append(f'{a}: {v!r} cannot be a shortcut button')
        else:
            out['hot'][a] = v
    gc = c.get('gc') or {}
    for a, v in (gc.get('pad') or {}).items():
        if a not in DEF_GC_PAD:
            bad.append(f'unknown GameCube controller action {a}')
        elif v not in PAD_CHOICES:
            bad.append(f'GameCube {a}: unknown button {v!r}')
        else:
            out['gc']['pad'][a] = v
    for a, v in (gc.get('hot') or {}).items():
        if a not in DEF_GC_HOT:
            bad.append(f'unknown GameCube shortcut {a}')
        elif v not in HOT_CHOICES:
            bad.append(f'GameCube {a}: {v!r} cannot be a shortcut button')
        else:
            out['gc']['hot'][a] = v
    for a, v in (c.get('keyhot') or {}).items():
        cb = key_combo(v)
        if a not in DEF_KEY_HOT:
            bad.append(f'unknown keyboard shortcut {a}')
        elif cb is None:
            bad.append(f'{a}: {v!r} is not a key (or Shift / Ctrl / Alt + a key)')
        elif cb[1] in RESERVED_KEYS:
            bad.append(f'{a}: {cb[1]} {RESERVED_KEYS[cb[1]]} - choose another key')
        else:
            out['keyhot'][a] = combo_text(*cb)
    for n, lay in (c.get('players') or {}).items():
        if str(n) not in ('2', '3', '4'):
            bad.append(f'unknown player {n}'); continue
        if lay is None:
            continue
        sub, sbad = validate({'pad': (lay or {}).get('pad') or {}, 'stick': (lay or {}).get('stick', out['stick']),
                              'deadzone': (lay or {}).get('deadzone', out['deadzone'])})
        bad += [f'player {n}: {b}' for b in sbad]
        out['players'][str(n)] = _layout(sub)
    return out, bad


def notes(c):
    ""
    w = []
    seen = {}
    for a, v in c['keys'].items():
        seen.setdefault(v, []).append(a)
    w += [f'Key {k} is used for {" and ".join(v)}' for k, v in seen.items() if len(v) > 1]
    seen = {}
    for a, v in c['pad'].items():
        if v != 'none':
            seen.setdefault(v, []).append(a)
    w += [f'Controller {PAD_NAMES[k]} is used for {" and ".join(v)}' for k, v in seen.items() if len(v) > 1]
    hot = c.get('hot') or DEF_HOT
    names = dict(HOT_ACTIONS)
    for a in ('Mark', 'MarkSound'):
        v = hot.get(a, 'none')
        if v != 'none' and v in seen:
            w.append(f'Controller {PAD_NAMES[v]} goes to the game ({" and ".join(seen[v])}), so "{names[a]}" does nothing - '
                     'choose a free button for it')
    if hot.get('Mark') != 'none' and hot.get('Mark') == hot.get('MarkSound'):
        w.append('Both marks are on the same button')
    gc = c.get('gc') or {}
    gseen = {}
    for a, v in (gc.get('pad') or {}).items():
        if v != 'none':
            gseen.setdefault(v, []).append(a)
    for a in ('Mark', 'MarkSound'):
        v = (gc.get('hot') or {}).get(a, 'none')
        if v != 'none' and v in gseen:
            w.append(f'GameCube controller: {GC_NAMES.get(v, v)} goes to the game ({" and ".join(gseen[v])}), so "{names[a]}" does nothing')
    kh, khn, gk = c.get('keyhot') or DEF_KEY_HOT, dict(KEY_HOT), {}
    for a, v in c['keys'].items():
        gk.setdefault(v, []).append(a)
    combos = {}
    for a, v in kh.items():
        cb = key_combo(v)
        if not cb or cb[1] == 'none':
            continue
        mods, key = cb
        combos.setdefault(combo_text(mods, key), []).append(khn.get(a, a))
        if not mods and key in gk:
            w.append(f'Key {key} goes to the game ({" and ".join(gk[key])}), so "{khn.get(a, a)}" does nothing - choose a free key')
        elif mods and key in gk:
            w.append(f'{combo_text(mods, key)} also presses {" and ".join(gk[key])} in the game ({key} is a game key)')
        for m in mods:
            used = [g for k2 in MOD_KEYS[m] for g in gk.get(k2, [])]
            if used:
                w.append(f'{combo_text(mods, key)} also presses {" and ".join(used)} in the game ({m} is a game key)')
    w += [f'{k} is used for {" and ".join(v)}' for k, v in combos.items() if len(v) > 1]
    return w


def text(c):
    L = ['# Game controls - written by the Sentinel window (Controls page). Format: runtime/controls.inc.']
    L += [f'{a} = {c["keys"][a]}' for a, _ in ACTIONS]
    L += [f'Pad {a} = {c["pad"][a]}' for a in PAD_ACTIONS]
    L += [f'Pad Stick = {c["stick"]}', f'Deadzone = {c["deadzone"]}']
    L.append(f'Quick panel = {c.get("quick") if c.get("quick") in QUICK_CHOICES else DEF_QUICK}')
    hot, gc = c.get('hot') or DEF_HOT, c.get('gc') or {'pad': DEF_GC_PAD, 'hot': DEF_GC_HOT}
    L += [f'Pad {a} = {hot.get(a, DEF_HOT[a])}' for a, _ in HOT_ACTIONS]
    L += [f'GC Pad {a} = {gc["pad"].get(a, DEF_GC_PAD[a])}' for a in PAD_ACTIONS]
    L += [f'GC Pad {a} = {gc["hot"].get(a, DEF_GC_HOT[a])}' for a, _ in HOT_ACTIONS]
    kh = c.get('keyhot') or DEF_KEY_HOT
    L += [f'Shortcut {a} = {kh.get(a, DEF_KEY_HOT[a])}' for a, _ in KEY_HOT]
    if c.get('keyboard_player', 1) != 1:
        L.append(f'Keyboard Player = {c["keyboard_player"]}')
    for n, lay in sorted((c.get('players') or {}).items()):
        L += [f'P{n} Pad {a} = {lay["pad"][a]}' for a in PAD_ACTIONS]
        L += [f'P{n} Pad Stick = {lay["stick"]}', f'P{n} Deadzone = {lay["deadzone"]}']
    return '\n'.join(L) + '\n'


def paths(games_dir, game=None):
    ""

    return os.path.join(games_dir, ALL_FILE) if not game else os.path.join(_gdir(games_dir, game), GAME_FILE)


def _gdir(games_dir, game):
    try:
        import libpaths
        return libpaths.game_dir(game, games_dir)
    except ImportError:
        return os.path.join(games_dir, game)


def load(games_dir, game=None):
    ""
    p = paths(games_dir, game)
    own = bool(game) and os.path.exists(p)
    src = p if own else paths(games_dir) if os.path.exists(paths(games_dir)) else None
    if not src and game and os.path.exists(os.path.join(_gdir(games_dir, game), 'controls.txt')):
        src = os.path.join(_gdir(games_dir, game), 'controls.txt')
    c = parse(open(src, encoding='utf-8', errors='replace').read()) if src else defaults()
    return {'controls': c, 'own': own, 'source': src or '', 'notes': notes(c)}


def save(games_dir, c, game=None):
    clean, bad = validate(c)
    if bad:
        raise ValueError('; '.join(bad))
    p = paths(games_dir, game)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8').write(text(clean))
    return clean


def controls_file(games_dir, game):
    ""
    for p in (paths(games_dir, game), paths(games_dir)):
        if os.path.exists(p):
            return p
    return None


def page_json():
    return {'actions': [{'id': a, 'label': l} for a, l in ACTIONS], 'pad_actions': PAD_ACTIONS, 'keys': KEYS,
            'pad': PAD, 'pad_choices': PAD_CHOICES, 'pad_names': PAD_NAMES, 'reserved': RESERVED_KEYS,
            'mark_pad': MARK_PAD, 'defaults': defaults(),
            'hot_actions': [{'id': a, 'label': l} for a, l in HOT_ACTIONS], 'hot_choices': HOT_CHOICES, 'gc_names': GC_NAMES,
            'key_hot': [{'id': a, 'label': l} for a, l in KEY_HOT], 'key_mods': list(KEY_MODS)}


def main():
    a = sys.argv[1:]
    if a and a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if a and a[0] != 'show':
        sys.stderr.write(f'sentinel_controls.py: error: unexpected argument {a[0]} (show <file>; see --help)\n'); return 2
    if a and a[0] == 'show':
        import clierr
        clierr.need(a[1])
        c = parse(open(a[1], encoding='utf-8', errors='replace').read())
        print(text(c), end='')
        for w in notes(c):
            print('note:', w)
        return 0
    print(text(defaults()), end='')
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
