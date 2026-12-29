#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Source: BOE .184 radio packaging and standard ath12k board archive format.
# The digests below identify six stock model-level firmware files, never a unit.
import argparse, ctypes, hashlib, os, struct, subprocess as sp, tempfile
from pathlib import Path

STOCK={'bdwlan_prc_kirby.elf': '51cf071cb73ed722bf9efea81d21e0270846eb65d6d57cd129ccbfab8cabeb27',
       'regdb.bin': '4fd934da5a0be3f30694515ddca936568b9e57a9450b357e0ab4fa57f4082806',
       'amss20.bin': 'bc7b810826ae5ee9f4aa962d4e144720aaf20469951946a0a57b398ca4fdbfc3',
       'phy_ucode20.elf': '7f269130c3d0a209e5c51f54c3bf40062e582d72242bc99dc73d45f1475ca270',
       'hmtbtfw20.tlv': 'b4e7f61e7dd090e56811860a7781ff3b0ce8e87cc0480feaab34bf4f614308c5',
       'hmtnv20_Kirby_prc.bin': '513bef77998f239be1ec5e853f1a85f96f52b6d024073685f929a37011e55d4b'}
fw='EFI/UniXNU/firmware/'
prefix=fw+'Wifi/'

def pinned(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>16<<20:
        raise SystemExit('Missing local input: '+path.name)
    b=path.read_bytes()
    if hashlib.sha256(b).hexdigest()!=STOCK[path.name]:
        raise SystemExit('Wrong PRC .184 input: '+path.name)
    return b

def ie(kind,data):
    return struct.pack('<II',kind,len(data))+data+b'\0'*(-len(data)%4)
def bundle(board,reg):
    # API 2 uses the PCI bus-wide regulatory entry. The exact board has its own
    # name in the archive and is supplied as board.bin for the API 1 fallback.
    # Do not fabricate a QMI board ID or select a laptop board for this radio.
    return b'QCA-ATH12K-BOARD\0\0\0\0'+ie(0,ie(0,b'bus=pci,variant=Lenovo_TB321FU_PRC')+ie(1,board))+ie(1,ie(0,b'bus=pci')+ie(1,reg))
def items(b):
    at=0
    while at<len(b):
        tag,n=struct.unpack_from('<II',b,at)
        assert n and n<=len(b)-at-8
        yield tag,b[at+8:at+8+n]
        at+=8+((n+3)&~3)
    assert at==len(b)
def check_board(data,bdf,reg):
    assert data[:17]==b'QCA-ATH12K-BOARD\0'
    groups=list(items(data[20:]))
    assert [n for n,_ in groups]==[0,1]
    assert list(items(groups[0][1]))==[(0,b'bus=pci,variant=Lenovo_TB321FU_PRC'),(1,bdf)]
    assert list(items(groups[1][1]))==[(0,b'bus=pci'),(1,reg)]

def manifest(entries,D,R):
    wifi=D/'package/wifi'
    so=R/'wifi-format.so'
    sp.run(['clang','-Wall','-Werror','-O2','-shared','-fPIC',wifi/'Tb710fuWifiManifest.c','-o',so],check=True)
    c=ctypes.CDLL(str(so))
    check=c.tb710fu_wifi_fw_check
    check.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint64,ctypes.c_void_p]
    state=ctypes.create_string_buffer(40)
    for fn in ['amss.bin','m3.bin','board-2.bin']:
        b=entries[prefix+fn][1]
        info=ctypes.create_string_buffer(32)
        assert check(fn.encode(),b,len(b),info)==0
        assert c.tb710fu_wifi_manifest_note(state,info)==1
        assert check(fn.encode(),b'\0'*len(b),len(b),info)!=0
    assert c.tb710fu_wifi_manifest_complete(state)==1
    bad=entries[prefix+'board.bin'][1]
    assert check(b'board-2.bin',bad,len(bad),info)==4


def main():
    if not __debug__:
        raise SystemExit('Do not pass -O')
    parser=argparse.ArgumentParser(description='Offline .184 Wi-Fi and Bluetooth staging from stock model files')
    parser.add_argument('work',type=Path)
    parser.add_argument('--wifi',type=Path,required=True)
    parser.add_argument('--bt',type=Path,required=True)
    parser.add_argument('--stage',action='store_true',help='Save a private local copy after verification')
    args=parser.parse_args()
    os.umask(0o077)
    root=args.work.resolve(strict=True)
    if root.is_relative_to(Path(__file__).resolve().parent):
        raise SystemExit('Choose an external directory')
    wifi,bt=args.wifi,args.bt
    board=pinned(wifi/'bdwlan_prc_kirby.elf')
    reg=pinned(wifi/'regdb.bin')
    data={
      prefix+'amss.bin':pinned(wifi/'amss20.bin'),
      prefix+'m3.bin':pinned(wifi/'phy_ucode20.elf'),
      prefix+'board-2.bin':bundle(board,reg),prefix+'board.bin':board,prefix+'regdb.bin':reg,
      fw+'Bluetooth/hmtbtfw20.tlv':pinned(bt/'hmtbtfw20.tlv'),
      fw+'Bluetooth/hmtnv20.bin':pinned(bt/'hmtnv20_Kirby_prc.bin')}
    check_board(data[prefix+'board-2.bin'],board,reg)
    with tempfile.TemporaryDirectory() as tmp:
        manifest({k:(0o644,v) for k,v in data.items()},root/'device',Path(tmp))
    if args.stage:
        dest=root/'private-radio'
        dest.mkdir()
        (dest/'.gitignore').write_text('*\\n')
        for name,blob in data.items():
            out=dest/name
            out.parent.mkdir(parents=True,exist_ok=True)
            with out.open('xb') as h:
                h.write(blob)
    print('PASS: six stock files and local board archive. No hardware tested.')

if __name__=='__main__':
    main()
