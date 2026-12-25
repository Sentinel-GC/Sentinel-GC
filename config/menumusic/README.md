# Menu music hints (tools/menumusic.py, v1.72)

One file per disc ID (`GALE01.json`, ...) when the automatic menu-music maker needs help with a game - written by the developer
from the game's menu music report (`games/<g>/menumusic/report.txt`, `Project Sentinel\support\menumusic.txt`).

    {"script": "720:START,726:,1500:A,1506:", "secs": 150, "note": "why: what the report showed"}

- `script`: PAD_SCRIPT for the first hidden run (VI field:buttons, 60 fields = 1 s) - the presses that reach the menu.
- `secs`: how long each run lasts (default 110).
- `keep_movies` (v1.73): true = do not skip sound heard while a movie file is read (the title screen IS a movie: Metroid Prime).
- `after` (v1.73): seconds at the start to ignore (an intro movie before the menu).
- `note`: why (changing it alone also makes Sentinel try a failed game again).
A game whose music was not found is tried again automatically once its hints change (or the maker's version, MAKER).
