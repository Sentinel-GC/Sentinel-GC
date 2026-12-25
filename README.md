<p align="center"><img src="docs/banner.png" alt="Sentinel GC" width="100%"></p>

# Sentinel GC

**Your GameCube discs, as real PC games.**

Sentinel GC is not an emulator. It reads the program on a GameCube disc you own, translates every PowerPC
instruction into C, and compiles the result into a native Windows program. A runtime takes the place of the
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

Sentinel GC contains no game files, BIOS or keys. You need your own discs.

## Compatibility

See [COMPATIBILITY.md](COMPATIBILITY.md). Ten games are rated Great, six Playable, and many more are still to be
tested. Reports are welcome: open an issue with the game, what happened and the log file
(`sentinel_log.txt` in the folder Sentinel GC is installed in).

## What's inside

| Folder | What |
|---|---|
| `tools/` | the translator (PowerPC to C), the disc importer, the Sentinel GC app and its page, the installer |
| `runtime/` | the runtime in C: hardware registers, threads, disc, GX graphics (Vulkan and OpenGL), audio, memory card |
| `config/` | per-game settings for known games |

To build from source on Linux: `python3 tools/build.py --help`.

**About this first source release:** the source is complete and builds, but it is published without its code comments,
with short built-in help texts, and without the test suite. They will follow in a later release.

## Licence and credits

Sentinel GC is free software under the GNU General Public License, version 2 or later. Builds with the Vulkan
renderer are distributed under GPL version 3 or later (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
Sentinel GC builds on the work of many people, above all the Dolphin Emulator Project: see [CREDITS.md](CREDITS.md).

GameCube is a trademark of Nintendo. Sentinel GC is not affiliated with or endorsed by Nintendo.

## How it was made

Sentinel GC was built by Dr.TraskGC with Claude, an AI model made by Anthropic, as the engineering partner. See CREDITS.md.
