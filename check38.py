#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Source: BOE 0038E host suites and a minimal, non-identifying DP regression.
"""Check a fresh prepare38.py tree on the build host. No target or network I/O."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def replay(device):
    # Synthetic ages and public state words only. No private log is required.
    row = dict(usb=7, dp_rx=0, dp=1, dp_state=4, dp_notice=0xa44,
               dp_diag=0x44040d91, dp_port=0x366b, dp_trace=0x121244,
               dp_start=0x10003a73, dp_frames=0)
    events = ''.join(json.dumps(dict(row, age=t)) + '\n' for t in (100, 102))
    cmd = [sys.executable, '-IB', 'patches/boe-0038e/observe/state.py']
    lines = subprocess.check_output(cmd, input=events, text=True, cwd=device).splitlines()
    assert len(lines) == 2
    result = json.loads(lines[1])
    assert result['stage'] == 'Supply' and result['fresh_hpd']
    assert result['pin'] == 'D' and result['orientation'] == 'CC1'
    assert result['count'] == 0 and result['receiver'] == 'no-active-evidence'
    assert result['last_attempt'] == dict(reason='UsbPath', tries=3, shared_write=False,
                                          usb='Changed')
    assert 'usb_link_at_attempt' not in result
    print('PASS DP replay: HPD, Supply / UsbPath / Changed, zero frames', flush=True)


def main():
    if not __debug__ or sys.version_info < (3, 11):
        raise SystemExit('Use Python 3.11+ without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--full', action='store_true', help='also compile and run the board simulations')
    args = parser.parse_args()
    out = args.output.resolve(strict=True)
    device = out / 'device'
    driver = out / 'driver-0038e'
    meta = json.loads((out / 'source-0038e.json').read_bytes())
    expected = json.loads(Path(__file__).with_name('driver38-files.json').read_bytes())
    actual = {str(p.relative_to(driver)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in driver.rglob('*') if p.is_file()}
    if meta['version'] != '0038e' or meta['files'] != 75 or len(expected) != 75 or actual != expected:
        raise SystemExit('Driver snapshot differs from 0038E. Check against a fresh tree.')
    print('PASS 0038E driver snapshot, 75 files', flush=True)
    replay(device)
    tests = [('patches/boe-0038e/observe/test.py',),
             ('tests/usb/test-boe-monitor-hid.py',), ('tests/usb/test-boe-trace.py',),
             ('patches/boe-0033/test-start.py',), ('tests/power/test-boe-update.py',)]
    if args.full:
        tests.extend([('patches/boe-0038e/test.py',),
                      ('patches/boe-0038e/control.py', 'board'),
                      ('patches/boe-0038e/observe/idle.py', 'board'),
                      ('tests/usb/test-boe-monitor-cable.py', 'board')])
    with tempfile.TemporaryDirectory() as temp:
        for app in ('boe-panel', 'boe-location'):
            binary = str(Path(temp) / app)
            subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++17',
                            f'apps/{app}/test.cpp', '-o', binary], cwd=device, check=True)
            subprocess.run([binary], cwd=device, check=True)
            print('PASS', app, 'host logic', flush=True)
    for test in tests:
        print('Running', *test, flush=True)
        subprocess.run([sys.executable, '-IB', *test], cwd=device, check=True)
    print('PASS 0038E host checks. No hardware verdict.')


if __name__ == '__main__':
    main()
