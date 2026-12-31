#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --all --disc --list --notes --out --release --san --scene --script --secs --stage env: -"""
























import json
import os
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gameprofile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)


def sh(*cmd, cwd=ROOT):


    script = next((c for c in cmd[1:3] if c.endswith('.py')), None)
    if script and not os.path.exists(script if os.path.isabs(script) else os.path.join(cwd, script)):
        sys.exit(f'gcrecomp: this command needs {os.path.basename(script)}, a maintainer\'s script that is not part of this copy of the source')
    print('$', ' '.join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def scan(exe):
    sh('python3', os.path.join(TOOLS, 'sdkscan.py'), exe)
    feas = os.path.join(TOOLS, 'feasibility_scan.py')
    if os.path.exists(feas):
        sh('python3', feas, exe)


def module_config(exe, manual):
    ""
    sys.path.insert(0, TOOLS)
    import sdkscan
    found, info = sdkscan.scan(os.path.join(ROOT, exe))
    cfg = sdkscan.make_config(found, info)
    cfg['hle'].update(manual.get('hle', {}))
    for k, v in manual.items():
        if k not in ('hle', 'modules'):
            cfg[k] = v
    return cfg


def build(game, exe, disc=None, opt='-O0'):
    ""

    out = os.path.join('out', game)
    os.makedirs(os.path.join(ROOT, out), exist_ok=True)
    manual_path = os.path.join(ROOT, 'config', f'{game}.json')
    manual = json.load(open(manual_path)) if os.path.exists(manual_path) else {}
    cfg = module_config(exe, manual)
    cfg_path = os.path.join(ROOT, out, 'config.merged.json')
    json.dump(cfg, open(cfg_path, 'w'), indent=2)
    sh('python3', os.path.join(TOOLS, 'recomp.py'), exe, out, cfg_path, '--lines')
    for tag, mod in manual.get('modules', {}).items():
        mout = os.path.join(out, tag)
        os.makedirs(os.path.join(ROOT, mout), exist_ok=True)
        mcfg_path = os.path.join(ROOT, mout, 'config.merged.json')
        json.dump(module_config(mod['exe'], mod), open(mcfg_path, 'w'), indent=2)
        sh('python3', os.path.join(TOOLS, 'recomp.py'), mod['exe'], mout, mcfg_path, '--lines', '--tag', tag)
    if disc:
        pending = os.path.join(TOOLS, 'manifest_pending.txt')
        prof = gameprofile.load(game)
        args = ['python3', os.path.join(TOOLS, 'mkdisc.py'), '--id', prof['id'], '--title', prof['title'],
                disc, 'input/apploader.img', 'input/boot.dol']
        args += [pending if os.path.exists(pending) else '/dev/null', 'vdisc']
        sh(*args)
    sh('make', '-j2', f'GAME={game}', f'OPT={opt}', 'DBG=-g')


def main():
    if len(sys.argv) < 2:
        print(__doc__); return
    cmd = sys.argv[1]
    opt = lambda name, default=None: sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default
    if cmd == 'scan':
        scan(sys.argv[2])
    elif cmd in ('build', 'all'):
        build(sys.argv[2], sys.argv[3], opt('--disc'), opt('--opt', '-O0'))
        if cmd == 'all':
            sh('python3', os.path.join(TOOLS, 'bootreport.py'), '--game', sys.argv[2], '--elf', sys.argv[3],
               '--secs', opt('--secs', '20'))
    elif cmd == 'report':
        if opt('--script'):
            sc = json.load(open(os.path.join(ROOT, 'config', f'{sys.argv[2]}.scripts.json')))[opt('--script')]
            os.environ['PAD_SCRIPT'] = sc['pad']
        sh('python3', os.path.join(TOOLS, 'bootreport.py'), '--game', sys.argv[2], '--secs', opt('--secs', '20'),
           '--elf', opt('--elf', gameprofile.load(sys.argv[2]).get('main_exe_path')))
    elif cmd == 'health':
        args = ['python3', os.path.join(TOOLS, 'healthcheck.py')]
        if opt('--notes'):
            args += ['--notes', opt('--notes')]
        sh(*args)
    elif cmd == 'baseline':
        args = ['python3', os.path.join(TOOLS, 'baseline.py'), sys.argv[2], '--game', sys.argv[3]]
        if opt('--secs'):
            args += ['--secs', opt('--secs')]
        sh(*args)
    elif cmd == 'run':
        sh('python3', os.path.join(TOOLS, 'run.py'), *sys.argv[2:])
    elif cmd == 'render':
        sh('python3', os.path.join(TOOLS, 'rendercheck.py'), sys.argv[2] if len(sys.argv) > 2 else 'check',
           os.path.join(ROOT, 'refs', 'frames'))
    elif cmd == 'win':
        if not os.path.exists(os.path.join(os.path.dirname(ROOT), 'toolchains', 'llvm-mingw')):
            sh('python3', os.path.join(TOOLS, 'fetch_toolchains.py'))
        sh('python3', os.path.join(TOOLS, 'package_engine.py'), *sys.argv[2:])
    elif cmd == 'stage':
        sh('python3', os.path.join(TOOLS, 'stagefiles.py'), *sys.argv[2:])
    elif cmd == 'mutate':
        sh('python3', os.path.join(TOOLS, 'mutate.py'), *sys.argv[2:])
    elif cmd == 'bughunt':
        sh('python3', os.path.join(TOOLS, 'bughunt.py'), *sys.argv[2:])
    elif cmd == 'pclog':
        sh('python3', os.path.join(TOOLS, 'pclog.py'), *sys.argv[2:])
    elif cmd == 'save':
        sh('python3', os.path.join(TOOLS, 'savepack.py'), *(sys.argv[2:] or ['prepare']))
    elif cmd == 'test':
        sh('python3', 'harness.py', '300', cwd=os.path.join(TOOLS, 'audit'))
        sh('python3', 'flowtest.py', cwd=os.path.join(TOOLS, 'audit'))
        sh('python3', 'axtest.py', '300', cwd=os.path.join(TOOLS, 'audit'))
        sh('python3', 'reporttest.py', cwd=os.path.join(TOOLS, 'audit'))
    else:
        print(__doc__)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
