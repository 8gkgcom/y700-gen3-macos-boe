#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Source: BOE V3, 0017 and 0018 USB and presentation counter readers.
"""Summarize one regular local file. No device, raw log or identifiers in the report."""
import argparse
import json
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import motionlog

rules = {
    "cold": r"tb321fu usb: cold (\d+) result ([01]) state ([0-3])",
    "pm": r"tb321fu usb-host: root power (\d+) wanted (\d+) controller capabilities (\w+)",
    "connected": r"tb321fu usb-host: last connected parent (\d+) power (\d+) wanted (\d+) ports (\d+) on (\d+) cmd (\w+) sts (\w+) vote (\w+) usable (\w+)",
    "wake": r"tb321fu usb-host: wake (\d+), power (\d+) wanted (\d+), vote (\w+) device (\w+)",
    "deferred": r"tb321fu usb-host: deferred PM ([1-4]) mask ([1-3]) clamp (\w+) usable (\w+)",
    "provider": r"tb321fu usb-host: provider register (\w+) request (\w+) plane (\d+) power (\d+) wanted (\d+) polls (\d+)",
    "controller": r"tb321fu usb-host: PM plane (\d+) power (\d+) wanted (\d+) busy (\d+), ports (\d+) on (\d+), command writes (\d+) run (\d+), requests (\d+)",
    "regs": r"tb321fu usb-host: port (\w+), link \w+, woken \d+, command (\w+), status (\w+), line \d+(?: \(shut: not ours\))?, rings (\d+) (\d+) (\d+), bank fault (\w+)",
    "hid": r"BOE session: seat \w+ usb ([2576]) auto [01] root \d+ ctl (\d+) ports (\d+) devices (\d+) interfaces (\d+) hubs (\d+) hid (\d+) keyboard (\d+) mouse (\d+) drivers (\d+)",
    "returned": r"tb321fu usb-host: host mode ended, the console has the port again",
    "refused": r"tb321fu usb: host mode(?:, USB 2 only|, plug turned)?: role changed",
}
rules={k:re.compile(v+r'(?!\w)') for k,v in rules.items()}


def parse(line, both=False):
    if len(line)>4096: return None
    for name,pattern in rules.items():
        m=pattern.search(line)
        if m:
            if all(re.fullmatch(r'(?:0x[0-9a-fA-F]{1,8}|[0-9]{1,10})',v) and
                   int(v,16 if v.startswith("0x") else 10)<=0xffffffff for v in m.groups()):
                return name,[int(v,16 if v.startswith("0x") else 10) for v in m.groups()]
            return None
    if both:return motionlog.parse(line)


def summary(events):
    events=[e for e in events if not e[0].startswith('gpu.')]
    def rows(k): return [data for name,data in events if name==k]
    def high(k,n): return max((s[n] for s in rows(k)),default=None)
    latest=None
    pm=None
    if rows('deferred'):
        attempt,mask,clamp,usable=rows('deferred')[-1]
        pm=dict(attempt=attempt,clamp=clamp if mask & 1 else None,
                usable=usable if mask & 2 else None)
    if rows('connected'):
        parent,power,wanted,n,on,cmd,sts,vote,usable=rows('connected')[-1]
        latest=dict(parent=parent,power=power,wanted=wanted,ports=n,powered=on,
                    run_bit=bool(cmd&1) if cmd!=0xffffffff else None,
                    halted=bool(sts&1) if sts!=0xffffffff else None,vote=vote,usable=usable)
    return dict(events=len(events),cold_open_confirmed=any(s[1:]==[0,2] for s in rows('cold')),
                last_deferred_pm=pm,
                last_connected=latest,wake_attempt=high('wake',0),
                root_state=high('pm',0),controller_state=high('controller',1),run_writes=high('controller',7),
                running_samples=sum(bool(cmd&1 and not sts&1 and not fault and cmd!=0xffffffff and sts!=0xffffffff)
                                    for _,cmd,sts,_,_,_,fault in rows('regs')),
                register_samples=len(rows('regs')),faults=high('regs',6),
                highest_ring_events=max((sum(r[3:6]) for r in rows('regs')),default=None),
                ports=high('hid',2),devices=high('hid',3),hubs=high('hid',5),hid=high('hid',6),
                keyboard_interfaces=high('hid',7),mouse_interfaces=high('hid',8),
                together=any(all(r[i] for i in (1,2,3,4,6,7,8,9)) for r in rows('hid')),
                host_released=bool(rows('returned')),role_cancelled=bool(rows('refused')),
                physical_input_tested=False)


def read_local(f, both=False):
    events=[]
    with f.open(encoding='utf8',errors='replace') as src:
        for line in src:
            if len(line)>4096:continue
            if f.suffix=='.jsonl':
                try:
                    _,key,values=json.loads(line)
                except (ValueError,TypeError,RecursionError):
                    continue
                if type(key) is not str or type(values) is not list:continue
                if (key in rules and len(values)==rules[key].groups and
                    all(type(v) is int and 0<=v<=0xffffffff for v in values)):
                    events.append((key,values))
                elif both and key.startswith('gpu.') and motionlog.valid(key[4:],values):
                    events.append((key,values))
            elif (event:=parse(line,both)):events.append(event)
    return events


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('log', type=Path)
    a = p.parse_args()
    if not a.log.is_file() or a.log.is_symlink():
        raise SystemExit('Choose a local regular file')
    events = read_local(a.log, both=True)
    print(json.dumps(dict(usb=summary(events), gpu=motionlog.summary(events)),
                     indent=2, sort_keys=True))
