#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""










import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def main(argv):
    if '-h' in argv[1:] or '--help' in argv[1:]:
        print(__doc__); return 0
    if len(argv) != 4 or any(not (x in ('all', 'later', 'none') or x.isdigit()) for x in argv[2:]):
        print(__doc__); return 2
    import clips
    import playshots
    import sentinel_cli
    game, rep, shots = argv[1:]
    gd = sentinel_cli.GD(game)
    rec, kept = (None, {}) if shots == 'later' else playshots.session_pick(game, shots, sentinel_cli.GAMES)
    if shots != 'later':
        print(f'  snapshots: {len(kept)} kept' + ('' if rec else ' (nothing was waiting)'), flush=True)
    j = json.load(open(os.path.join(gd, 'launch.json'), encoding='utf-8'))
    if rep == 'none':
        print(f'  instant replays: {clips.drop_autos(gd)} waiting part(s) forgotten', flush=True)


        mv = [r for r in clips.pending(gd) if r.get('kind', '').startswith('movie')]
        if mv:
            print(f'  the game\'s movies: {len(mv)} waiting - made now (the Movies card)', flush=True)
            clips.render_requests(game, gd, j, sentinel_cli.launch_env(game), log=print, when='now')
    elif rep != 'later':
        if rep.isdigit():
            print(f'  instant replays: the last {clips.trim_autos(gd, int(rep))} minute(s) are made, the rest forgotten', flush=True)
        clips.render_requests(game, gd, j, sentinel_cli.launch_env(game), when='now')
    if kept and rec:
        print(f'  drawing {len(kept)} snapshot(s) again at full size (a hidden replay of the session)', flush=True)
        playshots.fullsize(game, rec, j, sentinel_cli.launch_env(game), sentinel_cli.GAMES, fields=kept)
    return 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv))
