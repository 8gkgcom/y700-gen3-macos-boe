#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Source: host tests in the PolCPP device tree, BOE I/O, GPU and USB test recipes.
"""Replay the port's host tests with synthetic inputs. Does not operate a tablet."""
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile


def main():
    if not __debug__:
        raise SystemExit('Do not pass -O')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--xnu', type=Path, help='optional local XNU tree with both USB patches')
    args = p.parse_args()
    out = args.output.resolve(strict=True)
    d, g = out/'device', out/'GopFramebuffer'
    profile = json.loads((out/'profile.json').read_text())
    io = d/'boe/io'
    gfx = d/'patches/boe-graphics/present/output'
    tests = d/'tests/display'
    for tool in ('clang','clang++'):
        if not shutil.which(tool):
            raise SystemExit('Install LLVM/Clang with sanitizer runtimes and add to PATH')
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        env = dict(os.environ, A=tmp, D=str(d), GOP=str(g), Q=tmp, TMPDIR=tmp)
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
        python(d/'tests/test_boe184.py')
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
        else:
            print('SKIP rotation model (optional Node.js)')
        shutil.copyfile(d/'hal/Tb321fuAudioPlugIn.c', work/'speaker.c')
        for name in ('keys','volume','duplex'):
            python(io/f'test-{name}.py')
        python(d/'boe/session/test-delay.py')
        python(d/'boe/session/test-timed.py')
        if profile['usb']:
            test('tests/usb/boe-connectors.cpp')
            python(d/'tests/usb/boe-role.py')
            python(d/'tests/usb/boe-hub.py')
            if args.xnu:
                python(d/'tests/usb/boe-queues.py', args.xnu.resolve(strict=True))
            else:
                print('SKIP kernel queue model (requires --xnu with both patches)')
        test(tests/'boe-desktop.cpp', '-I', g)
        if profile['display'] != 'cpu':
            test(tests/'boe-tiles.cpp', '-I', g)
        if profile['display'] in ('direct', 'motion'):
            python(gfx/'test-output.py')
        python(tests/'check-boe-motion.py', g, gfx/'motion')
        python(tests/'check-boe-fallback.py', gfx/'motion')
        if profile['display'] == 'motion':
            python(tests/'check-boe-phase.py', out/'baseline-0017', g, g)
    print('PASS selected host tests. No hardware verdict.')


if __name__ == '__main__':
    main()
