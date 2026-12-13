"""Publish a complete service panel, including slow processes and both controls."""
import csv
import io
import json
from pathlib import Path
import statistics
import subprocess
import sys

from bank_report import copy
from handler_clocks import panel


def archive(root, dest, job, audit):
    assert job.isdigit() and audit.isdigit()
    state=subprocess.check_output(['sacct','-nXP','-j',job+','+audit,'-o','JobID,State,ExitCode'],
                                  universal_newlines=True)
    assert set(state.splitlines())=={x+'|COMPLETED|0:0' for x in (job,audit)}
    source=root/('p3-paired-'+job)
    check=root/('p3-edm-'+audit)
    rows=list(panel(root,job))
    output=io.StringIO()
    writer=csv.DictWriter(output,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    for name in ('threads','population'):
        copy(source/name,dest/job)
    csvfile=dest/job/'processes.csv'
    if csvfile.is_file():
        assert csvfile.read_text()==output.getvalue()
    else:
        csvfile.write_text(output.getvalue())
    copy(check/'external.sha256',dest/audit)
    summary=[]
    for arm in dict.fromkeys(r['arm'] for r in rows):
        folder=source/arm
        selected=[r for r in rows if r['arm']==arm]
        length=len(selected)
        assert length==128
        tag='original' if arm=='control' else arm
        if tag!='original':
            assert (check/(tag+'.rejected')).read_text().strip()=='0'
            copy(check/(tag+'.rejected'),dest/audit)
        report=check/(tag+'.json')
        facts=json.loads(report.read_text())
        assert facts['events']==length
        copy(report,dest/audit)
        for i in range(4):
            result=check/tag/f'edm-{i}.json'
            data=json.loads(result.read_text())
            assert data['identical'] and data['events_compared']==32 and data['collections_compared']==37
            copy(result,dest/audit/tag)
        copy(check/tag/'large.sha256',dest/audit/tag)
        for name in ('times.json','stack.sha256','inputs','exit_code'):
            copy(folder/name,dest/job/arm)
        cost=facts['cost']
        exchange=statistics.mean(float(r['exchange_ms']) for r in selected)
        assert abs(exchange-cost['mean_worker_exchange_ms'])<1e-6
        span=max(r['last'] for r in selected)-min(r['last'] for r in selected)
        summary.append(dict(job=job,audit=audit,arm=arm,wall=cost['wall_ms'],exchange=exchange,
                            playback=cost['mean_worker_playback_ms'],finish_spread_s=span))
    print(json.dumps(summary,indent=2))
    (dest/job/'dispatch.json').write_text(json.dumps(summary,indent=2)+'\n')


if __name__=='__main__':
    archive(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],sys.argv[4])
