Data from the Dolphin emulator project (https://github.com/dolphin-emu/dolphin, GPL-2.0-or-later), Data/Sys:
  GameSettings/G*.ini D*.ini P*.ini  per-game settings, patches and cheat codes for GameCube discs (tools/dolphinini.py)
  totaldb.dsy                         signature database of SDK routines (tools/sdknames.py, tools/sdksigs.py)
Fetched 2026-10-23 (v1.61). Refresh: git clone --depth 1 --filter=blob:none --sparse https://github.com/dolphin-emu/dolphin
then git sparse-checkout set Data/Sys/GameSettings and copy; totaldb.dsy is Data/Sys/totaldb.dsy.
