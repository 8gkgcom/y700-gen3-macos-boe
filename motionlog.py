#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Source: BOE 0017/0018 boe_present_report() and the signed TB321FU worker.
"""Parse only numeric display telemetry. Never open a device or store raw lines."""
import re

PACKED = {
    1: ('aperture', 1), 2: ('pilot', 2), 3: ('stores', 2), 4: ('blocks', 3),
    5: ('frames', 5), 6: ('checks', 4), 7: ('jobs', 5), 8: ('service', 1),
    9: ('fallback', 2), 10: ('pace', 5),
}
FORMS = {
    'aperture': 'out: aperture %', 'pilot': 'out: pilot % wrong %',
    'stores': 'out: stores % compare %', 'blocks': 'blocks: bytes % check % blit %',
    'frames': 'out: staged % delta % proof % direct % bad %',
    'checks': 'out: checks % changed % directWait % directCheck %',
    'jobs': 'GPU: native % scaled % wait % write % rejected %',
    'fallback': 'GPU: fallback % wait %', 'pace': 'GPU: pace % % % % %',
    'service': 'GPU: service %', 'choose': 'GPU: choose % % % % %',
    'test': 'GPU: test % pixels % bad % us %', 'active': 'GPU: active % %',
    'imports': 'GPU: imports % %', 'mismatch': 'GPU: mismatch % %',
    'exit': 'GPU: exit %', 'return': 'GPU: return %', 'unsupported': 'GPU: tune unsupported',
    'tune_failed': 'GPU: tune fallback', 'start': 'GPU: start',
    'ready': 'GPU: ready',
    'sample': 'GPU: jobs % source % us %',
    'mapping': 'out: map % import %',
    'copies': 'perf: copies % total % late60 % late30 % wait % map % release % full %',
    'fence': 'tb321fu display: held fence checked % waited %, % ms longest % us, given up %',
    'metal': 'tb321fu gpu: metal jobs, timed % stamped %, over 8 ms % 16 ms % 33 ms % 100 ms %, longest % us, slow %',
}
LIMIT = (1 << 64) - 1
NUMBER = r'([0-9]{1,20})'
PATTERNS = {k: re.compile(r'\b' + ('' if v.startswith('tb321fu') else 'BOE ') + v.replace('%', NUMBER) + r'\s*$')
            for k, v in FORMS.items()}
WIRE = re.compile(r'\bBO7 (10|[1-9]) ' + ' '.join([NUMBER]*5) + r'\s*$')


def valid(name, values):
    if name not in FORMS or type(values) is not list or len(values) != FORMS[name].count('%'):
        return False
    if any(type(v) is not int or not 0 <= v <= LIMIT for v in values):
        return False
    if name == 'return' and values[0] > 255:
        return False
    if name in ('choose', 'test', 'mismatch') and values[0] not in (1600, 1280):
        return False
    if name == 'choose' and (values[4] > 1 or (values[4] and values[3])):
        return False
    if name in ('active', 'aperture', 'service') and max(values) > 1:
        return False
    if name == 'sample' and (not values[0] or values[1] not in (1280,1600) or max(values)>0xffffffff):
        return False
    if name == 'mapping' and (values[0]>0xffffffff or values[1]>1 or (values[0] and values[1])):
        return False
    return True


def parse(line):
    if len(line) > 4096:
        return
    m = WIRE.search(line)
    if m:
        name, count = PACKED[int(m[1])]
        values = list(map(int, m.groups()[1:]))
        if not any(values[count:]) and valid(name, values[:count]):
            return 'gpu.' + name, values[:count]
    elif 'BOE ' in line or 'tb321fu ' in line:
        for name, pattern in PATTERNS.items():
            m = pattern.search(line)
            if m:
                values = list(map(int, m.groups()))
                if valid(name, values):
                    return 'gpu.' + name, values


def avg(n, d):
    return round(n / d, 4) if d else None


def summary(events):
    # Frames, readback and source counts must originate in one ordered report.
    # The phase report precedes the same frame's acknowledgement by one job.
    last, batch, choices, tests, clean = {}, {}, {}, {}, None
    failures = incomplete = epochs = 0
    early, first, recent = {}, {}, {}
    ready = running = False
    sampled, sequence = {}, 0
    for key, values in events:
        if not key.startswith('gpu.'):
            continue
        name = key[4:]
        if not valid(name, values):
            continue
        if name == 'start':
            epochs += 1
            if ready:
                early, first, recent = {}, {}, {}
            ready = running = False
            sampled, sequence = {}, 0
            last, batch, choices, tests, clean = {}, {}, {}, {}, None
        if name == 'ready':
            ready = running = True
        # The launcher can report a return even if the worker never printed its exit.
        if name in ('exit', 'return'):
            running = False
        if name == 'sample' and running and values[0]>sequence:
            sequence, width, us = values
            stats=sampled.setdefault(str(width),dict(count=0,total_us=0,max_us=0,last_job=0))
            stats['last_job']=sequence
            stats['count']+=1
            stats['total_us']+=us
            stats['max_us']=max(stats['max_us'],us)
        if name in ('copies', 'fence', 'metal'):
            if running:
                if name in recent and any(x < y for x,y in zip(values,recent[name])):
                    first.pop(name, None)
                first.setdefault(name, values)
                recent[name] = values
            elif not ready:
                early[name] = values
        if name in ('fallback', 'mismatch', 'tune_failed') or (name == 'exit' and values[0]):
            failures += 1
        if name == 'choose':
            width, old, new, wrong, used = values
            choices[str(width)] = dict(table_us=old, integer_us=new, bad=wrong, qualified=bool(used))
        if name == 'test':
            width, pixels, wrong, us = values
            tests[str(width)] = dict(pixels=pixels, bad=wrong, us=us)
        if name == 'pace':
            if 'frames' in batch:
                incomplete += 1
            batch = {'pace': values}
        if name == 'blocks':
            if 'frames' in batch:
                incomplete += 1
            if 'blocks' in batch or 'frames' in batch:
                batch = {}
            batch['blocks'] = values
        if name == 'frames':
            if 'frames' in batch:
                batch = {}
                incomplete += 1
            batch['frames'] = values
        if name == 'checks' and 'frames' in batch:
            batch['checks'] = values
        if name == 'jobs':
            if 'frames' in batch and 'checks' in batch:
                st, delta, proof, direct, bad = batch['frames']
                checks, changed, wait, verify = batch['checks']
                native, scaled, _, _, rejected = values
                jobs = native + scaled
                if (st + proof + direct == jobs and delta <= st and
                        (not direct or (proof and changed)) and checks >= 48 * direct + changed):
                    clean = dict(native=native, scaled=scaled, staged=st, delta=delta, proof=proof, direct=direct,
                                 bad=bad, rejected=rejected, samples=checks, changed=changed,
                                 direct_mean_ms=avg(wait + verify, direct * 1000),
                                 direct_wait_us=avg(wait, direct), direct_check_us=avg(verify, direct), pace=None,
                                 staging=None)
                    if 'blocks' in batch:
                        written, check_us, blit_us = batch['blocks']
                        frame_bytes = 1600*2560*4
                        if (st-delta)*frame_bytes <= written <= st*frame_bytes and not written%64:
                            clean['staging'] = dict(bytes_written=written,
                                bytes_avoided=st*frame_bytes-written,check_us=check_us,blit_us=blit_us)
                    if 'pace' in batch:
                        n, advanced, us, total, late = batch['pace']
                        if n in (jobs, jobs-1) and max(advanced, late) <= n:
                            clean['pace'] = dict(jobs=n, earlier=advanced, lead_us=us, mean_wait_us=avg(total, n),
                                                 over_interval=late)
                else:
                    incomplete += 1
            else:
                incomplete += 1
            batch = {}
        last[name] = values
    if 'frames' in batch:
        incomplete += 1
    cache = None
    if 'imports' in last:
        hits, misses = last['imports']
        cache = dict(hits=hits, misses=misses, fraction=avg(hits, hits+misses))
    active = last.get('active')
    mapped = last.get('mapping')
    # Do not attribute a counter that straddles "ready" to the steady period.
    pre, post = {}, {}
    for k, col, label in [('metal',6,'metal_max_us'),('fence',3,'fence_max_us'),
                          ('copies',0,'copies'),('copies',2,'copies_over_16ms')]:
        if k in early:
            pre[label]=early[k][col]
    for k, col, label in [('metal',0,'timed_jobs'),('metal',3,'metal_over_16ms'),('metal',5,'metal_over_100ms'),
                          ('copies',0,'copies'),('copies',2,'copies_over_16ms'),('copies',3,'copies_over_33ms'),
                          ('fence',0,'fences_checked'),('fence',1,'fence_waits'),('fence',4,'fence_giveups')]:
        if k in first and recent[k][0] > first[k][0]:
            post[label] = recent[k][col] - first[k][col]
    return dict(starts=epochs, baseline_tests=tests, benchmark=choices,
                before_ready=pre, after_ready_deltas=post, ready_observed=ready,
                mapping=dict(result=mapped[0],imported=bool(mapped[1])) if mapped else None,
                worker_samples=sampled,exit_code=last.get('exit',[None])[0],
                launcher_return=last.get('return',[None])[0],
                integer_active=dict(native=bool(active[0]), scaled=bool(active[1])) if active else None,
                unsupported='unsupported' in last, import_sample=cache, last_coherent=clean,
                incomplete_reports=incomplete, faults_or_fallbacks=failures, interactive_fps=None)
