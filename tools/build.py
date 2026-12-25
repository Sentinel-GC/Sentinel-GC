#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --cc --clean --exe --game --jobs --linux-sdl --no-vulkan --obj --opt --rt-obj --sdl2 --src --target --title env: -"""




















import concurrent.futures
import glob
import json
import os
import platform
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


HEADERS = sorted(os.path.relpath(p, ROOT).replace(os.sep, '/') for p in
                 glob.glob(os.path.join(ROOT, 'runtime', '*.h')) + glob.glob(os.path.join(ROOT, 'runtime', '*.inc'))
                 + glob.glob(os.path.join(ROOT, 'runtime', 'third_party', '*.h')))
HEADERS = sorted(set(HEADERS) | {os.path.relpath(p, ROOT).replace(os.sep, '/') for p in
                                 glob.glob(os.path.join(ROOT, 'runtime', 'third_party', 'vulkan', '*.h'))
                                 + glob.glob(os.path.join(ROOT, 'runtime', 'third_party', 'tcc', '*.[ch]'))
                                 + glob.glob(os.path.join(ROOT, 'runtime', 'third_party', 'tcc', '*.def'))})



GEN_HEADERS = ['runtime/ppc.h', 'runtime/modules.h']
SDL_WINLIBS = ['-lkernel32', '-luser32', '-lgdi32', '-lwinmm', '-limm32', '-lole32', '-loleaut32', '-lversion', '-luuid',
               '-ladvapi32', '-lsetupapi', '-lshell32', '-ldinput8']
IS_WIN = platform.system() == 'Windows'
VK_LIB = os.path.join(ROOT, 'runtime', 'third_party', 'vk', 'win64', 'libsentinel_vkglsl.a')







WIN_STACK_BYTES = 32 << 20
WIN_STACK_FLAGS = ['-Wl,--stack,%d' % WIN_STACK_BYTES]


def find_toolchain(name):
    ""
    for base in (os.path.join(ROOT, 'toolchain'), os.path.join(ROOT, '..', 'toolchains')):
        p = os.path.join(base, name)
        if os.path.isdir(p):


            if name == 'llvm-mingw' and not IS_WIN and not os.path.exists(os.path.join(p, 'bin', 'x86_64-w64-mingw32-gcc')):
                continue
            return os.path.abspath(p)
    return None


def engine_version():
    ""

    import engine_id
    rt = engine_id.runtime_id(ROOT)
    v = os.path.join(ROOT, 'VERSION')
    if os.path.exists(v):
        s = open(v).read().strip()
        return s if 'rt:' in s else f'{s} {rt}'
    try:
        import subprocess
        return 'dev ' + subprocess.run(['git', '-C', ROOT, 'describe', '--always', '--dirty'], capture_output=True,
                                       text=True).stdout.strip() + ' ' + rt
    except OSError:
        return 'dev ' + rt


def write_version(src):
    ""

    p = os.path.join(src, 'engine_version.c')
    text = 'const char g_engine_version[] = "%s";\n' % engine_version().replace('\\', '/').replace('"', "'")
    if not os.path.exists(p) or open(p).read() != text:
        open(p, 'w').write(text)


def write_title(src, title):
    ""

    p = os.path.join(src, 'game_title.c')
    text = 'const char g_game_title[] = "%s";\n' % title.replace('\\', '/').replace('"', "'")
    if not os.path.exists(p) or open(p).read() != text:
        open(p, 'w').write(text)


def sources(src, title='GameCube recompilation'):
    write_version(src)
    write_title(src, title)
    s = sorted(glob.glob(os.path.join(src, 'code_*.c'))) + [os.path.join(src, 'table.c'), os.path.join(src, 'engine_version.c'),
                                                            os.path.join(src, 'game_title.c')]
    s += sorted(glob.glob(os.path.join(src, '*', 'code_*.c'))) + sorted(glob.glob(os.path.join(src, '*', 'table.c')))
    s += sorted(glob.glob(os.path.join(ROOT, 'runtime', '*.c')))
    return [p for p in s if os.path.exists(p)]


def file_hash(p):
    import hashlib
    with open(p, 'rb') as f:
        return hashlib.sha1(f.read()).hexdigest()


def content_state(srcs):
    ""



    def hh(names):
        return '+'.join(file_hash(os.path.join(ROOT, h)) for h in names if os.path.exists(os.path.join(ROOT, h)))
    gen_dirs = {os.path.dirname(os.path.abspath(x)) for x in srcs if os.sep + 'runtime' + os.sep not in os.path.abspath(x)}
    return {'hdr': hh(HEADERS), 'genhdr': hh(GEN_HEADERS),
            'files': {os.path.relpath(x, ROOT).replace(os.sep, '/'): file_hash(x) for x in srcs
                      if os.sep + 'runtime' + os.sep in os.path.abspath(x)},


            'funcsh': {d: file_hash(os.path.join(d, 'funcs.h')) for d in sorted(gen_dirs)
                       if os.path.exists(os.path.join(d, 'funcs.h'))}}


def needs_compile(s, o, is_runtime, hdr_time, gen_hdr_time, old, new):
    ""

    if not os.path.exists(o):
        return True
    if old is None:
        return True





    if not is_runtime and os.path.getmtime(o) < os.path.getmtime(s):
        return True
    if is_runtime:
        rel = os.path.relpath(s, ROOT).replace(os.sep, '/')
        return old.get('hdr') != new['hdr'] or old.get('files', {}).get(rel) != new['files'].get(rel) or old.get('vk', 0) != new.get('vk', 0)
    d = os.path.dirname(os.path.abspath(s))
    return old.get('genhdr') != new['genhdr'] or old.get('funcsh', {}).get(d) != new.get('funcsh', {}).get(d)


def main():
    a = sys.argv[1:]
    if not a or '--game' not in a:
        print(__doc__); sys.exit(2)

    def opt(n, d=None):
        return a[a.index(n) + 1] if n in a else d
    game = opt('--game')
    target = opt('--target', 'win' if IS_WIN else 'linux')
    src = os.path.abspath(opt('--src', os.path.join(ROOT, 'out', game)))
    jobs = int(opt('--jobs', str(os.cpu_count() or 2)))
    if not os.path.exists(os.path.join(src, 'table.c')):
        sys.exit(f'[build] FAILED no generated code in {src} (run the recompiler first)')

    common = ['-fno-strict-aliasing', '-fwrapv', '-ffp-contract=off', '-w', '-Werror=implicit-function-declaration',
              '-I' + os.path.join(ROOT, 'runtime'), '-I' + src]
    if target == 'win':
        lm = find_toolchain('llvm-mingw')
        sdl = opt('--sdl2') or (find_toolchain(os.path.join('sdl2', 'SDL2-2.30.9', 'x86_64-w64-mingw32')))
        cc = opt('--cc') or (os.path.join(lm, 'bin', 'x86_64-w64-mingw32-gcc' + ('.exe' if IS_WIN else '')) if lm else None)
        if not cc or not os.path.exists(cc):
            sys.exit('[build] FAILED no Windows compiler (llvm-mingw) - run the toolchain setup first')
        if not sdl or not os.path.isdir(sdl):
            sys.exit('[build] FAILED SDL2 for mingw not found (toolchain/sdl2/...)')
        title = opt('--title', 'GameCube recompilation')

        cflags = opt('--opt', '-O2').split() + common + ['-DNO_PNG', '-I' + os.path.join(sdl, 'include')]
        render_flags = ['-O2'] + common + ['-DNO_PNG', '-I' + os.path.join(sdl, 'include')]
        obj = os.path.abspath(opt('--obj', os.path.join(ROOT, 'build', 'win', game)))
        exe = os.path.abspath(opt('--exe', os.path.join(ROOT, 'build', 'win', game + '.exe')))
        link_tail = ['-static', os.path.join(sdl, 'lib', 'libSDL2.a')] + SDL_WINLIBS + ['-lm', '-lpthread', '-lwinmm']
        link_tail += WIN_STACK_FLAGS
        vk = '--no-vulkan' not in a and os.path.exists(VK_LIB)
        if vk:
            link_tail = [VK_LIB] + link_tail
    else:



        cc = opt('--cc') or os.environ.get('CC') or shutil.which('clang') or shutil.which('gcc') or 'cc'
        title = opt('--title', 'GameCube recompilation')
        cflags = opt('--opt', '-O2 -g0').split() + common
        render_flags = ['-O2', '-g0'] + common
        obj = os.path.abspath(opt('--obj', os.path.join(ROOT, 'build', game)))
        exe = os.path.abspath(opt('--exe', os.path.join(ROOT, 'build', game, game)))
        link_tail = ['-lm', '-lpthread', '-lpng', '-ldl']
        vk = False
        if '--linux-sdl' in a:
            import glob as _g
            inc = sorted(_g.glob(os.path.join(os.path.dirname(ROOT), 'toolchains', 'sdl2', '*', 'x86_64-w64-mingw32', 'include')) +
                         _g.glob('/tmp/toolchains/sdl2/*/x86_64-w64-mingw32/include'))
            lib = sorted(_g.glob('/usr/lib/x86_64-linux-gnu/libSDL2-2.0.so*'))
            if not inc or not lib:
                sys.exit('[build] FAILED --linux-sdl: no SDL2 headers (toolchains/sdl2) or no system libSDL2')
            cflags += ['-DUSE_SDL', '-I' + inc[0]]; render_flags += ['-DUSE_SDL', '-I' + inc[0]]
            link_tail = [lib[0]] + link_tail




    if os.environ.get('CPU_TUNE') == 'native' and (target == 'linux' or IS_WIN):
        cflags = cflags + ['-march=native']; render_flags = render_flags + ['-march=native']
    rt_obj = os.path.abspath(opt('--rt-obj', os.path.join(ROOT, 'build', 'rt', target + ('-vk' if vk else ''))))
    if '--clean' in a and os.path.isdir(obj):
        shutil.rmtree(obj)


    src_inc = '-I' + src
    rt_cflags = [f for f in cflags if f != src_inc]
    rt_render = [f for f in render_flags if f != src_inc]
    hdr_time = max(os.path.getmtime(os.path.join(ROOT, h)) for h in HEADERS if os.path.exists(os.path.join(ROOT, h)))
    gen_hdr_time = max(os.path.getmtime(os.path.join(ROOT, h)) for h in GEN_HEADERS if os.path.exists(os.path.join(ROOT, h)))

    stamp, rt_stamp = os.path.join(obj, 'flags.txt'), os.path.join(rt_obj, 'flags.txt')
    want, rt_want = repr([cc, cflags]), repr([cc, rt_cflags, rt_render, int(vk)])
    def same_gen_flags(text):
        ""

        if text == want:
            return True
        try:
            import ast
            old = ast.literal_eval(text)
            return old[0] == cc and [f for f in old[1] if not f.startswith('-DGAME_TITLE=')] == cflags
        except (ValueError, SyntaxError, IndexError, TypeError):
            return False
    gen_force = os.path.isdir(obj) and (not os.path.exists(stamp) or not same_gen_flags(open(stamp).read()))
    srcs = sources(src, title)
    is_rt = lambda s: os.sep + 'runtime' + os.sep in os.path.abspath(s)
    cnew = content_state(srcs)
    cnew['vk'] = int(vk)
    cstamp, rt_cstamp = os.path.join(obj, 'content.json'), os.path.join(rt_obj, 'content.json')

    def load_state(pth, folder):
        try:
            return json.load(open(pth)) if os.path.isdir(folder) else None
        except (OSError, ValueError):
            return None
    cold = load_state(cstamp, obj)
    if gen_force:
        print('[build] compiler flags changed: rebuilding the game\'s objects', flush=True)
    objs, gen_todo = [], []
    for s in srcs:
        if is_rt(s):
            rel = os.path.relpath(s, ROOT)
            objs.append(os.path.join(rt_obj, os.path.splitext(rel)[0] + '.o'))
            continue
        rel = os.path.relpath(s, ROOT) if s.startswith(ROOT) else os.path.join('gen', os.path.relpath(s, src))
        o = os.path.join(obj, os.path.splitext(rel)[0] + '.o')
        objs.append(o)
        if gen_force or needs_compile(s, o, False, hdr_time, gen_hdr_time, cold, cnew):
            gen_todo.append((s, o))
    t0, failed = time.time(), []

    def compile_one(job):
        s, o = job
        os.makedirs(os.path.dirname(o), exist_ok=True)
        rt = is_rt(s)
        flags = (rt_render if os.path.basename(s) == 'render.c' else rt_cflags) if rt else cflags
        if vk and rt:
            flags = flags + ['-DSENTINEL_VK']
        r = subprocess.run([cc] + flags + ['-c', s, '-o', o], capture_output=True, text=True)
        return s, r

    def compile_all(todo, label):
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
            for s, r in ex.map(compile_one, todo):
                done += 1
                if r.returncode:
                    failed.append((s, r.stderr))
                print(f'[build] compile {done}/{len(todo)} {os.path.basename(s)}{label}', flush=True)
                if label:
                    try:
                        os.utime(lock)
                    except OSError:
                        pass


    os.makedirs(rt_obj, exist_ok=True)
    lock = os.path.join(rt_obj, '.lock')
    got, said, t_wait = False, False, time.time()
    while time.time() - t_wait < 7200:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.write(fd, str(os.getpid()).encode()); os.close(fd)
            got = True
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(lock) > 600:
                    os.remove(lock); continue
            except OSError:
                pass
            if not said:
                print('[build] another game is compiling the engine right now - waiting for it (then this one reuses it)', flush=True)
                said = True
            time.sleep(0.5)
    if not got:
        print(f'[build] FAILED: the engine stayed locked for 2 hours ({lock}) - delete that file if no other build is running',
              flush=True)
        sys.exit(1)
    try:
        rt_force = not os.path.exists(rt_stamp) or open(rt_stamp).read() != rt_want
        rt_old = None if rt_force else load_state(rt_cstamp, rt_obj)
        rt_todo = [(s, o) for s, o in zip(srcs, objs) if is_rt(s) and needs_compile(s, o, True, hdr_time, gen_hdr_time, rt_old, cnew)]
        n_rt = len([s for s in srcs if is_rt(s)])
        print(f'[build] {game} ({target}): {len(srcs)} sources - engine: {len(rt_todo)} of {n_rt} to compile (shared by every game),'
              f' game: {len(gen_todo)} to compile, {jobs} jobs{", with Vulkan" if vk else ""}', flush=True)
        compile_all(rt_todo, ' (engine)')
        if not failed:
            open(rt_stamp, 'w').write(rt_want)
            json.dump({k: cnew[k] for k in ('hdr', 'files', 'vk')}, open(rt_cstamp, 'w'), indent=0)
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass
    if not failed:
        compile_all(gen_todo, '')
    if not failed:
        os.makedirs(obj, exist_ok=True)
        open(stamp, 'w').write(want)
        json.dump(cnew, open(cstamp, 'w'), indent=0)
    if failed:
        s, err = failed[0]
        print(f'[build] FAILED {os.path.relpath(s, ROOT)}: ' + ' | '.join(err.strip().splitlines()[:6]), flush=True)
        sys.exit(1)
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    rsp = os.path.join(obj, 'objs.rsp')
    os.makedirs(obj, exist_ok=True)
    with open(rsp, 'w') as f:
        for o in objs:
            f.write('"' + o.replace('\\', '/') + '"\n')
    if target == 'win':
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import gameicon
            ico = gameicon.make(os.path.dirname(exe), os.path.dirname(ROOT))
            rcc = os.path.join(os.path.dirname(cc), os.path.basename(cc).replace('-gcc', '-windres').replace('-clang', '-windres'))
            if ico and os.path.exists(rcc):
                rcf, reso = os.path.join(obj, 'icon.rc'), os.path.join(obj, 'icon.res.o')
                open(rcf, 'w').write('1 ICON "' + ico.replace('\\', '/') + '"\n')
                rr = subprocess.run([rcc, rcf, '-O', 'coff', '-o', reso], capture_output=True, text=True)
                if rr.returncode == 0:
                    with open(rsp, 'a') as f:
                        f.write('"' + reso.replace('\\', '/') + '"\n')
                else:
                    print('[build] (game icon left out: ' + rr.stderr.strip()[:200] + ')', flush=True)
        except Exception as e:
            print(f'[build] (game icon left out: {e})', flush=True)
    print(f'[build] link {len(objs)} objects -> {exe}', flush=True)
    ld = cc
    if vk:
        ld = os.path.join(os.path.dirname(cc), os.path.basename(cc).replace('-gcc', '-clang++'))
        if not os.path.exists(ld):
            ld = cc
    r = subprocess.run([ld, '-o', exe, '@' + rsp] + link_tail, capture_output=True, text=True)
    if r.returncode and vk:
        print('[build] Vulkan link failed (' + ' | '.join(r.stderr.strip().splitlines()[:3]) + ') - building without Vulkan', flush=True)
        sys.exit(subprocess.run([sys.executable, os.path.abspath(__file__)] + a + ['--no-vulkan']).returncode)
    if r.returncode:
        print('[build] FAILED link: ' + ' | '.join(r.stderr.strip().splitlines()[:8]), flush=True)
        sys.exit(1)
    if target == 'win':


        tb = os.path.dirname(cc)
        nm = next((os.path.join(tb, n) for n in ('x86_64-w64-mingw32-nm', 'llvm-nm') for x in ('', '.exe')
                   if os.path.exists(os.path.join(tb, n + x))), None)
        st = next((os.path.join(tb, n) for n in ('x86_64-w64-mingw32-strip', 'llvm-strip') for x in ('', '.exe')
                   if os.path.exists(os.path.join(tb, n + x))), None)
        if nm:
            r = subprocess.run([nm, '-n', '--defined-only', exe], capture_output=True, text=True)
            if r.returncode == 0:
                open(exe + '.syms', 'w').write(r.stdout)
        if st:
            subprocess.run([st, '-s', exe], capture_output=True)
    print(f'[build] OK {exe} {os.path.getsize(exe) / 2**20:.1f} MB in {time.time() - t0:.0f} s', flush=True)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
