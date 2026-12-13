"""Clocks for a bank split across four Celeritas processes."""
import json
from pathlib import Path
import sys
files=[]
folder=Path(sys.argv[1])
for i in range(4):
    log=(folder/f'w{i}.log').read_text()
    assert 'G5_DDSIM_DONE rc=0 ' in log and 'Activating Celeritas version' in log
    assert not any(word in log for word in ('error@','Fatal Exception','nan [mm]','FATAL'))
    record=json.loads((folder/f'w{i}'/'bench.json').read_text())
    assert sorted(r['event'] for r in record['events'])==list(range(record['n_events']))
    files.append(record)
n=sum(r['n_events'] for r in files)
print('events',n,'longest_loop_ms_per_event',max(r['event_loop_wall_s'] for r in files)*1000/n)
print('node_ms_per_event',1000*(max(r['last_end_monotonic_s'] for r in files)-min(r['first_begin_monotonic_s'] for r in files))/n)
if n>16:
    # Cycles run from the end of the preceding event on the same thread.
    # Sum of worker time divided by thread count assumes perfect balance.
    times=[sum(x['cycle_wall_s'] for r in files for x in r['events'] if x['event']//4==rep)/16 for rep in range(6)]
    print('mean_cycle_s',times)
    print('balanced_warm_ms',1000*sum(times[1:])/(5*16))
