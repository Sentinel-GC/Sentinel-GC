<p align="center"><img src="docs/banner.png" alt="Sentinel GC" width="100%"></p>

# Sentinel GC

**Your GameCube discs, as real PC games.**

A static recompiler for Nintendo GameCube games on Windows: an alternative to emulation that turns a game into its
own PC program.

Sentinel GC is not an emulator. It reads the program on a GameCube disc you own, translates its PowerPC
code into C ahead of time, and compiles the result into a native Windows program. A runtime takes the place of the
console's hardware: graphics, sound, disc, controllers and memory card. You get HD resolutions, widescreen, AI
texture upscaling, controller support and save states, and the game runs as a normal PC program.

[Watch it on YouTube](https://www.youtube.com/@Dr.TraskGC) · [Support it on Patreon](https://www.patreon.com/SentinelGC)

## Install

1. Download **SentinelSetup.exe** from the [latest release](../../releases/latest).
2. Run it and click **Install**. It sets up everything it needs (a portable Python and a C compiler) in its own
   folder. Nothing else on your PC is changed, and you can remove it from Windows' Apps list.
3. Open **Sentinel GC** from the Start menu or the desktop.
4. Click **Import disc** and choose a disc image you made from your own GameCube disc (.iso or .gcm).
   Sentinel GC builds the PC version of the game. The first build takes a few minutes.
5. Click **Play**.

**You need:** Windows 10 or 11 (64-bit), a graphics card with Vulkan or OpenGL 3.3, a few GB of free disk space
plus room for your games, and an internet connection during installation.

**AI upscaling:** the two AI upscalers (First AI and Second AI, from Real-ESRGAN) are downloaded the first time you
use one (about 45 MB, from the official Real-ESRGAN release).

**Updates:** once a day Sentinel GC asks GitHub which release of this project is the newest. Nothing about you, your
PC or your games is sent. When a newer release is out, an **Update** button appears at the top of the main page; nothing
is downloaded until you click it, and the download is installed only if its checksum matches the release. You can
switch the daily check off in Settings (Sentinel GC updates). Version 1.0 has no button: install
the newest version with `SentinelSetup.exe` from the latest release.

Sentinel GC contains no game files, BIOS or keys. You need your own discs.

## Features

- **Picture:** resolution up to 4x, widescreen, Vulkan and OpenGL, shaders prepared in advance
- **HD textures:** AI upscaling made on your PC, Dolphin HD texture packs, a gallery to compare, export and import every texture
- **Saves:** memory card saves, 10 save state slots, autosave, rewind, .gci import and export, save exchange with Dolphin, automatic backups
- **Controls:** controllers by cable or Bluetooth, up to four players, keyboard, every button remapped per game
- **Sound:** surround sound, clearer sound, sound profiles, a speaker test
- **Replays:** instant replay (watch a moment again, or jump back in and play on), clips, full-size pictures, and a Theatre to watch them
- **Music:** a player for every song on your discs, playlists, your own music library, and your own music or another game's album while you play
- **The Studio:** the 3D models, moves and sounds on your discs, a street view of whole levels, and model export for Blender or a 3D printer
- **Library:** spinning box art, four views, play time, themes, cheats, guides and a built-in manual
- **Help:** a Doctor page that checks and repairs the set-up, test sessions that record a problem, a speed test

The full list, page by page: [FEATURES.md](FEATURES.md).

## Compatibility

See [COMPATIBILITY.md](COMPATIBILITY.md). Ten games are rated Great: 007: NightFire, Auto Modellista, Cel Damage,
Mario Kart: Double Dash!!, Mario Party 4, Sonic Riders, Soul Calibur II, Star Fox Assault, Super Monkey Ball and
Super Smash Bros. Melee. Six more are Playable, and many more are still to be tested. Great means: played past its
menus in the developer's checks, with no known problem. It does not mean played to the end. The ratings are the
project's own; independent reports, good or bad, are the most useful thing you can send: open an issue with the game,
what happened and the log file
(`sentinel_log.txt` in the folder Sentinel GC is installed in).

## What's inside

| Folder | What |
|---|---|
| `tools/` | the translator (PowerPC to C), the disc importer, the Sentinel GC app and its page, the installer |
| `runtime/` | the runtime in C: hardware registers, threads, disc, GX graphics (Vulkan and OpenGL), audio, memory card |
| `config/` | per-game settings for known games |

To build a game or the download from source: see [BUILDING.md](BUILDING.md).

A few games build small pieces of code while they run. Those pieces cannot be translated ahead of time; the runtime
runs them itself, more slowly than the translated code.

**About the source:** the source is complete and builds, but it is published without its code comments,
with short built-in help texts, and without the test suite. They will follow in a later release.

## Licence and credits

Sentinel GC is free software under the GNU General Public License, version 2 or later. Builds with the Vulkan
renderer are distributed under GPL version 3 or later (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
Sentinel GC builds on the work of many people, above all the Dolphin Emulator Project: see [CREDITS.md](CREDITS.md).

GameCube is a trademark of Nintendo. Sentinel GC is not affiliated with or endorsed by Nintendo.

## How it was made

Sentinel GC was built by Dr.TraskGC with Claude, an AI model made by Anthropic, as the engineering partner. See CREDITS.md.
