#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Source: PolCPP lab/kernel.sh, upstream.toml, and the BOE arm64e Linux workspace.
"""Prepare a separate pinned UniXNU kernel tree. Do not use it for the UEFI build."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import shutil

common = runpy.run_path(str(Path(__file__).with_name('prepare.py')))
checkout, git, patch, check = (common[n] for n in ('checkout','git','apply','require'))
FRAMEWORK=('UniXNU/UniXNU','0c1bac3d51a3009dca1708b15a5198f4b43d057a')
AKS='2051df32d057e101848fee7ed94020df1ddce129'
METAL=('UniXNU/NativeMetal','72721e42c3b943c3dc0a0b46ad97ef3c4d8eae8a')


def linux_helpers(u):
    # Keep the changes limited to this isolated cross-build tree.
    kernel=u/'scripts/unixnu/kernel.py'
    src=kernel.read_text()
    flag=' -fptrauth-function-pointer-type-discrimination'
    marker='    build_archives(ctx, env)\n'
    check(src.count(flag)==src.count(marker)==1, 'Unexpected Linux kernel build hooks')
    hook="""    if platform.system() == 'Linux' and ctx.board['board']['name'] == 'tb321fu':
        import runpy
        runpy.run_path(str(Path(__file__).with_name('typed_iig.py')))['adapt_tree'](obj)
"""
    text=src.replace(flag,flag+' -Xclang -fptrauth-block-descriptor-pointers').replace(marker,hook+marker)
    compile(text,str(kernel),'exec')
    kernel.write_text(text)
    for name,target in [('typed_iig.py',kernel.parent/'typed_iig.py'),('patch-wrapper.sh',u/'boe-bin/patch')]:
        local=common['HERE']/name
        common['verify_patch'](local)
        check(not target.exists() and not target.is_symlink(), 'Unexpected helper in source tree')
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(local,target)
        target.chmod(0o700 if name.endswith('.sh') else 0o600)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('workspace', type=Path, help='output of prepare.py')
    p.add_argument('--linux',action='store_true',help='apply the Linux tooling changes')
    p.add_argument('--metal',action='store_true',help='prepare the paired NativeMetal source tree')
    p.add_argument('--mirror',type=Path,help='directory of offline Git mirrors named after each upstream repository')
    args=p.parse_args()
    os.umask(0o077)
    ws=args.workspace.resolve(strict=True)
    d,g=ws/'device',ws/'GopFramebuffer'
    u=ws/'UniXNU'
    check(not ws.is_relative_to(common['HERE']) and (ws/'profile.json').is_file(),'Expected prepared workspace')
    for path,src in [(d,common['DEVICE']),(g,common['GOP'])]:
        check(not path.is_symlink() and git(path,'rev-parse','HEAD')==src[1],'Unexpected local revision')
    check(not u.exists() and not u.is_symlink(),'Choose a fresh kernel workspace')
    if args.metal:
        metal=ws/'NativeMetal'
        checkout(metal,METAL,args.mirror)
        for delta in sorted((d/'patches/nativemetal').glob('*.patch')):
            patch(metal,delta)
    checkout(u,FRAMEWORK,args.mirror)
    modules={}
    for row in git(u,'ls-tree','-r','HEAD').splitlines():
        if not row.startswith('160000 commit '):
            continue
        _,_,rev,rel=row.split()
        check(re.fullmatch(r'(drivers|kits)/[A-Za-z0-9_]+',rel),'Unexpected submodule path')
        name=Path(rel).name
        url=git(u,'config','-f','.gitmodules','--get','submodule.'+rel+'.url')
        check(url=='https://github.com/UniXNU/'+name+'.git','Unexpected submodule source')
        modules[rel]=AKS if rel=='drivers/AppleKeyStoreState' else rev
    check(len(modules)==20 and modules['drivers/GopFramebuffer']==common['GOP'][1],'Unexpected dependencies')
    for rel,rev in sorted(modules.items()):
        dest=u/rel
        check(dest.resolve().is_relative_to(u) and not dest.is_symlink(),'Invalid materialization path')
        if dest.exists():
            dest.rmdir()  # Empty gitlink placeholder in the newly checked out tree only.
        name=dest.name
        print('Preparing',rel,flush=True)
        checkout(dest,('UniXNU/'+name,rev),g.parent if name=='GopFramebuffer' else args.mirror)
    if args.linux:
        local=common['HERE']/'05-linux-host.patch'
        common['verify_patch'](local)
        patch(u,local)
        linux_helpers(u)
    for name in ('ArmCpu','ArmDTPlatform','AppleKeyStoreState'):
        patch(u/'drivers'/name,d/'patches/submodules'/(name+'.patch'))
    patch(u/'drivers/Adreno740',d/'patches/adreno740/0001-display-waits-for-the-compositor.patch')
    for name in ('usb-power-and-user-ports','memory-9gib','mesa-upper-bound'):
        patch(u,d/'patches/unixnu'/(name+'.patch'))
    target=u/'drivers/GopFramebuffer'
    files=git(g,'diff','--name-only','HEAD').splitlines()
    for name in files:
        src=g/name
        check(src.is_file() and not src.is_symlink() and src.resolve().is_relative_to(g)
              and (target/name).is_file() and (target/name).resolve().is_relative_to(target),'Unexpected display file')
        shutil.copy2(src,target/name)
    check(git(target,'diff','HEAD')==git(g,'diff','HEAD'),'Display import mismatch')
    # git diff does not include the two new, untracked RC5 includes.
    if json.loads((ws/'profile.json').read_text())['display'] == 'rc5':
        for name in ('BoeFlip.h','BoeScan.inc'):
            src, dst = g/name, target/name
            check(src.is_file() and not src.is_symlink() and not dst.exists() and not dst.is_symlink(),
                  'Unexpected RC5 include')
            shutil.copyfile(src, dst)
    runpy.run_path(str(common['HERE']/'check.py'))['check_kernel_copy'](ws)
    print('Kernel sources prepared. Keep GopFramebuffer and UniXNU/drivers/GopFramebuffer in sync.')
    print('Keep this tree intact. Do not reset its submodules or apply the GOP series again.')


if __name__=='__main__':
    main()
