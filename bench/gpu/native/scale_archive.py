"""Recompute fixed-work results from the saved group records and job seals."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from bank_report import copy
from refill_scale_report import inspect, read


def archive(root, dest, job, build, reference):
    assert all(x.isdigit() for x in (job,build,reference))
    for number in (job,build,reference):
        state=subprocess.check_output(['sacct','-nXP','-j',number,'-o','State,ExitCode'],universal_newlines=True)
        assert state.strip()=='COMPLETED|0:0'
    src=root/('p3-scale-'+job)
    code=root/('build-'+build)
    out=dest/job
    for folder in (src,root/('p3-scale-'+reference)):
        subprocess.check_call(['sha256sum','--quiet','-c','output.sha256'],cwd=folder)
    log=(root/('p3-scale-'+job+'.out')).read_text()
    binary,=re.findall(r'^([0-9a-f]{64})  measure$',log,re.M)
    assert all(hashlib.sha256(p.read_bytes()).hexdigest()==binary for p in (src/'measure',code/'replay'))
    assert len(re.findall(r'^GPU [0-3]: NVIDIA A100-SXM4-80GB ',log,re.M))==4
    for name in ('scaling.csv','rates.csv','devices.csv','output.sha256','log','exit_code','hashes.sha256',
                 'mapping.csv','assignment.csv','verified.json'):
        copy(src/name,out)
    copy(code/'cuda.log',out)
    expected=(out/'verified.json').read_bytes()
    inspect(out,root/('p3-scale-'+reference))
    assert (out/'verified.json').read_bytes()==expected
    columns=read(out/'scaling.csv')
    full=[r for r in columns if int(r['rep'])>=0 and int(r['width'])==4 and int(r['hits'])==1]
    assert len(full)==200
    text=(out/'log').read_text()
    pinned,peak=re.findall(r'scaling_memory pinned=(\d+) peak_kib=(\d+)',text)[0]
    assert 0<int(pinned)<=180000000000
    samples=read(out/'devices.csv')
    boards={}
    for i in range(4):
        current=[r for r in samples if int(r['gpu'])==i]
        boards[i]=dict(samples=len(current),maximum_MiB=max(int(r['memory']) for r in current),
                       maximum_utilization=max(int(r['utilization']) for r in current))
    report=dict(job=job,build=build,reference=reference,binary=binary,pinned_bytes=int(pinned),
                process_peak_KiB=int(peak),card_samples=boards,groups=len(full),
                largest_queue=max(int(r['peak']) for r in full),maximum_latency_ms=max(float(r['latency']) for r in full))
    (out/'resources.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)


if __name__=='__main__':
    archive(Path(sys.argv[1]),Path(sys.argv[2]),*sys.argv[3:])
