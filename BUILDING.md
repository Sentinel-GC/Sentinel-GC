# Building from source

Two things can be built from this source: a game, from a disc image you own, and the download itself (`engine.zip`
and `SentinelSetup.exe`). The steps below are run on Linux. On Windows you do not need them: the installed app runs
the same tools when you press Play.

The test suite is not part of this source yet, so there is no test step here.

## What you need

- Linux on a 64-bit PC, Python 3.10 or newer, `make`
- a C compiler: clang (preferred, it is the family the Windows build uses) or gcc
- the libpng development files (`libpng-dev` on Debian and Ubuntu)
- for the download only: Pillow (`pip install pillow`), and about 100 MB for the Windows compiler (fetched below)

## A game, from your own disc image

```
make gciso
build/gciso extract /path/to/your-game.iso import/mygame
python3 tools/gcport.py port import/mygame
python3 tools/gcport.py games
python3 tools/gcport.py launch <name>
```

1. `make gciso` builds the disc image reader, `build/gciso`.
2. `gciso extract` unpacks the image into `import/mygame`: the disc's program in `sys/`, its files in `files/`.
3. `gcport.py port` identifies the game, translates its program to C, compiles it and writes the result to
   `games/<name>/`. It prints `[port] step N/6` as it goes and ends with `[port] OK`. A big game takes several minutes.
   It also writes `games/<name>/preflight.txt`, a report of what the game uses.
4. `gcport.py games` lists what is built, with each game's name.
5. `gcport.py launch <name>` prints the command line that starts the game.

The Linux build has no window. It is the build the project's own checks use: the game runs, and its pictures can be
written to a folder. For example, to run for 30 seconds and keep every 60th picture:

```
DUMP_FRAMES=frames DUMP_EVERY=60 RUN_SECONDS=30 $(python3 tools/gcport.py launch <name>)
```

The playable build is the Windows one. The installed app makes it on the player's PC with
`python3 tools/gcport.py port <imported disc> --target win`, using the compiler the installer put in.

## The download

```
python3 tools/fetch_toolchains.py
python3 tools/package_engine.py --out out --release 1.0.2
```

1. `fetch_toolchains.py` downloads the Windows cross-compiler (llvm-mingw) and SDL2 into `../toolchains`, next to the
   source folder. This is needed once.
2. `package_engine.py` writes `out/engine.zip` (the tools, the runtime and the per-game settings, with one fixed date
   on every file) and then `out/SentinelSetup.exe`, the installer that carries it. `Sentinel.exe`, `Sentinel.ico` and
   `gciso.exe`, the parts inside the installer, are written next to it. `--release` is the release number the app's
   Update button compares with the newest release; leave it out for a private build. `--no-installer` stops after
   `engine.zip`.

`python3 tools/gcrecomp.py win --out out --release 1.0.2` runs both steps.

On a new PC, `SentinelSetup.exe` installs the program folder, a private copy of Python and the compiler that builds
the games (see `tools/setup_sentinel.py` for the pinned downloads and their checksums).
