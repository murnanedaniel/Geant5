"""Compute process CPU work per input and check the wall-clock denominators."""
import json
from pathlib import Path
import sys


def summarize(root):
    engines=json.loads((root/'times.json').read_text())
    report={}
    for name,item in engines.items():
        records=[]
        for rank in range(4):
            meta=json.loads((root/name/f'w00{rank}/bench.json').read_text())
            assert meta['n_events']==32 and len({e['event'] for e in meta['events']})==32
            assert len(set(e['thread'] for e in meta['events']))==16
            row={k:meta[k] for k in ('n_events','event_loop_wall_s','event_loop_process_cpu_s',
                                     'first_begin_monotonic_s','last_end_monotonic_s')}
            assert 0<row['event_loop_process_cpu_s']
            assert abs(row['last_end_monotonic_s']-row['first_begin_monotonic_s']-row['event_loop_wall_s'])<2.e-6
            records.append(row)
        seconds=max(r['last_end_monotonic_s'] for r in records)-min(r['first_begin_monotonic_s'] for r in records)
        assert abs(seconds*1000/128-item['ms_per_event'])<1.e-6
        cpu=sum(r['event_loop_process_cpu_s'] for r in records)
        report[name]=dict(processes=records,logical_cpus_mean=cpu/seconds,
                          cpu_s_per_event=cpu/128,logical_cpus_at_target=cpu/(128*0.0093))
    return report


if __name__=='__main__':
    result=summarize(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(result,indent=2)+'\n')
    for name,item in result.items():
        print(name,{k:v for k,v in item.items() if k!='processes'})
