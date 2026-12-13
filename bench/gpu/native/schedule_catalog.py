"""Keep the lineage and scope of the manually proposed delivery trials together."""
import csv
import json
from pathlib import Path
import sys

# Labels identify design lineage. Each test uses the full-geometry
# comparison compiled into its own program, never the parent binary.
trials=[
    (63108936,'0','63108935-dense','63108094/balanced','original'),
    (63108936,'2','63108935-dense','63108936/0','original'),
    (63108936,'3','63108935-dense','63108936/0','original'),
    (63109131,'plain','63109091-range_wire','63108936/0','range'),
    (63109131,'compact','63109091-range_wire','63109131/plain','range'),
    (63109135,'raw','63109091-range_raw','63108936/0','range'),
    (63109135,'resident','63109091-range_resident','63108936/0','range'),
    (63109545,'four','63109495-strong','63109131/compact','rest'),
    (63110093,'linear','63109708-tile','63108936/0','rest'),
    (63110093,'tiled','63109708-tile','63110093/linear','rest'),
]


def collect(root,results,dest):
    rows=[]
    for job,name,build,parent,model in trials:
        where=results/str(job)
        if not (where/'summary.json').exists():
            continue
        data=json.loads((where/'summary.json').read_text())
        revision,library=(root/f'build-{build}/version').read_text().splitlines()
        if name=='four':
            assert data['results'][0]['hits']==1
            accepted=True
            checks,changed=data['keyed_checks'],0
            ms=data['results'][0]['four']['median']
        else:
            entry=data[name]
            accepted=entry['accepted']
            checks,changed=entry['keyed_checks'],entry['differences']
            ms=entry['hits1_passes5']['median'] if accepted else ''
        if accepted:
            assert checks>0 and changed==0 and ms>0
        rows.append(dict(key=f'{job}/{name}',parent=parent,model=model,build=build,
                         revision=revision,hepem=library,unique_events=128,passes=5,
                         checked=checks,changed=changed,preflight=int(accepted),
                         delivery_ms=ms,physics_pass=0))
    assert rows and len({r['key'] for r in rows})==len(rows)
    with dest.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    collect(*map(Path,sys.argv[1:]))
