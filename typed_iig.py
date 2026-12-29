# SPDX-License-Identifier: GPL-2.0-or-later
# Source: local Linux DriverKit IIG build adapter, BOE cross-build.
"""Adapt portable DriverKit IIG to typed C++ callbacks when the Apple builtin is unavailable."""
import argparse
from pathlib import Path
fallback='#define SimpleMemberFunctionCast(cfnty, self, func) ({ union { typeof(func) memfun; cfnty cfun; } pair; pair.memfun = func; pair.cfun; })'
fixed=r'''// TB321FU: adapt a real member invocation to the IIG C callback's exact type.
#define SimpleMemberFunctionCast(cfnty, self, func) \
    static_cast<cfnty>([](OSMetaClassBase *iigTarget, auto... iigArgs) { \
        return (static_cast<__typeof__(&(self))>(iigTarget)->*(func))(iigArgs...); \
    })'''
def adapt(s):
    if fixed in s:return s
    assert s.count(fallback)==1
    return s.replace(fallback,fixed)

def adapt_tree(obj):
    if not __debug__:raise SystemExit('Do not pass -O')
    obj=Path(obj)
    assert obj.is_dir() and not obj.is_symlink()
    pending={}
    for src in obj.rglob('*.iig.cpp'):
        assert not src.is_symlink() and src.resolve().is_relative_to(obj.resolve())
        original=src.read_text()
        if fallback in original or fixed in original:
            pending[src]=(original,adapt(original))
    if len(pending)!=37:
        raise SystemExit('Unexpected generated IIG source count. Check the XNU and IIG revisions.')
    for path,(old,new) in pending.items():
        if old!=new:path.write_text(new)
    print('Verified 37 typed IIG adapters')

if __name__=='__main__':
    if not __debug__: raise SystemExit('Do not pass -O')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    if a.output.resolve().is_relative_to(Path(__file__).resolve().parent):
        raise SystemExit('Keep generated IIG files outside this repository')
    result=adapt(a.source.read_text())
    with a.output.open('x') as out:out.write(result)
