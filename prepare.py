#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Source: PolCPP TB321FU 7p device, BOE .184 board and GPU build sequence.
"""Reconstruct editable source trees in a new directory. No tablet access."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DEVICE = ('PolCPP/unixnu-y700-gen3', '265d634c6de8aa8bb0a8d532add8c2372806d8cd')
GOP = ('UniXNU/GopFramebuffer', 'b0d812d578efa2acb005b66f73168891719af09a')
UFS = ('UniXNU/ShengUfs', '99d8bcd3e43dd24fc3c8437c67b5d4cc71ab94d0')
CORE = ['01-board-touch.patch', '02-display.patch', '03-audio-input.patch', '06-display-rc5.patch', '08-desktop-capacity.patch']
USB = '04-usb-experimental.patch'


def require(test, message):
    if not test:
        raise SystemExit(message)


def run(*cmd, cwd=None):
    subprocess.run(cmd, check=True, cwd=cwd)


def git(root, *args):
    cmd = ['git', '-C', root, '-c', 'core.autocrlf=false', '-c', 'core.hooksPath=/dev/null', *args]
    return subprocess.check_output(cmd).decode().strip()


def checkout(dest, source, mirror=None):
    project, rev = source
    url = 'https://github.com/' + project + '.git'
    if mirror is not None:
        url = (mirror / project.split('/')[-1]).resolve(strict=True)
    dest.mkdir()
    git(dest, 'init', '--quiet')
    git(dest, 'fetch', '--quiet', '--no-tags', '--depth=1', str(url), rev)
    require(git(dest, 'rev-parse', 'FETCH_HEAD') == rev, 'Unexpected upstream revision')
    git(dest, 'checkout', '--quiet', '--detach', rev)
    require(git(dest, 'rev-parse', 'HEAD') == rev, 'Wrong checkout')


def apply(root, path):
    path = path.resolve(strict=True)
    git(root, 'apply', '--whitespace=nowarn', '--check', path)
    git(root, 'apply', '--whitespace=nowarn', path)
    git(root, 'apply', '--whitespace=nowarn', '--reverse', '--check', path)


def verify_patch(path):
    table = (HERE / 'SHA256SUMS').read_text(encoding='utf-8').splitlines()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    require(table.count(digest + '  ' + path.name) == 1, 'Check the source file: ' + path.name)


def stage_device(device, usb, media=False):
    for name in CORE + ([USB] if usb else []) + (['07-audio-keys.patch'] if media else []):
        verify_patch(HERE / name)
        apply(device, HERE / name)


def stage_gop(device, gop):
    # The combined submodule patch already contains the changes through 0009.
    apply(gop, device / 'patches/submodules/GopFramebuffer.patch')
    for number in range(10, 14):
        path, = (device / 'patches/gopframebuffer').glob(f'{number:04d}-*.patch')
        apply(gop, path)


def tiles(device, gop):
    opt = device / 'patches/boe-graphics'
    apply(gop, opt / '0014-boe-tiles.patch')
    apply(device, opt / 'boe-metrics.patch')


def present(device, gop, digest, temp):
    # Always bind 0015 to the locally verified final worker, never to another device.
    src = device / 'patches/boe-graphics/present'
    data = (src / '0015-boe-present.patch.in').read_text()
    require(len(digest) == 20 and data.count('@PIN@') == 1, 'Presenter identity required')
    pin = ','.join('0x%02x' % x for x in digest)
    local = temp / '0015-local.patch'
    local.write_text(data.replace('@PIN@', pin))
    apply(gop, local)
    apply(device, src / 'boe-service.patch')
    apply(gop, src / '0016-boe-write-diff.patch')
    apply(gop, src / 'output/0017-boe-output.patch')
    apply(device, src / 'output/boe-output-service.patch')
    return src / 'output/motion'


def motion(motion_dir, gop, info, temp):
    # The 0017 stage above already uses the final worker. No earlier signature is needed.
    before, after = temp / 'before', temp / 'after'
    before.mkdir()
    after.mkdir()
    files = ('NativeGOPPresenter.cpp', 'NativeLegacyDisplay.cpp', 'NativeLegacyRequest.h')
    for name in files:
        shutil.copyfile(gop / name, before / name)
    meta = temp / 'worker.json'
    meta.write_text(json.dumps(info))
    patch = temp / '0018-local.patch'
    run(sys.executable, '-IB', motion_dir / 'make-motion.py', before, after, meta, meta, patch)
    apply(gop, patch)
    for name in files:
        require((gop / name).read_bytes() == (after / name).read_bytes(), '0018 did not round-trip')
    apply(gop, motion_dir / '0019-boe-shadow.patch')
    return before


def rc5_worker(device, destination):
    # Keep the 0019 sources intact for comparisons. Only contains public source.
    base = device / 'patches/boe-graphics/present/output/motion'
    patches = base / 'rc5'
    destination.mkdir()
    git(destination, 'init', '--quiet')
    for name in ('BoeMotion.h', 'boe-present.mm'):
        shutil.copyfile(base / name, destination / name)
    for name in ('0025-boe-order', '0025-rc4-ahead', '0025-rc5-worker'):
        apply(destination, patches / (name + '.patch'))
    shutil.copyfile(patches / 'BoeFlipRoute.h', destination / 'BoeFlipRoute.h')


def rc5_display(motion_dir, gop):
    src = motion_dir / 'rc5'
    for name in ('0020-boe-scale', '0023-boe-rejoin', '0024-boe-late',
                 '0025-boe-sync', '0025-rc4-cadence', '0025-rc5-flip'):
        apply(gop, src / (name + '.patch'))
    for name in ('BoeFlip.h', 'BoeScan.inc'):
        require(not (gop / name).exists(), 'Unexpected file in display sources')
        shutil.copyfile(src / name, gop / name)


def main():
    require(__debug__ and sys.version_info >= (3, 11), 'Use Python 3.11+ without -O')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path, help='new directory OUT, not an existing tree')
    p.add_argument('--mirror', type=Path, help='offline Git mirrors named unixnu-y700-gen3 and GopFramebuffer')
    p.add_argument('--media', action='store_true', help='include 0025 audio, buttons and backlight changes')
    p.add_argument('--usb', action='store_true', help='include experimental system-wide PM and USB changes')
    p.add_argument('--display', choices=['cpu','tiles','direct','motion','rc5'], default='cpu')
    p.add_argument('--worker', type=Path, help='locally built and signed arm64e boe-present executable')
    a = p.parse_args()
    advanced = a.display in ('direct','motion','rc5')
    require(advanced == bool(a.worker), 'Select --worker for direct, motion or rc5 only')
    out = a.output.expanduser().absolute()
    require(not out.exists() and not out.is_symlink(), 'Choose a new output directory')
    require(not out.resolve().is_relative_to(HERE), 'Keep local builds outside the public repository')
    os.umask(0o077)
    out.mkdir(parents=True)
    device, gop = out / 'device', out / 'GopFramebuffer'
    checkout(device, DEVICE, a.mirror)
    checkout(gop, GOP, a.mirror)
    stage_device(device, a.usb, a.media)
    rc5_worker(device, out / 'worker-rc5')
    stage_gop(device, gop)
    if a.display != 'cpu':
        tiles(device, gop)
    if advanced:
        import runpy
        worker = runpy.run_path(str(HERE / 'worker.py'))
        info = worker['inspect_worker'](a.worker, a.display)
        with tempfile.TemporaryDirectory(dir=out) as work:
            tmp = Path(work)
            code = bytes.fromhex(info['cdhash'])
            src = present(device, gop, code, tmp)
            if a.display in ('motion','rc5'):
                before = motion(src, gop, info, tmp)
                shutil.copytree(before, out / 'baseline-0017')
                if a.display == 'rc5':
                    rc5_display(src, gop)
        (out / 'worker.local.json').write_text(json.dumps(info, indent=2)+'\n')
    (out / 'profile.json').write_text(json.dumps(dict(display=a.display, usb=a.usb, media=a.media), indent=2)+'\n')
    print('Source ready:', out)
    print('No images were built. Storage is unbound. USB experimental:', a.usb)


if __name__ == '__main__':
    main()
