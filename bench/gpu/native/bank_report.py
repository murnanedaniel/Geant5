"""Collect only completed 512-event matched comparisons and their native output checks."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


def read(file):
    return json.loads(file.read_text())


def copy(file, dest):
    assert 0 < file.stat().st_size <= 1000000
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / file.name
    if target.exists():
        if target.read_bytes() != file.read_bytes():
            raise ValueError("different archived evidence: " + str(target))
        return
    shutil.copyfile(file, target)


def rows(root, dest, job, audit):
    trial = root / f'p3-paired-{job}/long'
    stock = root / 'p3-paired-63113872/long'
    checks = root / f'p3-bankread-{audit}'
    assert (trial / 'stack.sha256').read_bytes() == (stock / 'stack.sha256').read_bytes()
    a, b = [(d / 'inputs').read_text().splitlines() for d in (trial, stock)]
    assert len(a) == 5 and a[:3] == b[:3] and a[3].split()[0] == b[3].split()[0]
    times = read(trial / 'times.json')
    order = trial.parent / 'order'
    reverse = order.exists() and order.read_text().strip() == 'reverse'
    assert list(times) == (['native', 'external'] if reverse else ['external', 'native'])
    config = read(trial / 'configuration.json')
    assert len(config) == 4 and all(r['gpu'] and r['uses_rz_map'] for r in config)
    for name in ['inputs', 'times.json', 'configuration.json', 'stack.sha256']:
        copy(trial / name, dest / job)
    manifest = checks / 'large.sha256'
    copy(manifest, dest / audit)
    ranks = []
    for k in range(4):
        file = checks / f'worker-{k}.json'
        ranks.append(read(file))
        copy(file, dest / audit)
        if job == '63113872':
            continue
        file = root / f'p3-edm-{audit}/edm-{k}.json'
        identity = read(file)
        assert identity['identical'] and identity['events_compared'] == 128
        assert identity['collections_compared'] == 37
        assert ranks[k]['native'] == read(root / f'p3-bankread-63113879/worker-{k}.json')['native']
        copy(file, dest / audit)
    for engine, timing in times.items():
        threads, = set(len(x) for x in timing['counts'])
        assert len(timing['counts']) == 4 and all(sum(x.values()) == 128 for x in timing['counts'])
        clocks = [read(trial / engine / f'w00{k}/bench.json') for k in range(4)]
        first = [c['first_begin_monotonic_s'] for c in clocks]
        last = [c['last_end_monotonic_s'] for c in clocks]
        wall = 1000 * (max(last) - min(first)) / 512
        assert abs(wall - timing['ms_per_event']) < 1e-7
        total = {f: sum(r[engine][f] for r in ranks) for f in ['cells', 'particles', 'contributions']}
        yield dict(job=job, audit=audit, engine=engine, first_engine=next(iter(times)), threads=threads,
                   node_ms=wall, start_spread_ms=1000 * (max(first) - min(first)),
                   finish_spread_ms=1000 * (max(last) - min(last)),
                   cpu_ms_per_event=1000 * sum(r['event_loop_process_cpu_s'] for r in clocks) / 512,
                   matched=sum(r[engine]['matched'] for r in ranks) if engine == 'native' else '',
                   manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(), **total)


if __name__ == '__main__':
    root, dest = map(Path, sys.argv[1:3])
    pairs = [s.split('/') for s in sys.argv[3:]]
    ids = [j for pair in pairs for j in pair]
    states = subprocess.check_output(['sacct', '-n', '-X', '-P', '-o', 'JobID,State,ExitCode',
                                      '-j', ','.join(ids)], universal_newlines=True).splitlines()
    assert set(states) == {j + '|COMPLETED|0:0' for j in ids}
    result = [row for pair in pairs for row in rows(root, dest, *pair)]
    with (dest / 'long.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(result[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(result)
