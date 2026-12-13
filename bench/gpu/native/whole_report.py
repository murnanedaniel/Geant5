"""Collect elapsed clocks for full HepMC jobs with successful output audits."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from bank_report import copy, read


def collect(root, dest, job, audit):
    source = root / f'p3-whole-{job}'
    check = root / f'p3-wholecheck-{audit}'
    control = root / 'p3-whole-63117650'
    common = (source / 'common.sha256').read_bytes()
    assert common == (control / 'common.sha256').read_bytes()
    order = (source / 'order').read_text().splitlines()
    assert order in [['stock'], ['native', 'external'], ['external', 'native']]
    manifest = check / 'large.sha256'
    copy(manifest, dest / audit)
    for name in ['common.sha256', 'device.sha256', 'order', 'startup', 'target', 'scope', 'policy', 'setup', 'early.sha256', 'network']:
        if (source / name).is_file():
            copy(source / name, dest / job)
    for evidence in ('pools.json', 'setup.json', 'admission.json', 'forest.json'):
        if (check / evidence).is_file():
            copy(check / evidence, dest / audit)
    if '-' in audit:
        checkid, tag = audit.split('-',1)
        assert job.endswith('-'+tag)
        arm = root / f'p3-seriescheck-{checkid}/{tag}.status'
        assert int(arm.read_text()) == 0
        copy(arm, dest / audit)
    forest = (source / 'forest').is_file()
    if forest:
        stats = read(check / 'forest.json')
        assert stats['coverage']['events']==512
        if not job.endswith('-normal'):
            assert stats['branches']==read(source/'branches.json')
            copy(source/'branches.json',dest / job)
    full = (source/'full_files').is_file()
    if full:
        copy(source/'full_files',dest/job)
    gang = source / 'gang'
    if gang.exists():
        copy(gang, dest / job)
        timing = read(check / 'gang.json')
        assert timing['mode'] == gang.read_text().strip() and timing['order'] == order
        copy(check / 'gang.json', dest / audit)
        if timing['mode'] == 'staged':
            dataset, seal = timing['dataset']
            path = root / f'p3-gangdata-{dataset}'
            assert hashlib.sha256((path / 'index.json').read_bytes()).hexdigest() == seal
            copy(path / 'verified', dest / dataset)
    for engine in order:
        folder = source / engine
        clock = read(folder / 'times.json')
        assert engine == clock['engine']
        copy(folder / 'times.json', dest / job / engine)
        if gang.exists():
            for name in ('start', 'launch', 'end', 'stage', 'stage.log', 'gang.json'):
                if (folder / name).is_file():
                    copy(folder / name, dest / job / engine)
            assert clock['events'] == 512
            assert abs(timing[engine]['total_s']*1000/clock['events'] -
                       clock['startup_through_exit_ms_per_event']) < 1.e-6
        if engine == 'external':
            config = read(folder / 'configuration.json')
            assert len(config) == 4 and all(r['gpu'] and r['uses_rz_map'] for r in config)
            copy(folder / 'configuration.json', dest / job / engine)
        files = [check / engine / f'w00{i}/audit.json' for i in range(4)]
        counts = [read(f) for f in files]
        for rank, file in enumerate(files):
            row = counts[rank]
            assert row['run'] == 1032 + 2*rank and row['engine'] == engine
            assert not row['failures'] and row['readout']['events'] == clock['events']//4
            assert row['readout']['parents'] == row['readout']['daughters']
            if (source/'policy').is_file() and (source/'policy').read_text().strip()=='receipts':
                assert row[engine+'_identical']==128
                if engine=='native':
                    assert row['receipts']['events']==128
                    assert row['receipts']['retained']==job.endswith('-keep')
                    assert row['receipts']['bytes']==row['matched']*104
            if (source/'policy').is_file() and (source/'policy').read_text().strip()=='pools':
                assert row[engine+'_identical']==128
                assert read(check/'pools.json')==read(source/'pools.json')
            if gang.exists() or forest:
                assert row[engine + '_identical'] == 128
            if (source/'target').is_file() and (source/'target').read_text().strip()=='local':
                worker = folder / f'w00{rank}'
                start, end = [int((worker/name).read_text()) for name in ('copy_start','copy_end')]
                assert int((folder/'start').read_text())<start<end<int((folder/'end').read_text())
                for name in ('copy_start','copy_end'):
                    copy(worker/name, dest / job / engine / worker.name)
            if full:
                assert clock['events']==5120
                assert row[engine+'_identical']==(256 if engine=='native' else 128)
            if engine == 'stock':
                assert row['different'] == []
            copy(file, dest / audit / engine / f'w00{rank}')
        total = {k: sum(x['readout'][k] for x in counts)
                 for k in ('particles', 'tracker_and_muon_hits', 'cells', 'contributions')}
        elapsed = max(clock['last']) - min(clock['first'])
        outer = (int((folder / 'end').read_text()) - int((folder / 'start').read_text())) / 1e9
        assert abs(elapsed*1000/clock['events']-clock['ms_per_event']) < 1e-7
        assert abs(outer*1000/clock['events']-clock['startup_through_exit_ms_per_event']) < 1e-7
        yield dict(job=job, audit=audit, engine=engine, first_engine=order[0], events=clock['events'],
                   workers_per_process=clock['threads'], loop_ms=clock['ms_per_event'],
                   outer_ms=clock['startup_through_exit_ms_per_event'], cpu_ms=clock['cpu_ms_per_event'],
                   matched=sum(x['matched'] for x in counts) if engine == 'native' else '',
                   manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(), **total)


if __name__ == '__main__':
    root, dest = map(Path, sys.argv[1:3])
    pairs = [s.split('/') for s in sys.argv[3:]]
    jobs = sorted({j.split('-')[0] for pair in pairs for j in pair})
    states = subprocess.check_output(['sacct', '-n', '-X', '-P', '-o', 'JobID,State,ExitCode',
                                      '-j', ','.join(jobs)], universal_newlines=True).splitlines()
    assert set(states) == {j + '|COMPLETED|0:0' for j in jobs}
    result = [r for pair in pairs for r in collect(root, dest, *pair)]
    with (dest / 'whole.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(result[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(result)
