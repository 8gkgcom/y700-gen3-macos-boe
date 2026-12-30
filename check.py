#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Source: host tests in the PolCPP device tree, BOE I/O, GPU and USB test recipes.
"""Replay the port's host tests with synthetic inputs. Does not operate a tablet."""
from pathlib import Path
import argparse
import filecmp
import json
import os
import shutil
import subprocess
import sys
import tempfile


def check_kernel_copy(out):
    """An existing kernel tree must use the sources that the host tests read."""
    separate = out/'GopFramebuffer'
    kernel = out/'UniXNU/drivers/GopFramebuffer'
    if not (out/'UniXNU').exists():
        return
    if not kernel.is_dir() or kernel.is_symlink():
        raise SystemExit('Incomplete UniXNU workspace: missing display component')
    def inputs(root):
        return {p.relative_to(root) for p in root.rglob('*')
                if p.suffix in ('.h', '.hpp', '.c', '.cpp', '.mm', '.inc') and '.git' not in p.parts}
    changed = []
    for rel in sorted(inputs(separate) | inputs(kernel)):
        a,b = separate/rel,kernel/rel
        if any(p.is_symlink() or not p.is_file() for p in (a,b)) or not filecmp.cmp(a,b,shallow=False):
            changed.append(str(rel))
    if changed:
        raise SystemExit('Different host and kernel display sources. Review both copies: '+', '.join(changed))


def main():
    if not __debug__:
        raise SystemExit('Do not pass -O')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--xnu', type=Path, help='optional local XNU tree with both USB patches')
    p.add_argument('--sdk', type=Path, help='optional local 11.3 SDK directory for the 0025 HAL model')
    args = p.parse_args()
    out = args.output.resolve(strict=True)
    d, g = out/'device', out/'GopFramebuffer'
    profile = json.loads((out/'profile.json').read_text())
    if args.xnu and not profile['usb']:
        raise SystemExit('--xnu requires a workspace prepared with --usb')
    if args.sdk and not profile.get('media'):
        raise SystemExit('--sdk requires --media')
    check_kernel_copy(out)
    io = d/'boe/io'
    gfx = d/'patches/boe-graphics/present/output'
    tests = d/'tests/display'
    for tool in ('clang','clang++'):
        if not shutil.which(tool):
            raise SystemExit('Install LLVM/Clang with sanitizer runtimes and add to PATH')
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        env = dict(os.environ, A=tmp, D=str(d), GOP=str(g), Q=tmp, TMPDIR=tmp)
        # UniXNU sets Clang overrides for the arm64e kernel. Native Clang
        # versions may reject those flags or silently change host tests.
        env.pop('CCC_OVERRIDE_OPTIONS', None)
        def run(*cmd):
            subprocess.run(cmd, check=True, cwd=d, env=env)
        def python(path, *argv):
            print('Checking', Path(path).name, flush=True)
            run(sys.executable, '-IB', path, *argv)
        def test(source, *flags):
            print('Checking', Path(source).name, flush=True)
            exe = work / 'run-test'
            cxx = str(source).endswith('.cpp')
            run(*(['clang++','-std=c++20'] if cxx else ['clang','-std=gnu11']),
                '-O2','-pthread','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                source, *flags, '-o', exe)
            run(exe)
        python(Path(__file__).resolve().with_name('test-counters.py'))
        python(d/'tests/test_boe184.py')
        python(d/'tests/storage/test-capacity.py')
        run('sh', '-n', d/'apps/boe-session/keyboard-launcher.sh')
        python(d/'scripts/check-tb321fu-asm.py', 'package')
        test('scripts/input-cases/touch-turn-test.cpp', '-Ipackage/input')
        for name in ('usb','light','cover','curve'):
            test('tests/extras/'+name+'-test.cpp')
        test(io/'test-keyboard.c')
        engine = (d/'apps/touchpad-helper/engine.h').read_text()
        (work/'engine.h').write_text(engine.replace('#import <Foundation/Foundation.h>',
                                     '#include <stdio.h>\n#include <string.h>\n#include <stdlib.h>'))
        test(io/'test-pad.c', '-I', work, '-lm')
        if shutil.which('node'):
            run('node', io/'test-rotation.cjs')
            run('node', d/'apps/boe-session/test-rotate.cjs')
        else:
            print('SKIP rotation model (optional Node.js)')
        shutil.copyfile(d/'hal/Tb321fuAudioPlugIn.c', work/'speaker.c')
        if profile.get('media'):
            media = d/'tests/boe-media'
            audio = d/'package/audio'
            env.update(XDR=str(d), T2=tmp, A2=str(media), WORK=str(d))
            test(media/'test-audio-engine.c', '-I', audio, audio/'Tb710fuAudioEngine.c',
                 audio/'Tb710fuAudioReach.c', audio/'Tb710fuGpr.c')
            python(media/'test-keys.py')
            python(media/'test-service.py')
            if args.sdk:
                env['BOE_SDK'] = str(args.sdk.resolve(strict=True))
                python(media/'test-hal.py')
            else:
                print('SKIP 0025 HAL callbacks (requires --sdk)')
        else:
            for name in ('keys','volume','duplex'):
                python(io/f'test-{name}.py')
        python(d/'boe/session/test-delay.py')
        python(d/'boe/session/test-timed.py')
        if profile['usb']:
            test('tests/usb/boe-connectors.cpp')
            python(d/'tests/usb/boe-role.py')
            python(d/'tests/usb/boe-hub.py')
            python(d/'tests/usb/boe-phy.py')
            if args.xnu:
                python(d/'tests/usb/boe-pm-notify.py', args.xnu.resolve(strict=True))
                python(d/'tests/usb/boe-queues.py', args.xnu.resolve(strict=True))
            else:
                print('SKIP kernel queue model (requires --xnu with both patches)')
        test(tests/'boe-desktop.cpp', '-I', g)
        if profile['display'] != 'cpu':
            test(tests/'boe-tiles.cpp', '-I', g)
        if profile['display'] in ('direct', 'motion'):
            python(gfx/'test-output.py', *(['--optimized'] if profile['display']=='motion' else []))
        python(tests/'check-boe-motion.py', g, gfx/'motion')
        python(tests/'check-boe-fallback.py', gfx/'motion')
        if profile['display'] == 'motion':
            python(tests/'check-boe-phase.py', out/'baseline-0017', g, g)
        rc5 = gfx/'motion/rc5'
        worker = out/'worker-rc5'
        if profile['display'] == 'rc5':
            python(tests/'check-boe-scale.py', g, d/'package/input/Pointer.cpp')
            python(rc5/'test-host.py', g, worker)
        else:
            for case in ('flip', 'worker'):
                test(rc5/f'test-{case}.cpp', '-I', worker)
        python(rc5/'bench/test-bench.py')
    print('PASS selected host tests. No hardware verdict.')


if __name__ == '__main__':
    main()
