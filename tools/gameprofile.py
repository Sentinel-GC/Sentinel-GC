#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""










import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULTS = {'id': 'GXXE01', 'title': 'GameCube game', 'short_title': 'Game', 'main_exe': 'main.dol',
            'pc_game_dir': ''}
NOTES = os.environ.get('GC_NOTES', 'notes')


def local():
    ""


    path = os.environ.get('GC_LOCAL', os.path.join(NOTES, 'LOCAL.json'))
    loc = {'pc_desktop': 'C:\\Users\\user\\Desktop', 'pc_backup': '', 'games': {}, 'known': False}
    try:
        loc.update(json.load(open(path)), known=True)
    except (OSError, ValueError):
        pass
    loc['pc_notes_dir'] = loc['pc_desktop'] + '\\Sentinel Notes'
    loc['pc_sentinel_dir'] = loc['pc_desktop'] + '\\Project Sentinel'
    return loc


def default_game():
    if os.environ.get('GC_GAME'):
        return os.environ['GC_GAME']
    found = [os.path.basename(p)[:-len('.game.json')] for p in glob.glob(os.path.join(ROOT, 'config', '*.game.json'))]
    return found[0] if len(found) == 1 else 'nightfire'


def load(game=None):
    game = game or default_game()
    path = os.path.join(ROOT, 'config', f'{game}.game.json')
    prof = dict(DEFAULTS)
    if os.path.exists(path):
        prof.update(json.load(open(path)))
    prof['game'] = game
    loc = local()
    prof.setdefault('pc_notes_dir', loc['pc_notes_dir'])
    if loc['pc_backup']:
        prof.setdefault('backup_notes_dir', loc['pc_backup'] + '\\Sentinel Notes')
    prof.update(loc['games'].get(game, {}))
    if prof.get('pc_port_dir') == '<sentinel>':
        prof['pc_port_dir'] = loc['pc_sentinel_dir']
    prof['pc_known'] = loc['known']
    prof['main_exe_path'] = os.path.join('input', prof['main_exe'])



    if not prof.get('pc_port_dir'):
        prof['pc_port_dir'] = prof['pc_game_dir'].rstrip('\\') + '\\pcport' if prof['pc_game_dir'] else ''
    prof.setdefault('pc_data_rel', '..')
    return prof


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); sys.exit(0)
    print(json.dumps(load(sys.argv[1] if len(sys.argv) > 1 else None), indent=2))
