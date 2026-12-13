"""Cross-check phase 3 ledger rows, including failed and cancelled submissions."""
import csv
import re
from datetime import datetime
from pathlib import Path
import sys

from chronology import run


def account(ledger,out):
    lines=ledger.read_text().splitlines()
    jobs={}
    for i,row in enumerate(lines):
        job=re.match(r'^\| (63\d+) \|',row)
        if not job:
            continue
        key=job[1]
        assert key not in jobs
        jobs[key]=(lines[i-1],row)
    columns='JobID,Account,QOS,State,ElapsedRaw,NNodes,Submit,Start,End,ExitCode'
    raw=run('sacct','-X','-n','-P','-o',columns,'-j',','.join(jobs))
    records={r[0]:r[1:] for r in (s.split('|') for s in raw.splitlines())}
    assert records.keys()==jobs.keys()
    before=cpu=gpu=0
    rows=[]
    for key in sorted(jobs):
        plan,row=jobs[key]
        account,qos,state,elapsed,n,submit,start,end,code=records[key]
        state=state.split()[0]
        seconds=int(n)*int(elapsed)
        if int(key)<63101747:
            before+=seconds
            continue
        m=re.match(r'Plan (\d+-\d+-\d+ \d+:\d+) UTC\. ([\w/.-]+\.sbatch) ',plan)
        assert m,(key,plan)
        plan_minute=datetime.strptime(m[1],'%Y-%m-%d %H:%M').isoformat(timespec='minutes')
        assert plan_minute<=submit[:16],(key,plan_minute,submit)
        device='GPU' if account=='m4958_g' else 'CPU'
        assert account in ('m4958_g','m4958') and device in row
        assert qos in ('regular_1','gpu_regular','gpu_debug') and (qos!='gpu_debug' or device=='GPU')
        if device=='GPU':
            gpu+=seconds
        else:
            cpu+=seconds
        if state not in ('RUNNING','PENDING','COMPLETING'):
            assert round(seconds/3600,6)==float(row.split('|')[-2]),key
        rows.append(dict(job=key,script=m[2],device=device,queue=qos,state=state,plan_minute_utc=plan_minute,
                         submit_utc=submit,start_utc=start,end_utc=end,nodes=n,node_seconds=seconds,exit_code=code))
    with out.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('pre-phase3',before/3600,'CPU',cpu/3600,'GPU',gpu/3600,'total',(before+cpu+gpu)/3600)


if __name__=='__main__':
    account(*map(Path,sys.argv[1:]))
