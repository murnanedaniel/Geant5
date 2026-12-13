"""Elapsed wall time for the full golden event across simultaneous DD4hep processes."""
from pathlib import Path
import json
import re
import sys

from external_config import inspect

root, engine = Path(sys.argv[1]), sys.argv[2]
threads, per = map(int, sys.argv[3:])
folder = root / engine
first_run = int((root / 'first_run').read_text())
assert first_run in (1032, 1040)
begins, ends, cpu, keys, devices = [], [], [], set(), set()
for rank in range(4):
    log = (folder / f'w{rank}.log').read_text()
    w = folder / f'w00{rank}'
    bench = json.loads((w / 'bench.json').read_text())
    assert (w / 'edm4hep.root').stat().st_size > 0
    assert 'G5_DDSIM_DONE rc=0' in log and f'events={per} threads={threads}' in log
    assert not any(err in log for err in ('Fatal Exception', 'error@', 'FATAL', 'nan [mm]'))
    assert 'G5_LIBS geant4=/tmp/g5install/bo-pgo3-g4/lib dd4hep=/tmp/g5install/bo-pgo3-dd4hepmt/lib' in log
    assert 'deep_MeV=0.3,0.3,0.3,0.3 factor=1 on=1' in log
    assert 'G5_READOUT window_ns=25 ' in log and 'lost_links=0' in log
    assert sorted(r['event'] for r in bench['events']) == list(range(per))
    assert len(set(r['thread'] for r in bench['events'])) == threads
    begins.append(bench['first_begin_monotonic_s'])
    ends.append(bench['last_end_monotonic_s'])
    cpu.append(bench['event_loop_process_cpu_s'])
    if engine == 'external' and (root / 'scope').read_text().strip() == 'early':
        assert 'G5_PLATES_READY thread=-1 counts=96,72' in log
        assert 'Region NOT found in store' not in log
        opts = (w / 'engine-options.txt').read_text().splitlines()
        regions = [opts[j+1] for j, x in enumerate(opts) if x == '--celer-region']
        assert regions == ['ECalBarrelRegion', 'ECalEndcapRegion', 'HCalBarrelRegion',
                           'HCalEndcapRegion', 'G5AbsorberECal', 'G5AbsorberHCal']
    if engine == 'native':
        assert log.count('G5_ASYNC_SERVICE enabled=1') == 1
        startup = (root / 'startup').read_text().strip()
        marks = re.findall(r'G5_SERVICE_START begin=([0-9.]+) ready=([0-9.]+)', log)
        assert len(marks) == int(startup == 'overlap')
        if marks:
            begin, ready = map(float, marks[0])
            assert begin < ready <= begins[-1]
        assert log.count('G5_RESUME_TRUTH recovered=') == per
        assert not re.search(r'G5_RESUME_TRUTH .*pending=[1-9]', log)
        buses = re.findall(r'G5_NATIVE_DEVICE pci=(\d+)', log)
        lanes=2
        if (root/'policy').read_text().strip()=='pools':
            lanes=int(root.name.rsplit('-g',1)[1])
            assert lanes in (2,3,4)
        assert len(buses) == lanes and len(set(buses))==1
        devices.add(buses[0])
        for line in log.splitlines():
            if 'G5_LIVE ' not in line:
                continue
            x = dict(f.split('=', 1) for f in line.split('G5_LIVE ', 1)[1].split())
            key = int(x['key'])
            assert int(x['event']) in range(per)
            assert key >> 16 == first_run + 2*rank and (key & 65535) == int(x['event']), (rank, key)
            assert key not in keys and float(x['max_residual']) < 1e-7
            keys.add(key)
if engine == 'native':
    assert len(devices) == 4 and len(keys) == 4 * per
if engine == 'external':
    (folder/'configuration.json').write_text(json.dumps(inspect(folder), indent=2)+'\n')
outer = (int((folder/'end').read_text()) - int((folder/'start').read_text())) / 1e9
loop = max(ends) - min(begins)
assert 0 < loop <= outer
result = dict(engine=engine, events=4*per, threads=threads, ms_per_event=loop*250/per,
              startup_through_exit_ms_per_event=outer*250/per, cpu_ms_per_event=sum(cpu)*250/per,
              first=begins, last=ends)
(folder/'times.json').write_text(json.dumps(result, indent=2)+'\n')
print(result)
