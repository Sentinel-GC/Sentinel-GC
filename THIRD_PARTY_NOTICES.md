# Third-party notices

Sentinel GC is free software under the GNU General Public License, version 2 or (at your option) any later version
(see LICENSE). It contains, or is built with, the following work by other people. Each keeps its own licence; the full
licence texts are in the folders named below.

## Code and data inside Sentinel GC

| What | Where in Sentinel GC | By | Licence |
|---|---|---|---|
| **Dolphin emulator: two ported sound units** - the AX mixer and the JSystem ("Zelda") mixer, ported from Dolphin's `AX.cpp`, `AXVoice.h`, `AXStructs.h`, `DSPAccelerator.cpp`, `Zelda.cpp`, `Zelda.h`, `MailHandler.cpp` | `runtime/ax.c`, `runtime/zelda.c` (each says so in its header) | Dolphin Emulator Project | GPL-2.0-or-later |
| Dolphin emulator: the reciprocal / square-root estimate tables (`ApproximateReciprocal[SquareRoot]`, `Common/FloatUtils.cpp`) | `runtime/fpest.c` | Dolphin Emulator Project | GPL-2.0-or-later |
| Dolphin emulator: per-game settings, patches and codes (`Data/Sys/GameSettings`); many of the codes were written by community members and collected by Dolphin | `config/dolphin/GameSettings/` | Dolphin Emulator Project and its contributors | GPL-2.0-or-later (`config/dolphin/README.txt`) |
| Dolphin emulator: the SDK signature database (`Data/Sys/totaldb.dsy`), and the signatures made from it | `config/dolphin/totaldb.dsy`, entries marked `dolphin` in `config/sdksigs.json` | Dolphin Emulator Project | GPL-2.0-or-later |
| Dolphin emulator: hardware-verified test values (`UnitTests` `TestValues.h` / `FloatUtilsTest.cpp`) | the test values behind `runtime/fpest.c` (not shipped in this release) | Dolphin Emulator Project | GPL-2.0-or-later |
| Dolphin emulator: the code-checksum function of `SignatureDB.cpp`, translated to Python | `tools/sdknames.py` (`checksum()`) | Dolphin Emulator Project | GPL-2.0-or-later |
| Patches to Dolphin used by Sentinel's comparison tools | `tools/dolphin/sentinel-dolphin.patch`, `sentinel-gfx.patch`, `fifo-hires.patch` | Sentinel GC (a derivative of Dolphin) | GPL-2.0-or-later |
| Function **names** (names and addresses only, no code) from decompilation projects | `config/*.decomp.names`, `config/sdksigs.json` | doldecomp/melee, zeldaret/tp, mariopartyrd/marioparty4 | see `config/decomp_names_CREDITS.txt` (zeldaret/tp and marioparty4: CC0-1.0) |
| TinyCC (compiles C to memory for the run-time translator) | `runtime/third_party/tcc/` | Fabrice Bellard and the TinyCC contributors | LGPL-2.1 (`runtime/third_party/tcc/COPYING`) |
| stb_image, stb_image_write, stb_dxt | `runtime/third_party/stb_*.h` | Sean Barrett | Public domain (Unlicense) or MIT |
| Vulkan headers | `runtime/third_party/vulkan/` | The Khronos Group Inc. | Apache-2.0 (`LICENSES/Apache-2.0.txt`) |
| glslang and SPIR-V (prebuilt shader compiler, Windows) | `runtime/third_party/vk/win64/libsentinel_vkglsl.a` | The Khronos Group Inc. and the glslang contributors | BSD-3-Clause, BSD-2-Clause, MIT, Apache-2.0; `glslang_tab.cpp` under the Bison exception (`LICENSES/glslang.txt`). How it was built from the glslang sources: `runtime/third_party/vk/win64/README.md` |
| Rice CRC texture hash (to read N64 HD texture pack names) | `runtime/hdtex.c` `rice_crc()` | Rice Video / GLideN64 authors | GPL-2.0-or-later (algorithm; credit) |
| bc7enc / bc7decomp | `tools/bc7enc/` | Rich Geldreich | MIT or public domain (`tools/bc7enc/LICENSE`) |
| Inter typeface (a Latin subset, WOFF; and glyph bitmaps in the in-game menu) | `tools/fonts/`, `runtime/menu_font2.inc` | The Inter Project Authors | SIL Open Font License 1.1 (`tools/fonts/Inter-OFL.txt`) |
| DejaVu Sans / Bitstream Vera glyph bitmaps | `runtime/iplfont_data.h`, `runtime/menu_font.inc`, `runtime/count_font.inc` | Bitstream, Inc.; the DejaVu fonts team | Bitstream Vera / DejaVu font licence (`LICENSES/DejaVu-Bitstream-Vera.txt`) |
| SDL_GameControllerDB (controller mappings) | `config/gamecontrollerdb.txt` | the SDL_GameControllerDB contributors | zlib (`LICENSES/SDL_GameControllerDB-zlib.txt`) |
| xxHash64 algorithm (our own short version of it) | `runtime/hdtex.c` | algorithm by Yann Collet | - (credit) |
| The MP3 and AAC standards' fixed tables (Huffman code tables, scale factor bands, the synthesis window, TNS limits - the values every decoder uses; the decoders themselves are Sentinel's own) - transcribed from FFmpeg's `libavcodec` (`mpegaudiodec` tables, `aactab.c`) | `runtime/mp3tab.h`, `runtime/aactab.h` | the FFmpeg developers (from ISO/IEC 11172-3, 13818-3, 14496-3) | LGPL-2.1-or-later (`LICENSES/LGPL-2.1.txt`) |

## Fetched at setup, not part of the download

The installer downloads these from their own homes on first run: **llvm-mingw** (Apache-2.0 with LLVM exception, plus
the mingw-w64 licences), **SDL2 2.30.9** (zlib; games you build link it), **python-build-standalone 3.12** (PSF licence
and its bundled libraries). The two AI upscalers - **Real-ESRGAN ncnn-vulkan** v0.2.5.0 by Xintao Wang et al. (Tencent ARC Lab; MIT) with its models
**realesrgan-x4plus** and **realesrgan-x4plus-anime** (BSD-3-Clause), built on **ncnn** (Tencent, BSD-3-Clause) - are downloaded
from the official Real-ESRGAN release on first use (their licences: `LICENSES/realesrgan-ncnn-vulkan-MIT.txt`,
`LICENSES/Real-ESRGAN-BSD-3.txt`, `LICENSES/ncnn.txt`). **7-Zip's 7zr.exe** (Igor Pavlov, LGPL-2.1) is downloaded only to open a .7z
HD texture pack when 7-Zip is not installed.

The Windows programs in the download (SentinelSetup.exe, Sentinel.exe, gciso.exe) are built with llvm-mingw and contain the
mingw-w64 runtime (its COPYING notices are in `LICENSES/mingw-w64.txt`).

## Licence of the combined program

Sentinel GC is GPL-2.0-or-later. Builds that include the Vulkan renderer also contain Apache-2.0 code (the Vulkan headers,
parts of glslang); Apache-2.0 is compatible with GPL version 3, so those builds are distributed under the terms of the GPL,
version 3 or later (`LICENSES/GPL-3.0.txt`).

## No game files

Sentinel GC contains no game program, no game artwork, sound, video or text, no BIOS, no keys and no disc images. What
it does carry are facts about games that its own tools worked out, so that features work without a long first run:
which graphics settings a game uses (`config/shaderlists/`), and small corrections, cheats and cheat settings at known
addresses (`tools/knowngames.json`, `config/players.json`, `config/gamecheats/`, `config/autocheats/`). Lists that hold
more of a game than that are made on your computer, from your own disc, and are not part of Sentinel GC: where known
library functions sit in a game's program (`config/*.sdk.names`), the numbers in a game's own data tables with the
cheats made from them (`config/gamedata/`, `config/tablecheats/`), and the names of the disc files a game opens
(`config/gamefiles/`).

It works only with discs you own: it reads your own copy and builds the PC version on your own computer. GameCube is a
trademark of Nintendo; Sentinel GC is not made, endorsed or supported by Nintendo or by any game's publisher. Game
names are used only to say which discs it works with.
