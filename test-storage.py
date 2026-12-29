#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Exercise the parser with tiny invented inputs. These cannot boot a tablet."""
from pathlib import Path
import hashlib
import runpy
import struct
import unittest
import zlib

helper = runpy.run_path(str(Path(__file__).with_name('storage.py')))
layout, manifest = helper['layout'], helper['manifest']
block = 4096


def gpt(label='userdata', offset=1000, capacity=230):
    backup = (capacity << 30)//block - 1
    last = backup - 5
    parts = bytearray(block)
    for i in range(16):
        name = label if i==15 else 'test'+str(i)
        a,b = (offset,last) if i==15 else (6+2*i,7+2*i)
        struct.pack_into('<16s16sQQQ72s', parts, i*128, b'example',
                         bytes([i+1])*16, a,b,0,name.encode('utf-16le'))
    def head(here, other, table):
        raw = bytearray(block)
        struct.pack_into('<8sIIIIQQQQ16sQIII', raw,0,b'EFI PART',65536,92,0,0,
                         here,other,6,last,b'example',table,32,128,zlib.crc32(parts))
        struct.pack_into('<I',raw,16,zlib.crc32(raw[:92]))
        return raw
    return bytes(head(1,backup,2) + parts + parts + head(backup,1,last+1))


def root(shift=0):
    raw = bytearray(block)
    struct.pack_into('<8sIIQ',raw,0,b'SHNGROOT',2,6,7*block)
    for i in range(6):
        struct.pack_into('<32sQQII',raw,24+128*i,('test'+str(i)).encode(),
                         (i+1)*block + (shift if i==5 else 0),block,
                         512 if i<3 else 4096, 1 if i<3 else 3)
    raw[-32:] = hashlib.sha256(raw[:-32]).digest()
    return bytes(raw)


class LayoutTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(layout(gpt())['start'],1000)
        self.assertEqual(manifest(root(),7*block,220 << 30),root()[-32:])

    def test_geometry(self):
        for bad in (gpt('unixnu'),gpt('unixnu_ext'),gpt('test0'),gpt(offset=6),
                    gpt(capacity=460),gpt()[:-1]):
            with self.assertRaises(SystemExit):
                layout(bad)

    def test_mirrors(self):
        for pos in [0,16,block+56,2*block+56,3*block+16]:
            raw=bytearray(gpt())
            raw[pos]^=1
            with self.assertRaises(SystemExit):
                layout(bytes(raw))

    def test_root(self):
        for buf in (root(-block),root(1),root(block),root()[:-1],bytes(block)):
            with self.assertRaises(SystemExit):
                manifest(buf,7*block,220 << 30)
        with self.assertRaises(SystemExit):
            manifest(root(),7*block,7*block)


if __name__ == '__main__':
    unittest.main()
