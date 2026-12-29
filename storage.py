#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Source: TB321FU BOE exclusive root selector, UEFI GPT, UniXNU/ShengUfs RootLayout.h.
# Copyright (c) 2026, blu-sharky. See BSD-2-Clause.txt for ShengUfs.
"""Offline, optional exclusive-layout source generator. Never opens block devices.
The output binds private data to a kernel build. Do not publish it.
"""
from pathlib import Path
import argparse
import difflib
import hashlib
import os
import runpy
import struct
import tempfile
import zlib

common = runpy.run_path(str(Path(__file__).with_name('prepare.py')))
check, git = common['require'], common['git']
BLOCK = 4096


def header(raw):
    check(len(raw) == BLOCK and raw[:8] == b'EFI PART', 'Bad GPT header')
    revision, size, crc, reserved = struct.unpack_from('<IIII', raw, 8)
    check((revision,size,reserved)==(65536,92,0), 'Unexpected GPT structure')
    check(zlib.crc32(raw[:16]+bytes(4)+raw[20:size]) == crc, 'GPT header CRC')
    here, other, first, last, uuid, lba, count, stride, table_crc = struct.unpack_from('<QQQQ16sQIII',raw,24)
    check((count,stride)==(32,128) and uuid!=bytes(16), 'Unknown GPT entry layout')
    return here, other, first, last, uuid, lba, crc, table_crc


def layout(buf):
    check(len(buf)==4*BLOCK, 'Expected four canonical GPT blocks')
    primary, entries, copy, secondary = (buf[i:i+BLOCK] for i in range(0,len(buf),BLOCK))
    here, backup, first, last, uuid, lba, hcrc, ecrc = header(primary)
    alt, orig, lo, hi, disk, mirror, _, crc = header(secondary)
    check((here,lba,first)==(1,2,6) and (alt,orig,lo,hi,disk,crc)==(backup,1,first,last,uuid,ecrc),
          'Unexpected or disagreeing GPTs')
    check(220<<30 <= (backup+1)*BLOCK <= 245<<30 and last+5==backup and mirror==last+1,
          'Unexpected 256 GB LUN geometry')
    check(entries==copy and zlib.crc32(entries)==ecrc,'Entry mirror or CRC mismatch')
    spans, ids, names = [], set(), set()
    owner=None
    for i in range(32):
        e=entries[i*128:(i+1)*128]
        if e[:16]==bytes(16):
            continue
        a,b=struct.unpack_from('<QQ',e,32)
        check(first<=a<=b<=last and all(b<x or a>y for x,y in spans),'Invalid or overlapping partition')
        name=e[56:].decode('utf-16le').split('\0')[0]
        check(name and name.casefold() not in names and e[16:32] not in ids and e[16:32]!=bytes(16),
              'Ambiguous partition')
        check(name.casefold() not in ('unixnu','unixnu_ext'),'Split layouts are out of scope')
        if name=='userdata':
            check(i==15 and b==last and (b-a+1)*BLOCK>200<<30,'Unexpected userdata layout')
            owner=a
        spans.append((a,b))
        names.add(name.casefold())
        ids.add(e[16:32])
    check(owner is not None and len(spans)>=16,'Missing complete dedicated layout')
    return dict(first=first,last=last,start=owner,backup=backup,hcrc=hcrc,ecrc=ecrc)


def manifest(b, length, room):
    check(len(b)==BLOCK and b[:8]==b'SHNGROOT' and hashlib.sha256(b[:-32]).digest()==b[-32:],
          'Root manifest magic or digest mismatch')
    version,count,size=struct.unpack_from('<IIQ',b,8)
    check(version==2 and count==6 and size==length and size%BLOCK==0 and size+(32<<20)<room,
          'Root image does not fit the exclusive profile')
    spans, names, windows = [],set(),0
    for i in range(count):
        x=b[24+128*i:24+128*(i+1)]
        label,sep,_=x[:32].partition(b'\0')
        check(label and sep and label not in names and all(32<=v<127 for v in label),'Bad manifest label')
        start,n,unit,flags=struct.unpack_from('<QQII',x,32)
        end=start+((n+4095)//4096)*4096
        check((unit,flags) in ((512,1),(4096,3)) and n and not n%unit and start>=BLOCK
              and not start%BLOCK and end<=size and all(end<=lo or start>=hi for lo,hi in spans),
              'Unsafe root extent')
        names.add(label)
        spans.append((start,end))
        windows+=int(flags==1)
    check(windows==3, 'Expected three windows and three objects')
    return b[-32:]


def change(text,src,dst):
    check(text.count(src)==1,'Unexpected upstream source')
    return text.replace(src,dst)


def render(device, source, out, g, digest, length):
    # Same exclusive guard as the BOE experiment. All pins come from local input.
    before=(source/'RootLayout.h').read_text()
    entry='''#if defined(TB321FU_BOE_EXCLUSIVE)
  static const char wanted[] = "userdata";
  const uint8_t *owner = gScratch + 15 * 128;
  if (backup != %(backup)dULL || first != %(first)d || last != %(last)dULL || entriesLba != 2 ||
      count != 32 || entriesCrc != 0x%(ecrc)08xU || layout->gptHeaderCrc != 0x%(hcrc)08xU ||
      !rootEntryUsed (owner) || le64 (owner + 32) != %(start)d || le64 (owner + 40) != %(last)d) {
    *why = "BOE256: unexpected primary GPT";
    return false;
  }
  for (unsigned i = 0; i < sizeof (wanted); ++i) {
    if (owner[56 + i*2] != wanted[i] || owner[57 + i*2]) {
      *why = "BOE256: not the dedicated userdata";
      return false;
    }
  }
#else
  static const char wanted[] = "unixnu";
#endif'''%g
    extra='''#if defined(TB321FU_BOE_EXCLUSIVE)
  static const uint8_t rootPin[32] = { %s };
  if (layout->userdataFirst != %d || layout->userdataLast != %d ||
      le64 (gScratch + 16) != %dULL || memcmp (gScratch + 4064, rootPin, 32)) {
    *why = "BOE256: wrong root";
    return false;
  }
#endif
'''%(', '.join('0x%02x'%i for i in digest),g['start'],g['last'],length)
    modified=change(before,'  static const char wanted[] = "userdata";',entry)
    modified=change(modified,'  layout->magic0 =',extra+'  layout->magic0 =')
    delta='diff --git a/RootLayout.h b/RootLayout.h\n'+''.join(difflib.unified_diff(
          before.splitlines(True),modified.splitlines(True),'a/RootLayout.h','b/RootLayout.h'))
    name='patches/ufs/0005-tb321fu-unixnu-partition.patch'
    old=(device/name).read_text()
    targets={name:delta+old[old.index('diff --git a/tests/'):]}
    name='scripts/build-tb321fu-source-storage.py'
    script=change((device/name).read_text(),"'RootLayout.h': {'lines': ((108, 108),)}",
                  "'RootLayout.h': {'lines': ((108, 108),), 'after': (153,)}")
    script=change(script,"flags = ['-DNATIVE_UFS_SOURCE_API=1',",
                  "flags = ['-DTB321FU_BOE_EXCLUSIVE=1', '-DNATIVE_UFS_SOURCE_API=1',")
    script=change(script,"# 256 GB unit: macOS owns the partition named unixnu, never Android's userdata. Only the name line may change.",
                  '# Private exclusive profile, require both GPT and local root pins.')
    targets[name]=script
    name='patches/ramblock/0003-tb321fu-data-extension.patch'
    targets[name]=change((device/name).read_text(),'+    dataExtra=persist::kDataExtraPages;',
                         '+    dataExtra=0;  // BOE: single validated userdata, no unixnu_ext.')
    for rel,text in targets.items():
        dst=out/rel
        dst.parent.mkdir(parents=True,exist_ok=True)
        dst.write_text(text)
        dst.chmod(0o700 if rel.endswith('.py') else 0o600)


def resolve_regular(p):
    check(p.is_file() and not p.is_symlink(),'Use a regular, local file')
    return p.resolve(strict=True)


def validate_cpp(device, source, overlay, gpt, root, start):
    for item in (device/'patches/ufs/series').read_text().splitlines():
        name=item.strip()
        if not name or name.startswith('#'):
            continue
        check(Path(name).name==name, 'Unexpected patch name')
        delta=overlay/'patches/ufs'/name
        common['apply'](source,delta if delta.exists() else device/'patches/ufs'/name)
    fixture=(source/'tests/RootLayout.cpp').read_text()
    fixture=fixture[:fixture.index('static void checksums()')]+r'''
int main(int argc,char **argv) {
  assert(argc==3);
  std::ifstream g(argv[1],std::ios::binary),r(argv[2],std::ios::binary);
  g.read((char*)header,4096);g.read((char*)entries,4096);
  r.read((char*)manifest,4096);assert(g && r);userdata=%d;
  RootLayout layout={};const char *why=nullptr;
  auto pass = [&]{ return findRootLayout(&layout,&why) && layout.manifestStatus==0; };
  assert(pass() && layout.userdataFirst==userdata && !layout.extensionFirst && !layout.extensionLast);
  auto crc=[] { put32(header+88,rootCrc32(entries,4096)); put32(header+16,rootCrc32(header,92,true)); };
  entries[15*128+56]^=1;crc();assert(!pass());entries[15*128+56]^=1;crc();
  entries[15*128+32]^=1;crc();assert(!pass());entries[15*128+32]^=1;crc();
  header[32]^=1;crc();assert(!pass());header[32]^=1;crc();
  manifest[4095]^=1;assert(!pass());manifest[4095]^=1;
  manifest[100]^=1;assert(!pass());manifest[100]^=1;
  manifest[100]^=1;SHA256(manifest,4064,manifest+4064);assert(!pass());
  memset(manifest,0,4096);assert(!pass());
}
'''%start
    (source/'tests/Boe.cpp').write_text(fixture)
    common['run']('clang++','-std=c++20','-DTB321FU_BOE_EXCLUSIVE=1','-fsanitize=address,undefined',
                  '-fno-sanitize-recover=all','tests/Boe.cpp','-lcrypto','-o','check-layout',cwd=source)
    common['run'](source/'check-layout',gpt,root,cwd=source)


def generate(work, gpt, root, mirror=None):
    check(__debug__, 'Do not pass -O')
    work=work.resolve(strict=True)
    device=work/'device'
    check(not work.is_relative_to(common['HERE']) and not device.is_symlink(),'Keep private builds outside the public repository')
    check(git(device,'rev-parse','HEAD')==common['DEVICE'][1],'Unexpected device revision')
    gpt,root=resolve_regular(gpt),resolve_regular(root)
    check(gpt.stat().st_size==4*BLOCK,'Expected two headers and two entry arrays')
    table=gpt.read_bytes()
    g=layout(table)
    size=root.stat().st_size
    with root.open('rb') as f:
        first=f.read(BLOCK)
    digest=manifest(first,size,(g['last']+1-g['start'])*BLOCK)
    dest=work/'private-storage'
    check(not dest.exists() and not dest.is_symlink(),'Private output already exists')
    with tempfile.TemporaryDirectory(dir=work) as t:
        staging=Path(t)
        source=staging/'ShengUfs'
        common['checkout'](source,common['UFS'],mirror)
        overlay=staging/'overlay'
        render(device,source,overlay,g,digest,size)
        validate_cpp(device,source,overlay,gpt,root,g['start'])
        with root.open('rb') as f:
            check(first==f.read(BLOCK) and size==root.stat().st_size and table==gpt.read_bytes(),
                  'Inputs changed while validating')
        (overlay/'.gitignore').write_text('*\n')
        check(not dest.exists() and not dest.is_symlink(),'Output changed')
        overlay.rename(dest)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('workspace',type=Path)
    p.add_argument('--gpt',type=Path,required=True,help='four offline 4096-byte blocks, see BUILD.md')
    p.add_argument('--root',type=Path,required=True,help='local SHNGROOT image, manifest read only')
    p.add_argument('--mirror',type=Path,help='optional Git mirror parent containing ShengUfs')
    args=p.parse_args()
    os.umask(0o077)
    generate(args.workspace,args.gpt,args.root,args.mirror)
    print('PASS: mirrored GPT, root manifest and seven rejection cases. Private overlay only, no device access.')
    print('Payload data and the live tablet are NOT verified. Keep private-storage out of version control.')
