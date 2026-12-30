#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Source: TB321FU BOE 0017/0018 build-worker.sh, links.py and system-sdk.py.
"""Cross-build an arm64e presenter using local headers and TAPI export lists."""
import argparse
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

TRIPLE = 'arm64e-apple-macos27.0'
HERE = Path(__file__).resolve().parent


def tapi(path):
    import yaml
    return list(yaml.safe_load_all(path.read_text().replace('--- !tapi-tbd', '---')))


def exports(doc, kinds):
    for kind in kinds:
        for row in doc.get(kind, []):
            if 'arm64e-macos' in row['targets']:
                yield from row.get('symbols', [])
                yield from row.get('weak-symbols', [])
                for name in row.get('objc-classes', []):
                    yield '_OBJC_CLASS_$_'+name


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('workspace',type=Path,help='base output from prepare.py')
    p.add_argument('profile',choices=['motion','direct','rc5'])
    p.add_argument('output',type=Path,help='fresh private directory')
    p.add_argument('--sdk',type=Path,required=True,help='macOS SDK, tested header version 11.3')
    p.add_argument('--system-tbd',type=Path,required=True,help='Zig lib/libc/darwin/libSystem.tbd')
    p.add_argument('--ld64',type=Path,required=True,help='Mach-O linker from the Linux cross toolchain')
    a=p.parse_args()
    if not __debug__:
        raise SystemExit('Use Python without -O')
    ws, sdk, ld = [x.resolve(strict=True) for x in (a.workspace,a.sdk,a.ld64)]
    out=a.output.absolute()
    if out.resolve().is_relative_to(HERE):
        raise SystemExit('Keep build output outside the public repository')
    src=ws/'device/patches/boe-graphics/present/output'/('daily' if a.profile=='direct' else 'motion')/'boe-present.mm'
    if a.profile == 'rc5':
        src=ws/'worker-rc5/boe-present.mm'
    libs=['objc','Foundation','IOKit','Metal','CoreFoundation']
    system=tapi(a.system_tbd)
    mainlib=system[0]['install-name']
    assert mainlib=='/usr/lib/libSystem.B.dylib'
    links={mainlib}
    for row in system[0].get('reexported-libraries', []):
        if 'arm64e-macos' in row['targets']:
            links.update(row['libraries'])
    symbols=set(s for doc in system if doc['install-name'] in links for s in exports(doc,['exports','reexports']))
    assert '_malloc' in symbols and '_CCRandomGenerateBytes' in symbols
    os.umask(0o077)
    out.mkdir()
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tmp=Path(tmp)
        def run(*argv, data=None):
            return subprocess.run(argv,cwd=tmp,check=True,input=data,stdout=subprocess.PIPE).stdout
        run('clang++','-std=c++17','-fobjc-arc','-fno-exceptions','-fno-objc-exceptions',
            '-fno-objc-arc-exceptions','-fno-rtti','-target',TRIPLE,'-march=armv8.3-a+nosve+nosve2',
            '-isysroot',sdk,'-I',ws/'GopFramebuffer','-O2','-Wall','-Wextra','-Werror',
            '-Wno-deprecated-declarations','-c',src,'-o','worker.o')
        target=['-arch','arm64e','-platform_version','macos','27.0','27.0']
        # These short-lived import libraries provide symbol names only. Never install them.
        def stub(name, install, names, *deps):
            asm='.text\n.p2align 2\n'
            for n in sorted(names):
                if re.fullmatch(r'_[A-Za-z0-9_.$]+',n):
                    asm+='.globl "'+n+'"\n"'+n+'":\nnop\n'
            run('clang','-target',TRIPLE,'-x','assembler','-c','-','-o',name+'.o',data=asm.encode())
            run(ld,'-dylib',*target,'-install_name',install,'-o','lib'+name+'.dylib',name+'.o',*deps)
        stub('system_kernel','/usr/lib/system/libsystem_kernel.dylib',[])
        stub('System',mainlib,symbols,'libsystem_kernel.dylib')
        undefined=set(run('llvm-nm','-u','worker.o').decode().split())
        for name in libs:
            path='usr/lib/libobjc.A.tbd' if name=='objc' else f'System/Library/Frameworks/{name}.framework/{name}.tbd'
            doc=tapi(sdk/path)[0]
            wanted=undefined.intersection(exports(doc,['exports']))
            assert wanted, name
            stub(name,doc['install-name'],wanted,'libSystem.dylib')
        exe=tmp/'boe-present'
        run(ld,*target,'-fixup_chains','-adhoc_codesign','-o',exe,'worker.o',
            '-L'+str(tmp),'-lSystem',*['-l'+name for name in libs])
        runpy.run_path(str(HERE/'worker.py'))['inspect_worker'](exe,a.profile)
        os.link(exe,out/'boe-present')
    print('Verified local presenter. Use it with --worker when preparing a new workspace.')


if __name__=='__main__':
    main()
