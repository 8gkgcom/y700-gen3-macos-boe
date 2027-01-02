#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Source: TB321FU BOE 0038E USB, power and display overlay sequence.
"""Rebuild the standalone BOE 0038E driver source set. No target access."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import runpy


def apply(root, patch, *extra):
    cmd = ['git', '-C', str(root), 'apply', '--whitespace=error', *extra]
    subprocess.run([*cmd, '--check', patch], check=True)
    subprocess.run([*cmd, patch], check=True)


def stage(device, root):
    patches = device / 'patches'
    power = patches / 'boe-power'
    dp = patches / 'boe-displayport' / 'v32'
    v = root / 'v32'
    for group in ('power', 'usb'):
        target = root / 'package' / group
        target.mkdir(parents=True)
        for item in (device / 'package' / group).iterdir():
            if item.is_file() and item.suffix in ('.h', '.cpp', '.c'):
                shutil.copyfile(item, target / item.name)
    # The DP build used stock companion files and rebuilt only three units.
    # Keep the separate power/button experiment in device/, not in this snapshot.
    for name in ('Tb321fuBacklight.cpp', 'Tb321fuButtons.cpp', 'Tb321fuSleep.cpp'):
        rel = 'package/power/' + name
        (root / rel).write_bytes(subprocess.check_output(
            ['git', '-C', device, 'show', '265d634c6de8aa8bb0a8d532add8c2372806d8cd:' + rel]))
    apply(root, power / '0026-boe-power.patch',
          '--include=package/power/Tb321fuBattery.cpp', '--include=package/power/Tb321fuBoePower.h',
          '--include=package/power/Tb321fuPower.h')
    shutil.copytree(dp, v)
    for name in ('0032.patch', '0032h.patch', 'i/0032i.patch', 'j/0032j.patch', 'k/0032k.patch'):
        apply(root, dp / name)
    for rev, names in [('0033', ['Charge.inc', 'Care.h', 'Converter.h']),
                       ('0034', ['Charge.inc', 'Care.h'])]:
        folder = patches / ('boe-' + rev)
        apply(root, folder / (rev + '.patch'))
        for name in names:
            shutil.copyfile(folder / name, v / name)
    for rev in ('0035', '0036', '0037', '0038', '0038a', '0038b', '0038brx', '0038c', '0038d', '0038e'):
        folder = patches / ('boe-' + rev)
        if rev in ('0035', '0037'):
            name = 'Deferred.h' if rev == '0035' else 'Combo.inc'
            shutil.copyfile(folder / name, v / name)
        name = {'0038brx': 'receiver', '0038c': 'guard', '0038d': 'powered',
                '0038e': 'suspend'}.get(rev, rev)
        apply(root, folder / (name + '.patch'))

    found = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in root.rglob('*') if p.is_file()}
    expected = json.loads((HERE / 'driver38-files.json').read_bytes())
    different = [k for k in set(found) | set(expected) if found.get(k) != expected.get(k)]
    if len(expected) != 75 or different:
        raise SystemExit('0038E source mismatch: ' + ', '.join(sorted(different)))
    print('PASS 0038E driver source set, 75/75 SHA-256')


HERE = Path(__file__).resolve().parent
NEW = ('09-boe-device.patch', '10-boe-0038e.patch', '11-boe-apps.patch', '12-boe-cdsp.patch')


def assemble(out, worker):
    helpers = runpy.run_path(str(HERE / 'prepare.py'))
    device = out / 'device'
    patches = device / 'patches'
    for name in NEW:
        helpers['verify_patch'](HERE / name)
        helpers['apply'](device, HERE / name)
    helpers['verify_patch'](HERE / 'driver38-files.json')
    stage(device, out / 'driver-0038e')

    # Leave a separate, complete copy of the power and audio experiments
    # so the earlier host tests can still run against their own sources.
    media = out / 'media-0038e'
    shutil.copytree(device / 'hal', media / 'hal')
    shutil.copytree(device / 'package/power', media / 'package/power')
    for group, name in [('power', '0026-boe-power'), ('power', '0028-boe-keys'),
                        ('audio', '0028-boe-duplex'), ('audio', '0030-boe-volume')]:
        apply(media, patches / ('boe-' + group) / (name + '.patch'))
    print('PASS separate power, buttons and HAL sources')
    if worker:
        # The presenter hash is always taken from the builder's signed worker.
        # Never substitute a published code signature or a dummy digest.
        display = out / 'display-0038e'
        gop = display / 'drivers/GopFramebuffer'
        shutil.copytree(out / 'GopFramebuffer', gop, ignore=shutil.ignore_patterns('.git'))
        apply(gop, patches / 'boe-graphics/present/output/motion/rc5/0030-boe-drain.patch')
        for rev in ('0033', '0034', '0036'):
            folder = patches / ('boe-' + rev)
            if rev == '0034':
                shutil.copyfile(folder / 'Handoff.h', gop / 'Handoff.h')
            apply(display, folder / 'display.patch')
        print('PASS display source overlays and handoff')
    else:
        print('Display overlays available as source only. Use --worker to assemble them.')
    (out / 'source-0038e.json').write_text(json.dumps(
        {'version': '0038e', 'files': 75, 'display_assembled': bool(worker)}) + '\n')


def main():
    if not __debug__ or sys.version_info < (3, 11):
        raise SystemExit('Use Python 3.11+ without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='a new directory outside the checkout')
    parser.add_argument('--mirror', type=Path, help='same local mirror directory as prepare.py')
    parser.add_argument('--worker', type=Path, help='locally built and signed RC5 arm64e presenter')
    opts = parser.parse_args()
    cmd = [sys.executable, '-IB', HERE / 'prepare.py', opts.output, '--usb', '--media']
    if opts.mirror:
        cmd.extend(['--mirror', opts.mirror])
    if opts.worker:
        cmd.extend(['--display', 'rc5', '--worker', opts.worker])
    subprocess.run(cmd, check=True)
    assemble(opts.output.resolve(strict=True), opts.worker)
    print('0038E source preparation complete. No boot image, no tablet access.')


if __name__ == '__main__':
    main()
