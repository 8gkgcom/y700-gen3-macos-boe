#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Source: BOE 0017/0019 reports and Tb321fuUsbHost.cpp. Synthetic data only.
"""Regression tests for delayed PM, staged writes and sparse worker counters."""
import json
from pathlib import Path
import runpy
import unittest

api=runpy.run_path(str(Path(__file__).resolve().with_name('counters.py')))
motion=api['motionlog']


def summary(lines):
    events=[x for line in lines if (x:=api['parse'](line,True))]
    return api['summary'](events),motion.summary(events)


class CounterTests(unittest.TestCase):
    def test_delayed_pm(self):
        usb,_=summary([
            'tb321fu usb-host: deferred PM 1 mask 3 clamp 0 usable 0x123',
            'tb321fu usb-host: deferred PM 2 mask 2 clamp 0 usable 0',
            'tb321fu usb-host: last connected parent 1 power 0 wanted 0 ports 0 on 0 cmd 0xffffffff sts 0xffffffff vote 0 usable 0',
            'tb321fu usb: host mode, plug turned: role changed'])
        self.assertEqual(usb['last_deferred_pm'],dict(attempt=2,clamp=None,usable=0))
        self.assertIsNone(usb['last_connected']['halted'])
        self.assertIsNone(usb['last_connected']['run_bit'])
        self.assertIsNone(usb['wake_attempt'])
        self.assertFalse(usb['physical_input_tested'])
        self.assertTrue(usb['role_cancelled'])

    def test_samples(self):
        _,gpu=summary(['BOE GPU: start','BOE out: map 0 import 1','BOE GPU: ready',
            'BOE GPU: jobs 1 source 1600 us 1800','BOE GPU: jobs 1 source 1600 us 1800',
            'BOE GPU: jobs 64 source 1280 us 2900','BOE GPU: jobs 65 source 1000 us 413',
            'BOE GPU: jobs 128 source 1600 us 2400','BOE GPU: exit 0',
            'BOE GPU: jobs 192 source 1600 us 2000'])
        self.assertTrue(gpu['mapping']['imported'])
        self.assertEqual(gpu['worker_samples']['1600'],dict(count=2,total_us=4200,max_us=2400,last_job=128))
        self.assertEqual(gpu['worker_samples']['1280']['count'],1)
        self.assertEqual(gpu['exit_code'],0)
        self.assertIsNone(gpu['interactive_fps'])

    def test_traffic(self):
        rows=['BO7 10 3 1 32 300 0','BO7 4 16384064 9 16 0 0',
            'BO7 5 2 1 1 1 0','BO7 6 97 1 900 100 0','BO7 7 4 0 1100 111 0']
        _,gpu=summary(rows)
        last=gpu['last_coherent']
        self.assertEqual(last['staging'],dict(bytes_written=16384064,bytes_avoided=16383936,check_us=9,blit_us=16))
        self.assertEqual(last['pace']['jobs'],3)
        self.assertEqual(last['direct_mean_ms'],1)
        _,gpu=summary(rows[1:3]+rows[1:])
        self.assertEqual(gpu['incomplete_reports'],1)
        self.assertIsNone(gpu['last_coherent']['pace'])
        _,gpu=summary(['BO7 4 999999999 4 10 0 0']+rows[2:])
        self.assertIsNone(gpu['last_coherent']['staging'])
        _,gpu=summary(rows[:3])
        self.assertIsNone(gpu['last_coherent'])
        self.assertEqual(gpu['incomplete_reports'],1)

    def test_launcher_return_without_exit(self):
        def copies(n):
            return f'BOE perf: copies {n} total {n} late60 0 late30 0 wait 0 map 0 release 0 full 0'
        rows=['BOE GPU: start','BOE GPU: ready',copies(10),copies(12),'BOE GPU: return 137',
              copies(23),'BOE GPU: jobs 64 source 1280 us 500']
        _,gpu=summary(rows)
        self.assertEqual(gpu['after_ready_deltas']['copies'],2)
        self.assertFalse(gpu['worker_samples'])
        self.assertIsNone(gpu['exit_code'])
        self.assertEqual(gpu['launcher_return'],137)

    def test_launcher_status(self):
        _,gpu=summary(['BOE GPU: return 80'])
        self.assertEqual((gpu['starts'],gpu['launcher_return'],gpu['faults_or_fallbacks']),(0,80,0))
        _,gpu=summary(['BOE GPU: start','BOE GPU: exit 2','BOE GPU: return 2'])
        self.assertEqual((gpu['exit_code'],gpu['launcher_return'],gpu['faults_or_fallbacks']),(2,2,1))
        self.assertIsNone(motion.parse('BOE GPU: return 256'))

    def test_restart(self):
        markers=['BOE GPU: start','BOE GPU: ready','BOE GPU: jobs 8 source 1600 us 1700',
            'BOE GPU: exit 2','BOE GPU: return 2','BOE GPU: start','BOE GPU: ready','BOE GPU: jobs 1 source 1280 us 500']
        _,gpu=summary(markers)
        self.assertEqual(gpu['starts'],2)
        self.assertNotIn('1600',gpu['worker_samples'])
        self.assertIsNone(gpu['exit_code'])
        self.assertIsNone(gpu['launcher_return'])
        self.assertEqual(gpu['worker_samples']['1280']['last_job'],1)

    def test_unrelated_or_invalid(self):
        usb,gpu=summary(['BOE out: map 1 import 1','BOE GPU: ready INVALID_MARKER',
            'BOE GPU: jobs 1 source 1600 us -1','BO7 4 1 2 3 4 5',
            'tb321fu usb-host: deferred PM 8 mask 1 clamp 0 usable 1','INVALID_MARKER'])
        self.assertFalse(gpu['ready_observed'])
        self.assertIsNone(gpu['mapping'])
        self.assertFalse(usb['events'])
        self.assertNotIn('INVALID_MARKER',json.dumps([usb,gpu]))


if __name__=='__main__':
    unittest.main()
