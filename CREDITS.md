# Credits

**Sentinel GC** by Dr.TraskGC - [YouTube: @Dr.TraskGC](https://www.youtube.com/@Dr.TraskGC).
Built with Claude (Anthropic) as the engineering partner: design and testing decisions are Dr.TraskGC's, code was
written and checked by Claude under a test-first process (every fixed bug gets a permanent test that proves it is
caught).

## Thank you

- **The Dolphin Emulator Project.** Sentinel GC got a leg up from Dolphin: two of its sound units are ports of
  Dolphin's (`runtime/ax.c`, `runtime/zelda.c`), Dolphin's documented hardware behaviour was the reference for much
  of the runtime, and Dolphin itself was the comparison tool Sentinel's results were checked against. Dolphin's
  per-game settings and codes ship with Sentinel GC under Dolphin's licence; many of those codes were written by
  community members and collected by Dolphin. Also from Dolphin: the Gekko estimate tables and their test values
  (`runtime/fpest.c`), the code checksum used to read its signature database
  (`tools/sdknames.py`), and the DSP program hash (`runtime/hw.c`) and DTK audio decoding (`runtime/dtk.c`) follow
  Dolphin's. Sentinel GC is **not** Dolphin and does not run Dolphin: it turns a
  disc's program into a native PC program.
- **The decompilation communities** - doldecomp/melee, zeldaret/tp, mariopartyrd/marioparty4 - whose function names
  help Sentinel name what it finds (names only; none of their code is included).
- **Real-ESRGAN** by Xintao Wang et al. (Tencent ARC Lab) and **ncnn** (Tencent) - the two AI upscalers
  (realesrgan-x4plus, realesrgan-x4plus-anime).
- **Swiss** (the GameCube loader) - its per-game notes told us which games need anisotropic filtering off.
- **zeldaret/oot-gc** - the decompilation of Nintendo's N64 emulator for GameCube, the reference for N64-in-GameCube support.
- **Rice Video / GLideN64** - the N64 HD texture naming Sentinel reads. **7-Zip** (Igor Pavlov).
- **GameTDB** and **libretro-thumbnails** for box art and descriptions shown in the Library (fetched on your PC).
- The authors of TinyCC, stb, the Vulkan headers and glslang, bc7enc, Inter, DejaVu / Bitstream Vera,
  SDL_GameControllerDB, SDL2, llvm-mingw and python-build-standalone (see THIRD_PARTY_NOTICES.md).
- Tools used while building it (separate programs, not included): Ghidra (NSA), MeltyTool, SuperBMD, Noesis.
- Everyone who reverse-engineered the GameCube over the last twenty years and wrote it down.
