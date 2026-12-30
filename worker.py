#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Source: local BOE arm64e presenter verification, PolCPP package checks and Mach-O headers.
"""Inspect a local thin presenter. Verifies layout and pages, not publisher identity."""
import argparse
import hashlib
from pathlib import Path
import struct


def inspect_worker(path, profile):
    if not __debug__:
        raise SystemExit("Use Python without -O")
    assert path.is_file() and not path.is_symlink() and 4096 < path.stat().st_size < 16 << 20
    b = path.read_bytes()
    magic, cpu, sub, kind, count, length = struct.unpack_from('<6I', b)
    assert (magic, cpu, sub & 0xffffff, kind) == (0xfeedfacf, 0x100000c, 2, 2)
    pos, signatures, libs, builds, chains = 32, [], [], [], 0
    for _ in range(count):
        cmd, size = struct.unpack_from('<II', b, pos)
        assert size >= 8 and pos+size <= 32+length <= len(b)
        if cmd == 29:
            signatures.append(struct.unpack_from('<II', b, pos+8))
        if cmd == 12:
            offset, = struct.unpack_from('<I', b, pos+8)
            assert offset < size
            libs.append(b[pos+offset:pos+size].split(b'\0')[0])
        if cmd == 50:
            builds.append(struct.unpack_from('<III', b, pos+8))
        if cmd == 0x80000034:
            chains += 1
        assert cmd not in (0x18 | 0x80000000, 0x1f | 0x80000000, 0x23 | 0x80000000, 0x20)
        pos += size
    expected = [b'/usr/lib/libSystem.B.dylib', b'/usr/lib/libobjc.A.dylib']
    for framework, v in [('Foundation','C'), ('IOKit','A'), ('Metal','A'), ('CoreFoundation','A')]:
        expected.append(f'/System/Library/Frameworks/{framework}.framework/Versions/{v}/{framework}'.encode())
    assert libs == expected and builds == [(1, 27<<16, 27<<16)] and chains == 1 and pos == 32+length
    (start, length), = signatures
    assert start >= pos and len(b) == start+length
    sb = b[start:]
    magic, total, count = struct.unpack_from('>III', sb)
    assert magic == 0xfade0cc0 and 12+count*8 <= total <= length
    cd, = [struct.unpack_from('>I', sb, 16+8*i)[0] for i in range(count) if struct.unpack_from('>I', sb, 12+8*i)[0] == 0]
    magic, n, _, _, offset, _, _, pages, limit = struct.unpack_from('>9I', sb, cd)
    assert magic == 0xfade0c02 and limit == start and pages == (start+4095)//4096
    assert cd+n <= total and 40 <= offset and offset+32*pages <= n
    assert sb[cd+36:cd+38] == bytes([32, 2]) and sb[cd+39] == 12
    for i in range(pages):
        at = cd+offset+i*32
        assert hashlib.sha256(b[i*4096:min(start,(i+1)*4096)]).digest() == sb[at:at+32]
    assert all(x in b[:start] for x in [b'boe_present', b'MTLCreateSystemDefaultDevice', b'dispatchThreadgroups'])
    assert profile in ('motion','direct','rc5')
    for marker in (b'boe_integer', b'BOE GPU: active', b'BOE GPU: choose', b'BOE GPU: imports'):
        assert (marker in b[:start]) == (profile != 'direct'), 'Mismatch between worker and selected profile'
    assert (b'BOE pair: import' in b[:start]) == (profile == 'rc5'), 'Wrong page-flip worker'
    return dict(arm64e=True, signature_pages=True, profile=profile,
                cdhash=hashlib.sha256(sb[cd:cd+n]).hexdigest()[:40], sha256=hashlib.sha256(b).hexdigest())


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile', choices=['direct','motion','rc5'])
    p.add_argument('executable', type=Path)
    args = p.parse_args()
    inspect_worker(args.executable, args.profile)
    print('PASS: arm64e, local dependency set, signed pages and selected presenter profile')
