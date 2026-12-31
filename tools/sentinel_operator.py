#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --all env: -"""































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, json, os, re, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
GAMES = os.path.join(ROOT, 'games')
INDEX = os.path.join(ROOT, 'build', 'operator_index.json')
SURE = ['proven', 'learned', 'seen', 'named', 'guess', 'refuted']


ROLES = {
    'movie_player':   "plays one of the game's movie files (called with the file's path)",
    'pc_port_change': "a routine a PC port of the game had to change (reference: its source's PC-only blocks, named by the "
                      "decompilation - config/<g>.pcport.json, tools/oppcport.py; v2.01u)",
    'aspect_constant': "a 4:3 screen-shape number the game loads (a candidate for its own camera's aspect - widescreen "
                       "makes it 16:9 so the game draws the world at the new edges; games/<g>/widescreen.json, tools/opwide.py; "
                       "v2.01v O1)",
    'other_version_change': "a routine another release of the game changed to add a feature (reference: the routines only "
                            "that release has and their callers this one has too, named by the decompilation - "
                            "config/<g>.versions.json, tools/opversions.py; v2.01u)",
    'model_format':   "how the disc keeps its 3D models, and whether Sentinel reads them (discovery's models kind; "
                      "a format no reader knows yet = the next reader to write - v2.01v X10)",
    'move_format':    "how the disc keeps its models' animations (moves), and whether Sentinel reads them (discovery's "
                      "moves kind; v2.01w W21 - a format no reader knows yet = the next reader to write)",
    'sound_effect_format': "how the disc keeps its sound effects, and whether Sentinel reads them (discovery's sfx kind; "
                           "v2.01w W21)",
    'attach_point':   "where a part sits on a model: a named point of its skeleton (Metroid's GUN_LCTR / VISOR_LCTR) or "
                      "a table in the game's program (Mario Kart's wheel positions) - the assembly detector's evidence "
                      "(v2.01x X1; the X5 detectors start from these)",
    'reader_checklist': "which of the viewer's picture and model features the game's model reader passes on (edges / mirror, "
                        "see-through, colour, layers, skin, HD keys, version - tools/readercheck.py; v2.01x: "
                        "the gaps show before a new game's models are looked at)",
    'model_look':     "how the game's models look when drawn - the look check's sweep of every model from six sides: how many "
                      "were looked at, which drew nothing / blank / static / changed shape with HD, and which flags the developer "
                      "judged normal (tools/lookcheck.py sweep; v2.01y: the Operator keeps learning)",
    'drawn_like_dolphin': "how many of the game's kept frames Sentinel draws the way Dolphin draws them (tools/lookcheck.py "
                          "dolphin: both draw the same captured frame), and for each that differs how much and the developer's "
                          "verdict - engine bug, reader bug, Dolphin's shortcut or still open "
                          "(v2.01y)",
    'hardware_like_dolphin': "what the game asked the hardware for in Sentinel and in Dolphin with the same input (tools/blackbox.py, "
                             "the Black Box): per channel - disc reads, sound chip mails and AX lists, ARAM / audio DMA, mixed "
                             "sound, controller, interrupts, memory card, picture copies - the same, only timing, or different, "
                             "with the developer's verdict for each difference (config/blackbox_verdicts.json; "
                             "v2.01y)",
    'frame_rate':     "pictures a second in Sentinel against Dolphin, stretch by stretch (tools/blackbox.py v4; v7 learns it)",
    'crash_or_hang':  "a Black Box run where one side stopped (crash, early end, or no new field for 2 minutes) while the other went on",
    'sound_like_dolphin': "the mixed sound itself against Dolphin's: how alike, silent-vs-loud stretches, clicks, brightness (blackbox.py sound)",
    'drawn_through_run': "frames captured all through a run, drawn by Dolphin and Sentinel (blackbox.py pictures)",
    'chip_like_dolphin': "what the sound chip answered the game, against Dolphin (the dsp? channel, blackbox.py v6)",
    'routine_checked': "a routine run once in Sentinel and once in Dolphin's exact CPU from the same memory: match / DIFFERENT / reads the chips (blackbox.py routines)",
    'random_state':   "where the game keeps its random number state (found in its code; proven when it changes during a run)",
    'state_variable': "a variable of the game that differed from Dolphin right before the first real difference (blackbox.py why)",
    'disc_layout':    "Dolphin builds this game's disc with the files at other places (the Black Box compares its reads by data)",
    'blackbox_pattern': "a difference a learned pattern calls probably harmless - the same kind the developer judged harmless in another game",

    'own_module':     "a program module the game makes itself and links at run time (not a file of the disc - F-Zero GX "
                      "keeps its whole main program encrypted in a data file): seen = linked, runs as run-time code; "
                      "learned = saved by the engine (captured_rels), the next Update translates it; proven = translated ahead",
    'run_time_code':  "how much of the game ran without a translation in its test run (routines interpreted, regions "
                      "translated while playing) - the games whose speed the run-time translator decides, most first",
    'sound_engine':   "the sound engine the game's mails to the sound chip show: AX command lists (BABE mails), another DSP "
                      "program, or none (tools/blackbox.py; v2.01y)",
    'sparring_todo':  "a GameCube feature this game uses that no Sparring Partner test covers yet, ranked by games x differences x "
                      "past bugs (tools/sparring.py; v2.02c P22) - what the test disc should prove next",
    'chain_case':     "a difference the chain found in a captured frame (tools/chaincheck.py --save): kind model_format (a reader), "
                      "renderer (Dolphin draws a surface differently from Sentinel) or viewer (the Gallery does) - a lead, filed by "
                      "kind so the same kind is recognised in the next game (v2.02c Part C)",
    'drawing_check':  "how many of the pictures a disc model has the game drew with the same texture coordinates in a frame "
                      "(tools/drawcheck.py --save; a picture drawn differently = a reader or engine lead - v2.01x X2)",
    'sound_link':     "a sound (or effect) tied to a model's move at a frame - from the game's own data or learned by watching "
                      "(the X5 sound / effects detectors; v2.01x)",
    'drawn_by_game':  "the game drew the reader's models ITSELF (tools/gamedraw.py: a scene of its own pointed at one model - Melee's "
                      "Trophy Gallery - one frame each): how many it drew the way the reader has them, per kind (trophies, "
                      "costumes, items, stage objects), the ones that differ, and the same frames drawn by Dolphin (v2.01z, "
                      "the game's own drawing of a model, to compare against)",
    'move_proven':    "a move of the reader's that explains a fighter the game drew in a match (gamedraw.py move: the reader's "
                      "move posed and fitted with one similarity transform; the leftover share of the size)",
    'game_draw_recipe': "how Sentinel makes this game draw one model, or play a scripted match, itself (config/gamedraw.json)",
    'view_3d':        "the 3D view the game draws with, measured from a frame it drew: its shape (aspect), field of view "
                      "and how many 3D / 2D draws a picture has (tools/capmodel.py snapshots; widescreen evidence - v2.01v X10)",
    'movie_test':     "how Sentinel plays a movie through the game's own player (the movie test's recipe)",
    'song_player':    "starts a song by its number (the game's own music code)",
    'song_stop':      'stops all music / sound',
    'sound_test':     "how Sentinel plays every song through the game's own music code (the sound test's recipe)",
    'file_loader':    "reads a whole file from the disc by its name (proven: called with a path, the game read that file once)",
    'debug_menu':     "a menu the developers left on the disc, and how Sentinel opens it",
    'level_select':   "the developers' level select (a debug menu that jumps to any level)",
    'cheat_function': "a game function a built-in cheat calls (e.g. give a weapon)",
    'file_open':      'opens a file on the disc (Nintendo SDK)',
    'file_read':      'reads from the disc (Nintendo SDK)',
    'controller_read': 'reads the controllers (Nintendo SDK)',
    'memcard_open':   'opens a memory card file (Nintendo SDK)',
    'memcard_write':  'writes a memory card file (Nintendo SDK)',
    'frame_wait':     'waits for the next picture (Nintendo SDK)',
    'debug_print':    "prints a developers' message (Nintendo SDK)",
    'sound_init':     'starts the sound system (Nintendo SDK)',
    'screen_copy':    'copies the drawn picture out (Nintendo SDK)',
    'thread_create':  'starts a thread (Nintendo SDK)',
}

SDK_ROLES = {'DVDOpen': 'file_open', 'DVDFastOpen': 'file_open', 'DVDReadAsyncPrio': 'file_read', 'DVDReadPrio': 'file_read',
             'PADRead': 'controller_read', 'CARDOpen': 'memcard_open', 'CARDWrite': 'memcard_write',
             'CARDWriteAsync': 'memcard_write', 'VIWaitForRetrace': 'frame_wait', 'OSReport': 'debug_print',
             'AXInit': 'sound_init', 'GXCopyDisp': 'screen_copy', 'OSCreateThread': 'thread_create'}


def say(msg):
    print(f'[operator] {msg}', flush=True)


def _json(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return default


def gdir(game):
    import libpaths
    return libpaths.game_dir(game, GAMES)


def disc_id(game, gd=None):
    return str((_json(os.path.join(gd or gdir(game), 'game.json'), {}) or {}).get('id', ''))


def known_entry(game, gd=None):
    ""
    k = _json(os.path.join(TOOLS, 'knowngames.json'), {}) or {}
    e = k.get(disc_id(game, gd))
    return e if isinstance(e, dict) else {}


def _hex(v):
    try:
        return f'0x{int(str(v), 16):08x}'
    except (TypeError, ValueError):
        return None


def entry(role, addr, how, evidence, sure, data=None):
    e = {'role': role, 'addr': _hex(addr) if addr is not None else None, 'how': how, 'evidence': evidence, 'sure': sure}
    if data is not None:
        e['data'] = data
    return e




def from_knowngames(game, gd):
    ""
    e, out = known_entry(game, gd), []
    calls = e.get('cheat_calls') or []
    test_call = any(c.get('fn') == '0x80001810' for c in calls)
    mt = e.get('movie_test')
    if isinstance(mt, dict) and mt.get('play') and test_call:
        out.append(entry('movie_player', mt['play'], 'knowngames', mt.get('why', ''), 'proven'))
        out.append(entry('movie_test', mt['play'], 'knowngames', mt.get('why', ''), 'proven', mt))
    st = e.get('sound_test')
    if isinstance(st, dict) and st.get('play') and test_call:
        out.append(entry('song_player', st['play'], 'knowngames', st.get('why', ''), 'proven'))
        if st.get('stop'):
            out.append(entry('song_stop', st['stop'], 'knowngames', st.get('why', ''), 'proven'))
        out.append(entry('sound_test', st['play'], 'knowngames', st.get('why', ''), 'proven', st))
    for c in calls:
        if c.get('fn') and c.get('fn') != '0x80001810':
            out.append(entry('cheat_function', c['fn'], 'knowngames', c.get('why', ''), 'proven'))
    return out


def from_learned(game, gd):
    ""
    lj, out = _json(os.path.join(gd, 'learned_calls.json'), {}) or {}, []
    mt = lj.get('movie_test')
    if isinstance(mt, dict) and mt.get('play') and any(c.get('fn') == '0x80001810' for c in lj.get('cheat_calls') or []):
        out.append(entry('movie_player', mt['play'], 'learned_calls', lj.get('_why', mt.get('why', '')), 'learned'))
        out.append(entry('movie_test', mt['play'], 'learned_calls', mt.get('why', ''), 'learned', mt))
    return out


def from_movieplayers(game, gd):
    ""
    seen = {}
    try:
        for ln in open(os.path.join(gd, 'movieplayers.txt'), encoding='utf-8', errors='replace'):
            p = ln.rstrip('\n').split('\t')
            if len(p) >= 3 and re.fullmatch(r'[0-9a-fA-F]{8}', p[2]):
                seen.setdefault(p[2].lower(), set()).add(p[0])
    except OSError:
        return []
    return [entry('movie_player', a, 'movieplayers.txt', f'seen opening {len(f)} movie file(s): ' + ', '.join(sorted(f)[:4]), 'seen')
            for a, f in seen.items()]


def from_debugmenus(game, gd):
    ""
    d = (_json(os.path.join(ROOT, 'config', 'debugmenus.json'), {}) or {}).get('games', {})
    import addrnames
    out = []
    for name in addrnames.aliases(game):
        m = d.get(name)
        if not isinstance(m, dict):
            continue
        sure = 'proven' if m.get('confirmed') else 'seen'
        a = re.search(r'\b(8[0-1][0-9a-fA-F]{6})\b', m.get('menu', '') + ' ' + m.get('switch', ''))
        out.append(entry('debug_menu', a.group(1) if a else None, 'debugmenus.json', m.get('menu', '')[:300], sure,
                         {k: m[k] for k in ('codes', 'open') if k in m}))
        if m.get('level_select'):
            out.append(entry('level_select', None, 'debugmenus.json', str(m['level_select'])[:300], sure))
        break
    return out


def from_names(game):
    ""
    import addrnames
    try:
        n = addrnames.load(game)
    except Exception:
        return [], {}
    out, seen = [], set()
    for addr, nm in sorted((n.tab.get('') or {}).items()):
        role = SDK_ROLES.get(nm)
        if role and (role, addr) not in seen:
            seen.add((role, addr))
            out.append(entry(role, f'{addr:08x}', 'names', nm, 'named'))
    return out, dict(n.src)


def from_proofs(game, gd):
    ""

    out = []
    for x in (_json(os.path.join(gd, 'operator_proofs.json'), {}) or {}).get('experiments', []):
        if x.get('result') in ('proven', 'refuted') and x.get('role') in ROLES:
            out.append(entry(x['role'], x.get('addr'), 'experiment', x.get('evidence', ''), x['result']))
    return out


def from_pcport(game, gd):
    ""

    try:
        import oppcport
        d = oppcport.load(game)
    except Exception:
        d = None
    out = []
    for r in (d or {}).get('routines', []):
        main = [w.split(':', 1)[1] for w in r['where'] if w.startswith('main.dol:')]
        where = ', '.join(r['where'][:2])
        out.append(entry('pc_port_change', '0x' + main[0] if len(main) == 1 and not r.get('ambiguous') else None, 'reference',
                         f'{d["port"]} changes {r["name"]} ({where}) in {r["blocks"]} place(s): '
                         + ', '.join(f'{k} {n}' for k, n in r['kinds'].items()), 'named'))
    return out


def from_versions(game, gd):
    ""


    try:
        import opversions
        d = opversions.load(game)
    except Exception:
        d = None
    out = []
    for r in (d or {}).get('routines', []):
        out.append(entry('other_version_change', '0x' + r['here'] if r.get('here') else None, 'reference',
                         f'{d["other"]} changes {r["name"]} for {", ".join(r["features"])} (calls {", ".join(r["uses"][:4])})',
                         'named'))
    return out


def from_widescreen(game, gd):
    ""

    try:
        import opwide
        d = opwide.load(game, gd)
    except Exception:
        d = None
    out = []
    for c in (d or {}).get('constants', []):
        pv = (d.get('proven') or {}).get(c['addr']) or {}
        sure = 'proven' if pv.get('verdict') == 'helps' else 'refuted' if pv.get('verdict') in ('no effect', 'widens twice', 'breaks') else 'guess'
        out.append(entry('aspect_constant', '0x' + c['addr'], 'experiment' if pv else 'scan',
                         f'{c["aspect"]} ({c["type"]}) loaded in {len(c["sites"])} place(s), {c["routines"]} routine(s)'
                         + (' - the 3D camera\'s measured shape' if c.get('camera') else '')
                         + (f'; A/B: {pv.get("verdict")} - {pv.get("why", "")}' if pv else ''), sure))
    return out



READER_FMT = {'j3d': 'J3D', 'hal': 'HAL', 'gma': 'Amusement', 'hvs': 'High Voltage', 'eagl': 'EAGL|Eurocom', 'nfsu': 'bChunk', 'nud': 'Namco NUD', 'hsf': 'Hudson HSF', 'pkm': 'Pikmin MOD', 'ttyd': 'TTYD models', 'sc2': 'Soul Calibur II olnk'}


def from_lookcheck(game, gd):
    ""
    r = _json(os.path.join(gd, 'lookcheck.json'), None)
    if not r or not r.get('checked'):
        return []
    k = ', '.join(f'{n} {f}' for f, n in sorted((r.get('kinds') or {}).items()))
    return [entry('model_look', None, 'drawn', f"{r['checked']} of {r.get('models', '?')} models looked at from six sides ({r.get('when', '')}): "
                  + (f"{r['flagged']} flagged ({k})" if r.get('flagged') else 'none flagged')
                  + (f", {r['known']} judged normal" if r.get('known') else ''), 'proven' if not r.get('flagged') else 'seen',
                  {k2: r.get(k2) for k2 in ('checked', 'models', 'flagged', 'known', 'kinds', 'flags')})]


def from_dolphin(game, gd):
    ""
    r = _json(os.path.join(gd, 'dolphincheck.json'), None)
    if not r or not r.get('frames'):
        return []
    dif = r.get('differ') or {}
    return [entry('drawn_like_dolphin', None, 'drawn', f"{r['same']} of {r['frames']} kept frames drawn as Dolphin draws them ({r.get('when', '')})"
                  + ('; differ: ' + ', '.join(f"{n} {(x.get('share') or 0):.1%}" + (f" ({x['verdict']})" if x.get('verdict') else '')
                                            for n, x in dif.items()) if dif else ''),
                  'proven' if not dif else 'seen', {'frames': r['frames'], 'same': r['same'], 'differ': dif})]


def from_blackbox(game, gd):
    ""

    r = _json(os.path.join(gd, 'blackbox.json'), None)
    if not r or not r.get('streams') or r.get('invalid'):
        return []
    ver = (_json(os.path.join(ROOT, 'config', 'blackbox_verdicts.json'), {}) or {}).get(game, {})
    dif = {k: (ver.get(k) or {}).get('verdict', 'open') for k in r.get('differ', [])}
    ev = (f"{r.get('fields_compared', 0)} fields, same input on both ({'buttons' if r.get('pad') else 'no buttons'}"
          f"{', a memory card' if r.get('card') else ''}): the same: {', '.join(r.get('same', [])) or '-'}; only timing: "
          f"{', '.join(r.get('timing', [])) or '-'}; differ: {', '.join(f'{k} ({v})' for k, v in dif.items()) or '-'}")
    hist = ((_json(os.path.join(ROOT, 'config', 'blackbox_history.json'), {}) or {}).get(game) or [{}])[-1]
    new = hist.get('new') or []
    if new:
        ev += f"; NEW since the run before: {', '.join(new)}"
    if r.get('inputs'):
        ev += f"; inputs: {r['inputs']}"
    w = _json(os.path.join(gd, 'blackbox', 'why.json'), None)
    if w and w.get('top'):
        ev += (f"; why ({w.get('first_difference')}): " + ', '.join(f"{t['addr']} {t.get('name') or ''}".strip() for t in w['top'][:3]))
    out = [entry('hardware_like_dolphin', None, 'recorded', ev, 'proven' if not dif else 'seen',
                 {'same': r.get('same', []), 'timing': r.get('timing', []), 'differ': dif, 'fields': r.get('fields_compared'),
                  'new': new, 'why': (w or {}).get('top', [])[:5]})]
    if r.get('sound_engine'):
        out.append(entry('sound_engine', None, 'recorded', r['sound_engine'], 'proven', {'engine': r['sound_engine']}))
    out += from_blackbox_more(game, gd, r)
    return out


def from_blackbox_more(game, gd, r):
    ""


    import blackbox as BB
    bd, out = os.path.join(gd, 'blackbox'), []
    fr = r.get('framerate') or {}
    if fr.get('windows'):
        out.append(entry('frame_rate', None, 'recorded', f"Sentinel {fr['sentinel']} pictures a second, Dolphin {fr['dolphin']}; "
                         f"slower in {fr.get('slower_windows', 0)} of {fr['windows']} stretches", 'proven' if fr.get('slower_windows', 0) < 2 else 'seen', fr))
    if r.get('stop'):
        x = r['stop']
        out.append(entry('crash_or_hang', None, 'recorded', f"{x['side']} stopped at field {x['field']}: {x['how']}", 'seen', x))
    snd = _json(os.path.join(bd, 'sound.json'), None)
    if snd:
        out.append(entry('sound_like_dolphin', None, 'recorded', f"loudness alike {snd['loudness_alike']}, {snd['gap_seconds']} s silent-vs-loud, "
                         f"clicks a minute {snd['clicks_per_min'][0]} / {snd['clicks_per_min'][1]}, brightness {snd['brightness_ratio']}",
                         'proven' if snd['gap_seconds'] < 1 and snd['loudness_alike'] > 0.9 else 'seen', snd))
    pic = _json(os.path.join(bd, 'pictures.json'), None)
    if pic and pic.get('frames'):
        out.append(entry('drawn_through_run', None, 'drawn', f"{len(pic['frames'])} frames drawn by both; over 2 % different: "
                         f"{len(pic.get('leads', []))}", 'proven' if not pic.get('leads') else 'seen', pic))
    ch = (r.get('streams') or {}).get('dsp?')
    if ch:
        out.append(entry('chip_like_dolphin', None, 'recorded', f"the sound chip's answers: {ch.get('verdict')} "
                         f"({ch.get('sentinel')} / {ch.get('dolphin')} changes)", 'proven' if ch.get('verdict') in ('same', 'reordered', 'timing') else 'seen', ch))
    facts = (_json(BB.FACTS, {}) or {}).get(game) or {}
    for fn, x in (facts.get('routines') or {}).items():
        out.append(entry('routine_checked', fn[2:], 'two-way', f"{fn} {x.get('name') or ''}: {x['verdict']}".replace('  ', ' '),
                         'proven' if x['verdict'] == 'match' else 'seen', x))
    for a, x in (facts.get('random_state') or {}).items():
        out.append(entry('random_state', a, 'code + record', f"random number state ({x['values_seen']} values seen in a run)",
                         'proven' if x.get('proven') else 'seen', x))
    for t in (facts.get('state_variables') or [])[:5]:
        out.append(entry('state_variable', t['addr'], 'why', f"differed from Dolphin one field before the first real difference"
                         + (f" ({t['name']})" if t.get('name') else ''), 'seen', t))
    if facts.get('disc_moved'):
        out.append(entry('disc_layout', None, 'recorded', 'Dolphin keeps this disc\'s files at other places (compared by data)', 'proven', {}))
    for k in r.get('differ', []):
        v, why_ = BB.auto_verdict(game, k, (r.get('streams') or {}).get(k))
        if v == 'probably harmless':
            out.append(entry('blackbox_pattern', None, 'pattern', f"{k}: {why_}"[:300], 'seen', {'channel': k}))
    return out


def from_models(game, gd):
    ""

    r = (_json(os.path.join(gd, 'discovery.json'), {}) or {}).get('models') or {}
    out = []
    for f, (n, _mb) in (r.get('formats') or {}).items():
        rd = r.get('status') == 'found' and (any(x in f for x in READER_FMT[r['reader']].split('|')) if r.get('reader') in READER_FMT else True)
        out.append(entry('model_format', None, 'disc', f'{f}: {n} model(s)' + (f' - read by Sentinel ({r.get("reader")})' if rd else
                         ' - no reader yet'), 'proven' if rd else 'seen', {'format': f, 'models': n, 'reader': r.get('reader', '')}))
    if r.get('status') == 'found' and r.get('reader'):
        import readercheck
        c = readercheck.checklist(r['reader'])
        if c:
            miss = [f for f, ok in c.items() if not ok]
            out.append(entry('reader_checklist', None, 'tools', f"the {r['reader']} reader passes on {len(c) - len(miss)} of {len(c)} "
                             f"features" + (f" - not yet: {', '.join(miss)}" if miss else ''), 'proven',
                             {'reader': r['reader'], 'features': c, 'missing': miss}))
    if (r.get('formats') or {}) and not r.get('reader'):
        out.append(entry('model_format', None, 'method', "no reader yet - the first step is the format probe: tools/formatprobe.py probe "
                         f"<disc files> --game {game} (archives, compressions, sections, draw lists), then the reader brief: "
                         f"tools/sentinel_operator.py brief {game} (the nearest readers, the toolkit, the lessons - 02 #835), then notes 15",
                         'seen', {'tool': 'formatprobe', 'brief': f'sentinel_operator.py brief {game}', 'notes': '15'}))
    fp = _json(os.path.join(gd, 'formatprobe.json'), {}) or {}
    for b in (fp.get('best') or [])[:3]:
        d = b.get('descriptors') or {}
        out.append(entry('model_format', None, 'probe', f"{b['file']}: {b['draw_lists']} GameCube draw lists, corners of "
                         f"{'/'.join(list(b.get('corner_sizes') or {})[:2])} bytes" + (f", offsets counted from each '{d['base_is_tag']}' block" if d.get('base_is_tag') else '')
                         + (f", positions {d['positions']['as']}" if d.get('positions') else '') + (f"; tags {', '.join(list(b.get('tags') or {})[:4])}" if b.get('tags') else ''),
                         'seen', {'file': b['file'], 'corner_sizes': b.get('corner_sizes'), 'descriptors': d, 'tags': b.get('tags')}))
    return out


def from_moves_sfx(game, gd):
    ""

    st = _json(os.path.join(gd, 'discovery.json'), {}) or {}
    out = []
    for kind, role, what in (('moves', 'move_format', 'animation'), ('sfx', 'sound_effect_format', 'recording')):
        r = st.get(kind) or {}
        for f, (n, _mb) in (r.get('formats') or {}).items():
            rd = r.get('status') == 'found' and bool(r.get('reader')) and (f.startswith('HAL') if r.get('reader', '').startswith('hal') else True)
            unit = what if kind == 'moves' and f.startswith('HAL') else 'file'
            out.append(entry(role, None, 'disc', f'{f}: {n} {unit}(s)' + (f' - read by Sentinel ({r.get("reader")})' if rd else ' - no reader yet'),
                             'proven' if rd else 'seen', {'format': f, 'count': n, 'reader': r.get('reader', '') if rd else ''}))
    return out


def from_assembly(game, gd):
    ""


    try:
        files = (_json(os.path.join(gd, 'launch.json'), {}) or {}).get('args', [None, None, None])[2]
    except (IndexError, AttributeError):
        files = None
    if not files or not os.path.isdir(files):
        return []
    out = []
    import discmodel, j3dmodel
    if any(f.lower().endswith('.pak') for f in os.listdir(files)) and discmodel.suits(files):
        B = discmodel.suit_bones(files)
        for point, part in (('GUN_LCTR', 'arm cannon'), ('VISOR_LCTR', 'visor')):
            if B.get(point):
                out.append(entry('attach_point', None, 'disc', f"{point} of Samus's inventory skeleton: where her {part} goes on every "
                                 f'suit (checked drawn)', 'proven', {'models': 'SUIT_*', 'point': point, 'part': part, 'at': [round(v, 3) for v in B[point]],
                                                                     'source': 'CINF bone names'}))
    if any(f.upper() == 'MEDIA' for f in os.listdir(files)):
        import hunterjam
        A = [m for m in hunterjam.models(files) if m[2].endswith('/' + hunterjam.ACTOR)]
        if A:
            out.append(entry('attach_point', None, 'disc', f"{len(A)} characters put together from the game's own scene files (.ASN "
                             "JointedModelActor: the meshes sharing one skeleton); bones count from 1, a vertex's weight goes to its "
                             "first bone, rotations stored inverted (x y z w) - checked: the rest pose cancels every bone's drawing "
                             "transform, the skin holds together when animated", 'proven',
                             {'models': 'hvs_ whole', 'characters': len(A), 'source': 'ASN + AKC'}))
            n_anim = 0
            for i, _rel, _p in A[:12]:
                try:
                    n_anim += len(hunterjam.moves(files, i))
                except (OSError, ValueError):
                    pass
            out.append(entry('move_format', None, 'disc', f"Hunter's .AKA animations (text: rotation keys decimal or 16-bit, "
                             f"positions, named cues on frames) - read by Sentinel ({n_anim} in the first 12 characters)", 'proven',
                             {'format': 'HVS AKA', 'reader': 'hvs', 'sample': n_anim}))
            out.append(entry('sound_link', None, 'disc', "each animation's named cues on their frames (sounds such as 'bzdie1', effects "
                             "such as 'dust') - not yet matched to the sound / effect files (the X5 detectors)", 'seen',
                             {'source': 'AKA NoteKey'}))
    if os.path.exists(j3dmodel.dol_path(files)) and any(n.startswith('kart/') for _i, _a, n in j3dmodel.models(files, karts=False)):
        T = j3dmodel.kart_tires(files)
        if T:
            out.append(entry('attach_point', f'{j3dmodel.KART_TABLE[files]:08x}' if files in j3dmodel.KART_TABLE else None, 'program', f"the karts' wheel table in main.dol: {len(T)} karts x 4 "
                             "wheels (radius, side, front / back, the rear wheels' size); found by its shape, checked drawn on every kart",
                             'proven', {'models': 'j3d_kart_*', 'karts': len(T), 'source': 'a 21-pointer list of 4 x 13-float tables'}))
    return out


def from_twins(game, gd):
    ""


    try:
        import opsig
        d = opsig.load(game, gd)
    except Exception:
        d = None
    out = []
    for role, L in ((d or {}).get('roles') or {}).items():
        for c in L:
            f = c.get('from') or ['?', '?', '?']
            ev = (f'the same code as {f[0]}\'s {role.replace("_", " ")} {f[1]} ({f[2]})' if c.get('how') == 'twin' else
                  f'reaches {c.get("matched", "?")} of the library routines {f[0]}\'s {role.replace("_", " ")} {f[1]} ({f[2]}) reaches')
            out.append(entry(role, c['addr'], 'twins', ev, 'guess', {'score': c.get('score'), 'how': c.get('how')}))
    return out


def from_snapshots(game, gd):
    ""

    out = []
    for mj in sorted(glob.glob(os.path.join(gd, 'models', 'frame_*', 'model.json'))):
        v = (_json(mj, {}) or {}).get('view')
        if not v:
            continue
        for c in v.get('cameras', [])[:3]:
            out.append(entry('view_3d', None, 'snapshot', f'aspect {c["aspect"]} ({"16:9" if abs(c["aspect"] - 16 / 9) < 0.02 else "4:3" if abs(c["aspect"] - 4 / 3) < 0.02 else "other"}), '
                             f'field of view {c["fov_deg"]} deg, {c["draws"]} of the {v["draws_3d"]} 3D draws ({v["draws_2d"]} 2D) in '
                             f'{os.path.basename(os.path.dirname(mj))}', 'seen', {'aspect': c['aspect'], 'fov_deg': c['fov_deg'], 'draws': c['draws'],
                                                                                    'frame': os.path.basename(os.path.dirname(mj))}))
    return out


def from_drawcheck(game, gd):
    ""


    out = []
    cands = [os.path.join(gd, 'drawcheck.json')] + [os.path.join(ROOT, 'config', 'drawcheck', n + '.json') for n in (game, os.path.basename(gd.rstrip('/\\')))]
    d = next((_json(p, {}) for p in cands if os.path.isfile(p)), {}) or {}
    for fr, x in sorted((d.get('frames') or {}).items()):
        n, same, diff = x.get('tex_on_disc', 0), x.get('tex_same', 0), x.get('tex_differ') or []
        if not n:
            continue
        out.append(entry('drawing_check', None, 'drawcheck', f'{fr}: {same} of the {n} pictures a disc model has drawn the same'
                         + (f'; {len(diff)} drawn differently ({", ".join(d[:8] for d in diff[:3])})' if diff else ''),
                         'proven' if not diff else 'seen', {'frame': fr, 'pictures': n, 'same': same, 'differ': diff,
                                                            'verdicts': x.get('verdicts', {}), 'at': x.get('at', '')}))
    return out


def from_chain(game, gd):
    ""

    out = []
    names = (game, os.path.basename(os.path.normpath(gd)))
    d = next((_json(p, {}) for p in [os.path.join(ROOT, 'config', 'chain', n + '.json') for n in names] if os.path.isfile(p)), {}) or {}
    for fr, x in sorted((d.get('frames') or {}).items()):
        for c in x.get('cases') or []:
            out.append(entry('chain_case', None, 'chaincheck', f'{fr}: [{c.get("kind")}] {c.get("what")} - {c.get("evidence")}', 'seen',
                             {'frame': fr, 'kind': c.get('kind'), 'step': c.get('step'), 'where': c.get('where'), 'at': x.get('at', '')}))
    return out


from_chain.ROLES = ('chain_case',)


SPARRING_CFG = None


def _sparring_cfg():
    return SPARRING_CFG or os.path.join(ROOT, 'config')


def from_sparring(game, gd, top=5):
    ""

    try:
        import sparring
        p = sparring.plan(_sparring_cfg())
    except Exception:
        return []
    names = {game, os.path.basename(os.path.normpath(gd))}
    mine = [r for r in p['features'] if names & set(r['games']) and not r['covered']][:top]
    return [entry('sparring_todo', None, 'sparring', f'{r["feature"]} (score {r["score"]}: {len(r["games"])} game(s), '
                  f'{r["n_differences"]} difference(s), {r["n_bugs"]} past bug(s))'
                  + (f' - planned test {r["test"]["test"]}' if r.get('test') else ''), 'seen',
                  {'feature': r['feature'], 'score': r['score'], 'rank': i + 1}) for i, r in enumerate(mine)] + from_breaks(game, gd)


def from_breaks(game, gd):
    ""


    try:
        import sparringbreaks
        import sparring
        T = sparring.tests(_sparring_cfg())
        names = {game, os.path.basename(os.path.normpath(gd))}
        out = []
        for f, bs in sorted(sparringbreaks.by_feature().items()):
            mine = [b for b in bs if b['game'] in names]
            if not mine or (T.get(f) or {}).get('status') in ('written', 'passing'):
                continue
            out.append(entry('sparring_break', None, 'sparring', f'{f}: broke here {len(mine)} time(s) - {mine[0]["source"]}: '
                             f'{mine[0]["text"][:120]}' + (f' - proposed test: {T[f]["what"][:100]}' if f in T else ''), 'seen',
                             {'feature': f, 'n': len(mine)}))
        return out
    except Exception:
        return []


from_sparring.ROLES = ('sparring_todo', 'sparring_break')
from_assembly.ROLES = ('attach_point', 'move_format', 'sound_link')
def from_gamedraw(game, gd):
    ""

    s = _json(os.path.join(gd, 'gamedraw', 'summary.json'), None) or \
        _json(os.path.join(ROOT, 'config', 'gamedraw', os.path.basename(os.path.normpath(gd)) + '.summary.json'), None)
    if not s:
        return []
    out = []
    for k, v in (s.get('kinds') or {}).items():
        dol = v.get('dolphin') or {}
        ev = (f"{k}: the game drew {v.get('drawn', 0)}, {v.get('same', 0)} the way the reader has them"
              + (f"; {v['no_shared_picture']} share no picture with a reader model" if v.get('no_shared_picture') else '')
              + (f"; {v['no_frame']} gave no frame" if v.get('no_frame') else '')
              + (f"; differ: " + ', '.join(f"{d.get('name') or d['key']} ({d.get('verdict')})" for d in v.get('differ', [])[:5]) if v.get('differ') else ''))
        out.append(entry('drawn_by_game', None, 'gamedraw', ev, 'proven' if v.get('same') else 'seen', dict(v, kind=k)))
        if dol.get('frames'):
            w = dol.get('worst') or [None, None]
            out.append(entry('drawn_like_dolphin', None, 'gamedraw', f"{k}: {dol['frames']} of the game's own frames drawn by Dolphin "
                             f"and Sentinel: median {dol['median']:.2%} of the picture differs, worst {w[1]} {(w[0] or 0):.1%}",
                             'proven' if (dol.get('median') or 0) < 0.01 else 'seen', dict(dol, kind=k)))
    for key, m in (s.get('moves') or {}).items():
        if m.get('best') and m.get('proven'):
            e, mv, f = m['best'][0]
            out.append(entry('move_proven', None, 'gamedraw', f"{m['model']} {mv} frame {f}: the reader's pose explains the drawn "
                             f"fighter to {e:.1%} of its size (rest pose {m.get('rest_pose', 0):.1%}; {m.get('pairs')} corners)",
                             'proven', {'model': m['model'], 'move': mv, 'frame': f, 'residual': e, 'frame_file': key.split('|')[0]}))
    snd = s.get('sound') or {}
    if snd.get('sentinel') or snd.get('dolphin'):
        rd = snd.get('reader') or []
        ev = (f"{snd.get('fighter')} {snd.get('move')}: {(snd.get('sentinel') or {}).get('voices', '-')} sound chip voices in Sentinel, "
              f"{(snd.get('dolphin') or {}).get('voices', '-')} in Dolphin, {'the same' if snd.get('voices_same') else 'NOT the same'}"
              + (f"; isolated sound against Dolphin's: waveform {snd['against_dolphin']['waveform']}, loudness run "
                 f"{snd['against_dolphin']['envelope']}" if snd.get('against_dolphin') else '')
              + ''.join(f"; the reader's {x['recording']} found in it (Dolphin {x.get('dolphin')}, Sentinel {x.get('sentinel')})" for x in rd))
        out.append(entry('sound_link', None, 'gamedraw', ev, 'proven' if snd.get('voices_same') else 'seen',
                         {k: snd.get(k) for k in ('fighter', 'move', 'voices_same', 'against_dolphin', 'reader', 'fields')}))
    mu = s.get('music')
    if mu:
        out.append(entry('sound_like_dolphin', None, 'gamedraw', f"the stage music in a match: waveform {mu.get('waveform')}, loudness "
                         f"run {mu.get('envelope')}, level {mu.get('level')}, bass share {mu.get('bass_share')} (Sentinel, Dolphin)",
                         'seen', mu))
    for k, why in (s.get('recipe') or {}).items():
        if why:
            out.append(entry('game_draw_recipe', None, 'gamedraw', f'{k}: {why}', 'proven', {'part': k}))
    return out


def from_grown(game, gd):
    ""

    import oplearn
    return oplearn.grown_entries(game)


def all_roles():
    ""
    out = dict(ROLES)
    try:
        import oplearn
        for n, r in oplearn.kept_roles().items():
            out.setdefault(n, (r.get('what') or n) + ' (grown by the Operator: tools/oplearn.py)')
    except Exception:
        pass
    return out


def from_runtime_code(game, gd):
    ""



    out = []
    try:
        import rel
        caps = rel.captured(gd)
    except Exception:
        caps = []
    for c in caps:
        done = os.path.join(gd, 'src', c['tag'], os.path.basename(c['path']))
        ahead = os.path.exists(done) and os.path.getsize(done) == os.path.getsize(c['path'])
        out.append(entry('own_module', None, 'captured', f'module id {c["id"]} ({c["code"] >> 10} KB of code) made by the game itself: '
                         + ('saved and translated ahead of time' if ahead else 'saved - the next Update translates it (until then it runs as run-time code)'),
                         'proven' if ahead else 'learned', {'id': c['id'], 'code': c['code'], 'translated': ahead}))
    have = {c['id'] for c in caps}
    try:
        log = open(os.path.join(gd, 'scanrun_log.txt'), encoding='utf-8', errors='replace').read()
    except OSError:
        log = ''
    for m in re.finditer(r'REL id (\d+) \(not on the disc as a file - made by the game\)', log):
        if int(m.group(1)) not in have:
            have.add(int(m.group(1)))
            out.append(entry('own_module', None, 'test run', f'module id {m.group(1)} made by the game itself and linked at run time: its code runs as '
                             'run-time code - a session on an engine with the capture (02 #951) saves it for the next Update', 'seen',
                             {'id': int(m.group(1)), 'translated': False}))
    try:
        txt = open(os.path.join(gd, 'scanrun.txt'), encoding='utf-8', errors='replace').read()
    except OSError:
        txt = ''
    m = re.search(r'code made while it runs: (\d+) routine\(s\) without a translation \((\d+) instructions interpreted\)(?:.*?: (\d+) regions)?', txt)
    if m and int(m.group(1)):
        n, ins, reg = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
        out.append(entry('run_time_code', None, 'test run', f'{n} routine(s) ran without a translation in the 60 s test run ({ins} instructions '
                         f'interpreted, {reg} region(s) translated while playing)' + (' - it makes a module itself: see own_module' if have else ''),
                         'seen', {'routines': n, 'instructions': ins, 'regions': reg}))
    return out


from_runtime_code.ROLES = ['own_module', 'run_time_code']


SOURCES = [from_runtime_code, from_knowngames, from_learned, from_movieplayers, from_debugmenus, from_proofs, from_pcport, from_versions, from_widescreen, from_models, from_lookcheck, from_dolphin, from_blackbox, from_moves_sfx, from_snapshots, from_twins, from_assembly, from_drawcheck, from_chain, from_sparring, from_gamedraw, from_grown]


def checks(game, gd):
    ""

    out = {}
    try:
        import ghidraswitch
        r = ghidraswitch.load(game, gd)
    except Exception:
        r = None
    if r:
        out['ghidra_switches'] = {'agree': r.get('agree', 0), 'differ': len(r.get('differ', [])), 'ghidra_only': len(r.get('ghidra_only', [])),
                                  'ours_only': len(r.get('ours_only', [])), 'when': r.get('when', ''),
                                  'differ_at': [d['bctr'] for d in r.get('differ', []) if d.get('kind', 'conflict') != 'superset'][:20],
                                  'conflict': sum(1 for d in r.get('differ', []) if d.get('kind', 'conflict') == 'conflict')}
    return out


def collect(game, write=True, gd=None, role=None):
    ""



    gd = gd or gdir(game)
    ents = []
    for f in SOURCES:
        if role and getattr(f, 'ROLES', None) is not None and role not in f.ROLES:
            continue
        try:
            ents += f(game, gd)
        except Exception as ex:
            say(f'{game}: source {f.__name__} could not be read ({ex})')
    sdk, counts = from_names(game)
    ents += sdk
    no = {(e['role'], e['addr']) for e in ents if e['sure'] == 'refuted'}
    ents = [e for e in ents if e['sure'] in ('proven', 'learned', 'refuted') or (e['role'], e['addr']) not in no]
    ents.sort(key=lambda e: (e['role'], SURE.index(e['sure']), e['addr'] or ''))
    lib = {'game': game, 'disc': disc_id(game, gd), 'when': time.strftime('%Y-%m-%d %H:%M'), 'names': counts, 'entries': ents,
           'checks': checks(game, gd)}
    if write and os.path.isdir(gd):
        json.dump(lib, open(os.path.join(gd, 'operator.json'), 'w', encoding='utf-8'), indent=1)
    return lib


def lookup(game, role, gd=None):
    ""

    best = [e for e in collect(game, write=False, gd=gd, role=role)['entries'] if e['role'] == role and e['sure'] != 'refuted']
    return best[0] if best else None


def spec(game, role, gd=None):
    ""

    e = lookup(game, role, gd)
    return e.get('data') if e else None


def games_here():
    return sorted(g for g in os.listdir(GAMES) if os.path.exists(os.path.join(GAMES, g, 'launch.json'))) if os.path.isdir(GAMES) else []


def build_index(libs):
    idx = {'when': time.strftime('%Y-%m-%d %H:%M'), 'games': len(libs), 'roles': {},
           'checks': {lib['game']: lib['checks'] for lib in libs if lib.get('checks')}}
    for lib in libs:
        for e in lib['entries']:
            idx['roles'].setdefault(e['role'], []).append({'game': lib['game'], 'addr': e['addr'], 'sure': e['sure'], 'how': e['how']})
    os.makedirs(os.path.dirname(INDEX), exist_ok=True)
    json.dump(idx, open(INDEX, 'w', encoding='utf-8'), indent=1)
    return idx


def cases(words=()):
    ""
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'config', '*.bugs.json'))):
        game = os.path.basename(p)[:-len('.bugs.json')]
        for b in (_json(p, {}) or {}).get('bugs', []):
            c = {'game': game, 'id': b.get('id', ''), 'symptom': b.get('symptom', ''), 'cause': b.get('cause', ''),
                 'classes': b.get('classes', []), 'commits': b.get('commits', []), 'found_by': b.get('found_by', ''),
                 'notes': b.get('notes', '')}
            text = ' '.join(str(v) for v in c.values()).lower()
            if all(w.lower() in text for w in words):
                out.append(c)
    return out


STOP = set('the a an of to in on and or is was it its at for by with from as be not no this that then than when which '
           'game games after before into out up so if all one two'.split())


def _words(s):
    return {w for w in re.findall(r'[a-z][a-z0-9_]{2,}', s.lower()) if w not in STOP}


def similar(text, top=8):
    ""

    cs = cases()
    if not cs:
        return []
    docs = [_words(' '.join([c['symptom'], c['cause'], ' '.join(c['classes']), c['found_by']])) for c in cs]
    df = {}
    for d in docs:
        for w in d:
            df[w] = df.get(w, 0) + 1
    import math
    q = _words(text)
    out = []
    for c, d in zip(cs, docs):
        s = sum(math.log(1 + len(cs) / df[w]) for w in q & d)
        if s > 0:
            out.append((s, c))
    out.sort(key=lambda x: -x[0])
    return out[:top]





def _traits_of_probe(fp):
    ""
    tr = {'compression': set(), 'geometry': set(), 'toc': set(), 'container': set()}
    for r in (fp.get('archives') or []):
        tr['container'].add('archive')
        tr['compression'] |= set((r.get('archive') or {}).get('compression', {}).values())
    for r in (fp.get('best') or []):
        if r.get('packed'):
            tr['compression'].add(r['packed'])
        if r.get('draw_lists'):
            tr['geometry'].add('gx_draw_lists')
        if r.get('sections'):
            tr['toc'].add('sections')
            if not r.get('draw_lists'):
                tr['geometry'].add('index_pool')
        if r.get('descriptors'):
            tr['toc'].add('descriptors')
        for tg in list(r.get('tags') or {})[:6]:
            tr['toc'].add('tag:' + tg)
    return tr


def families_of(disc_kind, led):
    ""

    names = ' '.join((disc_kind or {}).get('formats', {}) or {})
    return [f for f, v in (led.get('families') or {}).items() if any(m.lower() in names.lower() for m in v.get('match', []))]


def nearest_readers(tr, led, kind='models', top=3, fams=()):
    ""
    out = []
    for r in led.get('readers', []):
        if r.get('kind') != kind:
            continue
        rt, why, s = r.get('traits', {}), [], 0
        c = tr['compression'] & {x for x in rt.get('compression', [])}
        if c:
            s += 3; why.append('compression ' + '/'.join(sorted(c)))
        if rt.get('geometry') in tr['geometry']:
            s += 3; why.append(rt['geometry'].replace('_', ' '))
        if 'archive' in tr['container'] and 'archive' in rt.get('container', ''):
            s += 2; why.append('an archive of entries')
        if 'sections' in tr['toc'] and 'section' in rt.get('toc', ''):
            s += 2; why.append('a table of sections')
        if 'descriptors' in tr['toc'] and 'descriptor' in rt.get('toc', ''):
            s += 2; why.append('(offset, size) descriptors')
        fam = [f for f in fams if r['reader'] in (led.get('families') or {}).get(f, {}).get('readers', [])]
        if fam:
            s += 5; why.append('the same format family (' + ', '.join(fam) + ')')
        if s:
            out.append((s, r, why))
    return sorted(out, key=lambda x: -x[0])[:top]


def predict(fp, near, led, fams=()):
    ""


    import collections
    P = []
    best = fp.get('best') or []
    arcs = fp.get('archives') or []

    import readerkit

    def add(part, guess, sure, frm, check):


        r, n = readerkit.part_record(part, led)
        if n >= 3 and r / n < 0.5:
            sure = {'high': 'medium', 'medium': 'low'}.get(sure, sure)
        p = {'part': part, 'guess': guess, 'sure': sure, 'from': frm, 'check': check, 'record': f'{r} of {n} right before' if n else 'not scored yet'}
        p['id'] = readerkit.pid(p)
        P.append(p)
    if arcs:
        comp = collections.Counter(v for r in arcs for v in (r['archive'].get('compression') or {}).values())
        add('container', f"an archive: u32 count + offsets, each entry (u32 size, u32 kind); kind -> compression {dict(comp) or 'unknown'}",
            'high' if comp else 'medium', 'the probe', 'python3 tools/readerkit.py archive <file>')
    else:
        packed = {r.get('packed') for r in best if r.get('packed')}
        add('container', f"whole files{' packed with ' + '/'.join(sorted(packed)) if packed else ', not packed as a whole'}"
            + ('' if packed else ' (or a compression the toolkit does not know yet: try readerkit.py unpack on a big file)'),
            'medium', 'the probe', 'python3 tools/readerkit.py unpack <file>')
    end = collections.Counter(r.get('endian') for r in best if r.get('endian'))
    for r in best:
        if r.get('blocks'):
            end[r['blocks']['endian']] += 10
    if end:
        e, n = end.most_common(1)[0]
        add('byte order', f'{e}-endian data' if e != 'unclear' else 'byte order unclear - maybe mixed (headers one way, data the other: EAGL, NFSU)',
            'high' if e != 'unclear' and n >= 2 else 'low', 'the probe (u32s inside the file, sane floats)',
            'read a header word both ways: the right order gives offsets inside the file')
    blk = [r for r in best if r.get('blocks')]
    if blk:
        ids = collections.Counter(i for r in blk for i in r['blocks']['ids'])
        add('table of contents', f"numbered blocks ({blk[0]['blocks']['endian']}-endian u32 id, u32 length) chained to the end in "
            f"{len(blk)} file(s); ids {', '.join(i for i, _n in ids.most_common(10))} - one id per kind of record (positions, normals, "
            "uv, pictures, materials, meshes, joints ...); walk them, then read each id's count and records",
            'high' if len(blk) >= 2 else 'medium', 'the probe + pkm', 'readerkit.block_chain(bytes); dump the first words of each id')
    sec = [r for r in best if r.get('sections')]
    if sec:
        r = sec[0]
        add('table of contents', f"magic {r.get('magic')!r}, then {len(r['sections'])} (offset, count) pairs - one per kind of record "
            '(vertices, normals, uv, faces, objects, pictures ...): the counts tell the record sizes (next offset - offset) / count',
            'high', 'the probe + hsf', "readerkit.section_table(bytes); divide each section's span by its count")
    dl = [r for r in best if r.get('draw_lists')]
    if dl and max(r['draw_lists'] for r in dl) >= 10:
        r = max(dl, key=lambda x: x['draw_lists'])
        cs = list(r.get('corner_sizes') or {})
        hint = (r.get('corner_sizes') or {}).get(cs[0], {}).get('could hold', []) if cs else []
        add('geometry', f"GameCube draw lists ({r['draw_lists']} in {r['file']}); corners of {cs[0] if cs else '?'} bytes: "
            + (' or '.join(hint[:2]) if hint else 'unknown attributes') + '; the lists index separate vertex arrays',
            'high' if r['draw_lists'] >= 30 else 'medium', 'the probe', f"python3 tools/formatprobe.py dl <file>")
        d = r.get('descriptors') or {}
        if d and not blk:
            add('descriptors', f"each list found from an (offset, size) record counted from {d.get('base')}"
                + (f" (each '{d['base_is_tag']}' block)" if d.get('base_is_tag') else '') + (f"; positions {d['positions']['as']}" if d.get('positions') else ''),
                'medium', 'the probe', 'the record around the first pair (formatprobe report: descriptors.first)')
        if cs and int(cs[0]) in (6, 9, 7):
            add('skinning', 'a matrix index byte first in each corner: a skinned model (bones)', 'low', 'rl (02 #804)', 'corners whose first byte steps by 3: matrix slots')
    elif sec:
        add('geometry', 'no GameCube draw lists: faces are records of indices into separate position / normal / uv pools (as Mario Party 4)',
            'medium', 'hsf', 'readerkit.index_faces(bytes, at, record size, count, pool sizes, index offsets)')
    for s, r, why in near[:2]:
        rt = r.get('traits', {})
        if rt.get('placement') and len(why) >= 2:
            add('placement', f"like {r['reader']}: {rt['placement']}", 'low', r['reader'], 'place one part; compare with a frame capture / the game')
        add('pictures', 'GameCube texture formats (tools/gxtex.py); a format code + width + height + offset in each picture header',
            'medium', 'every reader so far (gxtex)', 'decode one picture with gxtex at each format the header could name; look at it')
        break
    for f in fams:
        for part, guess in ((led.get('families') or {}).get(f, {}).get('predict') or {}).items():
            P[:] = [x for x in P if x['part'] != part]
            add(part, guess, 'medium', f'the {f} family', 'prove it on one file before building on it')
    tags = collections.Counter(t2 for r in best for t2 in list(r.get('tags') or {})[:4])
    common = [t2 for t2, n in tags.most_common(4) if n >= 2]
    if common and not blk:
        add('blocks', f"four-letter blocks seen in several files: {', '.join(common)} - kinds of data (as J3D's INF1 / VTX1), or names / text "
            "stored byte-reversed (read them backwards too: that also tells the byte order)",
            'low', 'the probe', 'find each tag; read the u32 after it as a size')
    return P


KIND_PREDICT = ('moves', 'sfx', 'movies', 'soundtrack')


def _disc_root(game):
    ""
    try:
        import opprove
        root = opprove.disc_files_dir(game)
    except Exception:
        root = None
    if not root:
        imp = (_json(os.path.join(GAMES, game, 'game.json'), {}) or {}).get('import_dir')
        root = os.path.join(imp, 'files') if imp else None
    return root if root and os.path.isdir(root) else None


def brief(game, kind='models'):
    ""
    import readerkit
    led = readerkit.ledger()
    gd = gdir(game)
    try:
        import discovery
        if discovery.due(game, kind if kind in ('models', 'moves', 'sfx') else 'models'):
            discovery.run(game, kinds=(kind if kind in ('models', 'moves', 'sfx') else 'models',), say=lambda *_a: None)
    except Exception:
        pass
    disc = _json(os.path.join(gd, 'discovery.json'), {}) or {}
    fp = _json(os.path.join(gd, 'formatprobe.json'), {}) or {}
    L = [f'READER BRIEF for {game} ({kind}) - {time.strftime("%Y-%m-%d %H:%M")} - read before writing a line of a new reader (02 #835)', '']
    k = disc.get(kind) or {}
    L.append(f"1. THIS DISC ({kind}): " + (f"{k.get('status')}, reader {k.get('reader') or 'none'}; formats "
             + ', '.join(f'{f} ({v[0]})' for f, v in (k.get('formats') or {}).items()) if k else 'discovery has not looked (run the app\'s discovery, or tools/discovery.py)'))
    if not fp:
        L.append(f'   NO FORMAT PROBE YET - run first: python3 tools/formatprobe.py probe <the disc\'s files> --game {game}')
        L.append('   (it now unpacks zlib / Yaz0 / Yay0 / LZ-ring / slide, follows archive tables, finds tables of sections and draw lists)')
    else:
        for r in (fp.get('archives') or [])[:3]:
            L.append(f"   archive {r['file']}: {r['archive']['entries']} entries, compression by kind {r['archive']['compression'] or 'not found by the toolkit'}")
        for r in (fp.get('best') or [])[:4]:
            L.append(f"   {r['file']}: {r.get('draw_lists', 0)} draw lists" + (f", magic {r['magic']!r}, {len(r['sections'])} sections" if r.get('sections') else '')
                     + (f", unpacked {r['packed']}" if r.get('packed') else '') + (f", tags {', '.join(list(r.get('tags') or {})[:4])}" if r.get('tags') else ''))
    L.append('')
    tr = _traits_of_probe(fp)
    fams = families_of(k, led)
    near = nearest_readers(tr, led, kind, fams=fams)
    if fams:
        L.append('1b. FORMAT FAMILY (from the survey\'s names): ' + ', '.join(fams))
        for f in fams:
            L += ['   - ' + x for x in (led['families'][f].get('notes') or [])]
        L.append('')
    L.append('2. THE NEAREST READERS SENTINEL ALREADY HAS (start from these, copy their structure):')
    for s, r, why in near:
        L.append(f"   {r['reader']} (tools/{r['module']}.py, {', '.join(r.get('games', [])[:2])}): shares {', '.join(why)}")
    if not near:
        L.append('   none share a trait with the probe yet' + (' (no probe)' if not fp else ''))
    L.append('')
    L.append('3. EVERY READER AND WHAT IT CAN DO (textures / skeleton / animations / effects / sounds / levels):')
    for r in led.get('readers', []):
        ab = r.get('abilities', {})
        L.append(f"   {r['kind']:10} {r['reader']:9} {', '.join(r.get('games', [])[:2])[:44]:44} "
                 + ' '.join(f"{n[:5]}:{'yes' if ab.get(n) else '-'}" for n in ('textures', 'skeleton', 'animations', 'effects', 'sounds', 'levels')))
    L.append('   ' + led.get('effects_note', ''))
    L.append('')
    L.append('4. THE TOOLKIT (tools/readerkit.py; textures: tools/gxtex.py; viewer files: tools/capmodel.py):')
    for nm, _fn, src in readerkit.COMPRESSORS:
        L.append(f'   decompressor {nm}: {src}')
    L.append('   archive_table / learn_kinds, section_table, index_faces, trs / mul / apply / chain (parent placement)')
    L.append('   tools/texlearn.py: learns a game\'s texture recipes with the game as the answer sheet (its own GX uploads) - run it')
    L.append('   tools/j3dmat.py + matcheck: exact GameCube materials (TEV stages) for the viewer, checked against the game')
    L.append('   tools/framemotion.py: LEVELS - capture the game\'s own frames, match them to an extracted level, and list what moves by itself (scroll / picture sheet / turn, with speeds) - the answer sheet for a level\'s animations (02 #878)')
    L.append('   when done: python3 tools/readerkit.py done <reader> <module> <game> --lesson ... --hours H, then readerkit.py score')
    L.append('   readercheck.py: the features a reader must pass on (edges, see, colour, layers, skin, hd_keys, assembled, version)')
    L.append('')
    near_strong = [r['reader'] for s2, r, _w in near if s2 >= 5]
    L.append('4b. OUTSIDE TOOLS TO CHECK AGAINST (rule 14: checkers only - never their code, never shipped):')
    mine = [k.get('reader')] if k.get('reader') else [r['reader'] for _s, r, _w in near]
    shown = 0
    allrefs = readerkit.references(led, mine)
    for c in allrefs:
        hit = sorted(set(c.get('checks', [])) & set(mine)) or (['every reader'] if '*' in c.get('checks', []) else [])
        if not hit or (not k.get('reader') and '*' not in c.get('checks', []) and not any(r2 in near_strong for r2 in hit)):
            continue
        shown += 1
        if '*' in c.get('checks', []):
            tag = '  -> THE REFEREE FOR EVERY GAME Sentinel runs'
        elif k.get('reader'):
            tag = f"  -> CHECKS THIS GAME'S READER ({', '.join(hit)})"
        else:
            tag = f"  -> checks the nearest reader ({', '.join(hit)}): its way of checking is the one to copy for this game"
        L.append(f"   {c['tool']}: {c['what']}" + tag)
        L.append(f"        how: {c['how']}" + (f"; Sentinel's games it covers: {', '.join(c['ours'])}" if c.get('ours') else ''))
    if len(allrefs) > shown:
        L.append(f'   ({len(allrefs) - shown} more outside checkers cover other formats: readerkit.references())')
    L.append('')
    L.append('4c. COMPARISONS WITH OUTSIDE CHECKERS SO FAR (what agreed, the kinds of disagreement, the causes found - 02 #838):')
    cl = readerkit.comparison_lines(led, mine)
    L += ['   ' + x for x in cl] or ['   none yet']
    L.append('')
    L.append('5. LESSONS FROM THE READERS BUILT SO FAR (newest first) AND FROM THE OUTSIDE CHECKERS:')
    rel = ({k['reader']} if k.get('reader') else set()) | set(near_strong) | {x for f in fams for x in (led.get('families') or {}).get(f, {}).get('readers', [])}
    if not rel - set(mine) and near:
        rel.add(near[0][1]['reader'])
    allL = readerkit.lessons(led)
    keep = [x for x in allL if x.split(' (')[0] in rel or '(an outside checker)' in x and any(
        x.startswith(c['tool']) and (set(c.get('checks', [])) & rel or '*' in c.get('checks', [])) for c in led.get('references', []))]
    L += ['   - ' + x for x in keep]
    L += ['   - (for every format) ' + x for x in led.get('general_lessons', [])]
    L.append(f'   ({len(allL) - len(keep)} more lessons from readers / checkers of other kinds of format: readerkit.lessons())')
    preds = predict(fp, near, led, fams)
    root = _disc_root(game)
    if root:
        extra = predict_media(media_survey(root)) if kind == 'models' else [predict_kind(kind, root)] if kind in KIND_PREDICT else []
        for p2 in extra:
            r2, n2 = readerkit.part_record(p2['part'], led)
            p2.setdefault('record', f'{r2} of {n2} right before')
            p2.setdefault('id', readerkit.pid(p2))
        preds = preds + extra
    L.append('')
    L.append('PREDICTION - how this format probably works (prove or refute each; then readerkit.py score scores the Operator):')
    for k2, p2 in enumerate(preds, 1):
        L.append(f"   P{k2} [{p2['sure']}; {p2['record']}] {p2['part']}: {p2['guess']}  (id {p2['id']})")
        L.append(f"        from {p2['from']}; check: {p2['check']}")
    if not preds:
        L.append('   nothing to go on yet - run the format probe first')
    try:
        if os.path.isdir(gd):
            json.dump({'game': game, 'kind': kind, 'when': time.strftime('%Y-%m-%d %H:%M'), 'predictions': preds,
                       'nearest': [r['reader'] for _s, r, _w in near]}, open(os.path.join(gd, 'reader_brief.json'), 'w'), indent=1)
            os.makedirs(os.path.join(gd, 'briefs'), exist_ok=True)
            import shutil
            shutil.copy(os.path.join(gd, 'reader_brief.json'), os.path.join(gd, 'briefs', time.strftime('%Y%m%d-%H%M%S') + '.json'))
    except OSError:
        pass
    _rows, verdict = readerkit.trend(led)
    L += ['', '6. ' + verdict,
          f'   When the reader is done: add it to config/reader_ledger.json with "brief": "games/{game}/reader_brief.txt" '
          '(readerledgertest refuses a new reader without one), its abilities, traits, kit parts and lessons.']
    try:
        if os.path.isdir(gd):
            open(os.path.join(gd, 'reader_brief.txt'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    except OSError:
        pass
    return L





def _norm_comp(xs):
    out = set()
    for x in xs:
        x = str(x).lower()
        for k in ('zlib', 'yaz0', 'yay0', 'lz_ring', 'slide', 'edl', 'adpcm', 'jpeg'):
            if k in x:
                out.add('slide' if k == 'slide' else k)
    return out


def score_prediction(preds, probe, actual):
    ""
    tr = actual.get('traits', {})
    got = {}
    pp = {p['part']: p for p in preds}
    arc_pred = bool(probe.get('archives'))
    arc_true = 'archive' in tr.get('container', '').lower() or 'pak' in tr.get('container', '').lower() or \
        'rarc' in tr.get('container', '').lower() or 'bigf' in tr.get('container', '').lower()
    if 'container' in pp:
        cp = _norm_comp([pp['container']['guess']])
        ct = _norm_comp(tr.get('compression', []))
        if arc_pred == arc_true and (cp == ct or (cp & ct)):
            got['container'] = 'right'
        elif arc_pred == arc_true or (cp & ct):
            got['container'] = 'partly'
        else:
            got['container'] = 'wrong'
    if 'byte order' in pp:
        g = pp['byte order']['guess']; e = tr.get('endian', '')
        got['byte order'] = ('partly' if 'unclear' in g else
                             'right' if (g.startswith('big') and e.startswith('big')) or (g.startswith('little') and e.startswith('little')) else
                             'partly' if e.startswith('mixed') else 'wrong')
    if 'geometry' in pp:
        g = pp['geometry']['guess']; tg = tr.get('geometry', '')
        kind_g = 'index_pool' if 'indices into separate' in g else 'gx_draw_lists' if g.startswith('GameCube draw lists') else '?'
        got['geometry'] = 'right' if kind_g == tg else 'wrong'
    elif tr.get('geometry') not in (None, '', 'none'):
        got['geometry'] = 'wrong'
    return got


MEDIA_EXT = {
    'pictures': ('.bti', '.tpl', '.txtr', '.tex', '.nut', '.tpk', '.fsh', '.tga', '.txd', '.gtx', '.tdt', '.txe'),
    'animations': ('.bck', '.bca', '.btk', '.brk', '.anm', '.dca', '.dck', '.anim', '.mot', '.ani', '.ska', '.mtn', '.ican', '.bva'),
    'sounds': ('.ssm', '.aw', '.baa', '.sdir', '.samp', '.pool', '.proj', '.msm', '.dsp', '.sfd', '.snd', '.sab', '.bnk', '.msb', '.sdx', '.hps')}


def media_survey(root):
    ""
    out = {k: {} for k in MEDIA_EXT}
    for _dp, _dn, fn in os.walk(root):
        for f in fn:
            e = os.path.splitext(f)[1].lower()
            for k, exts in MEDIA_EXT.items():
                if e in exts:
                    out[k][e] = out[k].get(e, 0) + 1
    return out


def predict_media(sv):
    ""
    P = []
    what = {'pictures': 'inside the model files (no picture files of their own on the disc)',
            'animations': 'inside the model / archive files, or none (no animation files of their own)',
            'sounds': 'inside archives or a format without a telling extension'}
    for part in ('pictures', 'animations', 'sounds'):
        got = sorted(((e, n) for e, n in sv.get(part, {}).items() if n >= 3), key=lambda kv: -kv[1])
        guess = ('separate files: ' + ', '.join(f'{e} ({n})' for e, n in got[:4])) if got else what[part]
        P.append({'part': part, 'guess': guess, 'exts': [e for e, _n in got], 'sure': 'medium' if got else 'low',
                  'from': 'the disc survey (file kinds)', 'check': f'open one {got[0][0] if got else "model"} file and find the {part}'})
    return P


def score_media(preds, truth):
    ""
    out = {}
    for p in preds:
        T = (truth or {}).get(p['part'])
        if T is None:
            continue
        Tx = {x for x in T if x.startswith('.')}
        if p['exts']:
            hit = Tx & set(p['exts'])
            out[p['part']] = 'right' if hit and p['exts'][0] in Tx else 'partly' if hit else 'wrong'
        else:
            out[p['part']] = 'right' if (not Tx or 'inside' in T) else 'wrong'
    return out


STREAM_EXT = {'movies': ('.thp', '.mth', '.mad', '.h4m', '.sfd', '.bik', '.mpg', '.vp6', '.mov', '.avi', '.pss'),
              'soundtrack': ('.adp', '.dtk', '.ast', '.hps', '.asf', '.str', '.mus', '.afc', '.sad', '.ssd', '.brstm', '.dsp', '.mp3', '.ogg')}
NOT_STREAM = ('.bmd', '.bdl', '.arc', '.szs', '.dat', '.pak', '.rel', '.dol', '.bin', '.tpl', '.bti', '.viv', '.big', '.jam', '.olk')


def stream_survey(root):
    ""
    acc = {}
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            e = os.path.splitext(f)[1].lower()
            try:
                s = os.path.getsize(os.path.join(dp, f))
            except OSError:
                continue
            a = acc.setdefault(e, [0, 0.0]); a[0] += 1; a[1] += s / 1048576
    return {e: [n, round(mb, 1)] for e, (n, mb) in acc.items() if n and mb / n >= 0.5}


def predict_kind(kind, root):
    ""

    if kind in ('movies', 'soundtrack'):
        sv = stream_survey(root)
        known = sorted((e for e in sv if e in STREAM_EXT[kind]), key=lambda e: -sv[e][1])
        other = STREAM_EXT['movies' if kind == 'soundtrack' else 'soundtrack']
        unknown = sorted((e for e in sv if e not in STREAM_EXT['movies'] + STREAM_EXT['soundtrack'] + NOT_STREAM + MEDIA_EXT['sounds']
                          + MEDIA_EXT['pictures'] and e and sv[e][0] >= 3
                          and e not in other), key=lambda e: -sv[e][1])
        ex = known[:3] or unknown[:2]
        return {'part': kind, 'exts': ex, 'sure': 'medium' if known else 'low', 'from': 'the disc survey (big files by kind)',
                'guess': ('in ' + ', '.join(f'{e} ({sv[e][0]} files, {sv[e][1]} MB)' for e in ex)) if ex else 'not found by file kind',
                'check': 'open the biggest file of that kind: a header with a sample rate / frame size'}
    sv = media_survey(root)
    part = 'animations' if kind == 'moves' else 'sounds'
    ex = [e for e, n in sorted(sv[part].items(), key=lambda kv: -kv[1]) if n >= 3]
    if kind == 'moves' and not ex:
        names = [f for _dp, _dn, fn in os.walk(root) for f in fn]
        aj = [f for f in names if os.path.splitext(f)[0].upper().endswith('AJ')]
        if len(aj) >= 3:
            ex = ['AJ.dat']
    return {'part': kind, 'exts': ex, 'sure': 'medium' if ex else 'low', 'from': 'the disc survey (file kinds / names)',
            'guess': ('in ' + ', '.join(ex)) if ex else 'inside the model / archive files', 'check': 'open one: find its curves / samples'}


def score_kind(pred, truth):
    ""
    if not truth:
        return None
    if not pred['exts']:
        return 'wrong'
    return 'right' if pred['exts'][0] == truth[0] else 'partly' if set(pred['exts']) & set(truth) else 'wrong'


def seal(led, reader, game, title=''):
    ""




    import copy
    h = copy.deepcopy(led)
    gone = {reader} | {x['reader'] for x in h.get('readers', []) if reader in x.get('companions', [])}
    h['readers'] = [x for x in h.get('readers', []) if x['reader'] not in gone]
    h['predictions'] = [p for p in h.get('predictions', []) if p.get('reader') not in gone and p.get('game') != game]
    h['comparisons'] = [c for c in h.get('comparisons', []) if c.get('reader') not in gone and c.get('game') != game]
    h.pop('backtest', None)
    names = [w for w in (game, title, reader) if w]
    said = lambda s: any(w.lower() in str(s).lower() for w in names)
    for f in (h.get('families') or {}).values():
        if any(x in gone for x in f.get('readers', [])):
            f['readers'] = [x for x in f['readers'] if x not in gone]
            if f['readers']:
                f['notes'] = [n for n in f.get('notes', []) if not said(n)]
                f['predict'] = {k: v for k, v in (f.get('predict') or {}).items() if not said(v)}
            else:
                f['predict'] = {}
                f['notes'] = [n for n in f.get('notes', []) if 'public knowledge' in n.lower() and not said(n)]
    h['general_lessons'] = [x for x in h.get('general_lessons', []) if not any(x.startswith(g + ':') for g in gone) and not said(x)]
    for r in h.get('references', []):
        r['lessons'] = [x for x in r.get('lessons', []) if not said(x)]
    return h


def backtest(log=print, only=None):
    ""
    import copy
    import formatprobe
    import readerkit
    import opprove
    led = readerkit.ledger()
    alias = {'retro-pak': 'retro'}
    seen, rows = set(), []
    ro = []
    for g in sorted(os.listdir(GAMES)) if os.path.isdir(GAMES) else []:
        gj = _json(os.path.join(GAMES, g, 'game.json'), {}) or {}
        if gj.get('reader_only') and gj.get('import_dir'):
            ro.append(g)
    for g in games_here() + ro:
        try:
            import discovery
            if discovery.due(g, 'models'):
                discovery.run(g, kinds=('models',), say=lambda *_a: None)
        except Exception:
            pass
        r = ((_json(os.path.join(gdir(g), 'discovery.json'), {}) or {}).get('models') or {}).get('reader', '')
        r = alias.get(r, r)
        ent = next((x for x in led.get('readers', []) if x['reader'] == r and x.get('kind') == 'models'), None)
        if not ent or r in seen or (only and r not in only):
            continue
        try:
            root = opprove.disc_files_dir(g)
        except Exception:
            root = None
        if not root and g in ro:
            root = os.path.join((_json(os.path.join(GAMES, g, 'game.json'), {}) or {})['import_dir'], 'files')
        if not root or not os.path.isdir(root):
            continue
        seen.add(r)
        probe = formatprobe.probe(root, None, max_files=30, log=lambda *_a: None)
        hidden = seal(led, r, g, ' / '.join(ent.get('games', [])))
        fams = families_of((_json(os.path.join(gdir(g), 'discovery.json'), {}) or {}).get('models') or {}, hidden)
        near = nearest_readers(_traits_of_probe(probe), hidden, fams=fams)
        preds = predict(probe, near, hidden, fams)
        sc = score_prediction(preds, probe, ent)
        mp = predict_media(media_survey(root))
        sc.update(score_media(mp, ent.get('media')))
        preds = preds + mp
        rows.append((r, g, sc, [x['reader'] for _s, x, _w in near], preds))
        log(f"backtest {r:6} ({g}): " + ', '.join(f'{k} {v}' for k, v in sc.items()) + f"; nearest {[x['reader'] for _s, x, _w in near]}")


    for ent in [x for x in led.get('readers', []) if x.get('kind') in ('moves', 'sfx', 'movies', 'soundtrack')]:
        r = ent['reader']
        if only and r not in only:
            continue
        for g in games_here() + ro:
            disc = _json(os.path.join(gdir(g), 'discovery.json'), {}) or {}
            if ent.get('where'):
                if ((disc.get('models') or {}).get('reader') or '') not in ent.get('for_readers', []):
                    continue
                truth = ent['where']
            else:
                d = disc.get(ent['kind']) or {}
                f = d.get('formats') if isinstance(d.get('formats'), dict) else {}
                if d.get('status') != 'found' or not f:
                    continue
                truth = [e for e, _v in sorted(f.items(), key=lambda kv: -(kv[1][1] if isinstance(kv[1], list) else 0))]
            try:
                root = opprove.disc_files_dir(g)
            except Exception:
                root = None
            if not root or not os.path.isdir(root):
                continue
            pr = predict_kind(ent['kind'], root)
            v = score_kind(pr, truth)
            if v:
                rows.append((r, g, {ent['kind']: v}, [], [pr]))
                log(f"backtest {r:9} ({g}): {ent['kind']} {v} - guessed {pr['exts'][:3]}, really {truth[:3]}")
    when = time.strftime('%Y-%m-%d %H:%M')
    led = readerkit.ledger()
    led['predictions'] = [p for p in led.get('predictions', []) if p.get('source') != 'backtest']
    for r, g, sc, near, preds in rows:
        pp = {p['part']: p for p in preds}
        for part, v in sc.items():
            led['predictions'].append({'game': g, 'reader': r, 'part': part, 'sure': (pp.get(part) or {}).get('sure', 'none'),
                                       'from': (pp.get(part) or {}).get('from', ''), 'guess': (pp.get(part) or {}).get('guess', '(no guess)'),
                                       'was': v, 'source': 'backtest', 'when': when})
    tot = [v for _r, _g, sc, _n, _p in rows for v in sc.values()]
    led['backtest'] = {'when': when, 'readers': len(rows), 'right': tot.count('right'), 'partly': tot.count('partly'), 'wrong': tot.count('wrong'),
                       'rows': [{'reader': r, 'game': g, 'scores': sc, 'nearest': n} for r, g, sc, n, _p in rows]}
    byp = {}
    for _r, _g, sc, _n, _p in rows:
        for part, v in sc.items():
            byp.setdefault(part, {'right': 0, 'partly': 0, 'wrong': 0})[v] += 1
    if not only:
        led.setdefault('backtest_history', []).append({'when': when, 'readers': len(rows), 'known_readers': len(led.get('readers', [])),
                                                       'right': tot.count('right'), 'partly': tot.count('partly'),
                                                       'wrong': tot.count('wrong'), 'by_part': byp})
    json.dump(led, open(readerkit.LEDGER, 'w', encoding='utf-8'), indent=1)
    open(readerkit.LEDGER, 'a').write('\n')
    log(f"backtest: {len(rows)} readers, {tot.count('right')} right, {tot.count('partly')} partly, {tot.count('wrong')} wrong of {len(tot)} predictions")
    return rows


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    cmd = a[0]
    if cmd == 'collect' and len(a) == 2:
        gs = games_here() if a[1] == '--all' else [a[1]]
        libs = []
        for g in gs:
            if not os.path.isdir(gdir(g)):
                sys.stderr.write(f'operator: error: no game {g!r} here\n'); return 1
            lib = collect(g); libs.append(lib)
            say(f'{g}: {len(lib["entries"])} finding(s), {sum(lib["names"].values())} named routine(s)')
        if a[1] == '--all':
            idx = build_index(libs)
            say(f'index: {idx["games"]} games, {len(idx["roles"])} roles -> {INDEX}')
        return 0
    if cmd == 'show' and len(a) == 2:
        lib = collect(a[1], write=False)
        print(f'{a[1]} [{lib["disc"]}]: ' + ', '.join(f'{k} {v}' for k, v in lib['names'].items()) + ' names')
        for e in lib['entries']:
            print(f'  {e["role"]:16} {e["addr"] or "-":11} {e["sure"]:8} {e["how"]:18} {e["evidence"][:90]}')
        gs = lib.get('checks', {}).get('ghidra_switches')
        if gs:
            print(f'  Ghidra\'s second opinion on the switches ({gs["when"]}): {gs["agree"]} agree, {gs["differ"]} differ'
                  + (f' ({", ".join(gs["differ_at"][:6])})' if gs['differ'] else '') + f', {gs["ghidra_only"]} only Ghidra resolved')
        return 0
    if cmd == 'find' and len(a) == 2:
        if a[1] not in all_roles():
            sys.stderr.write(f'operator: error: unknown role {a[1]!r} (sentinel_operator.py roles)\n'); return 2
        n = 0
        for g in games_here():
            for e in collect(g, write=False)['entries']:
                if e['role'] == a[1]:
                    print(f'  {g:18} {e["addr"] or "-":11} {e["sure"]:8} {e["evidence"][:90]}'); n += 1
        print(f'operator: {n} {a[1]} finding(s)')
        return 0
    if cmd == 'roles':
        for k, v in all_roles().items():
            print(f'  {k:16} {v}')
        return 0
    if cmd == 'cases':
        cs = cases(a[1:])
        for c in cs:
            print(f'  {c["game"]:18} {c["id"]:32} {c["symptom"][:80]}')
        print(f'operator: {len(cs)} case(s)')
        return 0
    if cmd == 'similar' and len(a) >= 2:
        for s, c in similar(' '.join(a[1:])):
            print(f'  {s:5.1f}  {c["game"]:18} {c["id"]:30} {c["symptom"][:70]}')
            print(f'         cause: {c["cause"][:110]}')
        return 0
    if cmd == 'backtest' and len(a) in (1, 2):
        backtest(only=a[1].split(',') if len(a) == 2 else None)
        return 0
    if cmd == 'brief' and len(a) in (2, 3):
        if not os.path.isdir(gdir(a[1])):
            sys.stderr.write(f'operator: error: no game {a[1]!r} here\n'); return 1
        if len(a) == 3 and a[2] not in ('models', 'moves', 'sfx', 'effects', 'movies', 'soundtrack'):
            sys.stderr.write(f'operator: error: unknown kind {a[2]!r} (models, moves, sfx, effects, movies, soundtrack)\n'); return 2
        print('\n'.join(brief(a[1], a[2] if len(a) == 3 else 'models')))
        print(f'operator: -> games/{a[1]}/reader_brief.txt')
        return 0
    if cmd == 'stats':
        tot = {}
        for g in games_here():
            lib = collect(g, write=False)
            for e in lib['entries']:
                tot[e['role']] = tot.get(e['role'], 0) + 1
            print(f'  {g:18} {len(lib["entries"]):3} finding(s), {sum(lib["names"].values()):6} named routine(s)')
        print('roles: ' + ', '.join(f'{k} {v}' for k, v in sorted(tot.items())))
        print(f'cases: {len(cases())}')
        return 0
    sys.stderr.write('operator: error: unknown command (see --help)\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
