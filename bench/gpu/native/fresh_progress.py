"""Plot full-pass clocks with a common denominator and explicit A100 type."""
from pathlib import Path
from statistics import median
from html import escape
import csv
import json
import sys

TRIALS = (
    (63115107, 80, 'Fresh packed records', 'base'),
    (63117850, 40, 'Device hit columns', 'base'),
    (63119219, 40, 'Photon warp refill', 'base'),
    (63119872, 80, 'Photon warp refill', 'base'),
    (63119829, 40, 'Longer bank with overlap', '1'),
    (63120186, 40, 'Smaller final group', '1'),
    (63120471, 40, 'Stage one group ahead', 'base'),
    (63121278, 80, 'Direct scatter and early copies', '1'),
    (63122779, 40, 'Compact charged geometry', 'base'),
    (63122970, 80, 'Stage one group ahead', 'base'),
    ('63121287-base', 40, 'Same binary, control run', 'base'),
    ('63121287-photonqueue', 40, 'Compact photons', 'base'),
    ('63122107-base', 80, 'Same binary, control run', 'base'),
    ('63122107-packed', 80, 'Compact charged packets', 'base'),
    ('63122107-sparse', 80, 'Sparse photon grid', 'base'),
    (63124162, 80, 'Finer charged grouping', 'base'),
    (63124729, 80, 'Compact photons', 'base'),
    (63124925, 80, 'Full files, one drain', 'base'),
)


def trials(root):
    for job, capacity, name, schedule in TRIALS:
        directory=root / str(job)
        comparison=directory/'against-63120471.json'
        if comparison.exists():
            doc=json.loads(comparison.read_text())
            assert doc['same_receipts'] and not doc['changed']
            assert doc['trial']['job']==str(job) and doc['trial']['card_gb']==capacity
        with (directory/'assignment.csv').open() as stream:
            keys=[int(x['event']) for x in csv.DictReader(stream)]
        n=len(keys)
        assert sorted(keys)==list(range(n)) and n in (512,1024,5120)
        with (directory/'rates.csv').open() as stream:
            rows=[v for v in csv.DictReader(stream) if v.get('schedule','base')==schedule and int(v.get('passes',1))==1]
        assert [int(r['rep']) for r in rows]==list(range(-1,5))
        times=[float(row['ms_per_event']) for row in rows[1:]]
        assert all(abs(value*n-float(row['wall_ms']))<1.e-5 for value,row in zip(times,rows[1:]))
        yield job,capacity,name,n,min(times),median(times),max(times)


def render(data):
    populations=sorted({r[3] for r in data})
    height=210+42*len(populations)+38*len(data)
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" role="img" viewBox="0 0 1120 {height}">',
         '<title>Fresh four-GPU delivery including input grouping and final receipt</title>',
         '<desc>Each row shows the median and range over five single-pass measurements. The target is 9.3 milliseconds per event.</desc>',
         f'<rect width="1120" height="{height}" fill="#f8fafc"/><g font-family="system-ui,sans-serif">']
    def text(x,y,label,size=15,anchor='start',color='#263849',weight=400):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{color}">{escape(str(label))}</text>')
    def line(x,y,xx,yy,color,width=1):
        out.append(f'<line x1="{x:.2f}" y1="{y}" x2="{xx:.2f}" y2="{yy}" stroke="{color}" stroke-width="{width}"/>')
    def pos(ms):
        assert 9.2<=ms<=10.5,ms
        return 482+(ms-9.2)*388
    text(24,38,'One fresh pass on four A100s',26,weight=700)
    text(24,67,'Milliseconds per event from raw host records through receipt. Each dot is a median. Lines span all five trials.',16)
    text(24,110,'Schedule',weight=650)
    text(310,110,'Job',weight=650)
    text(435,110,'GB/card',anchor='middle',weight=650)
    text(1090,110,'Median',anchor='end',weight=650)
    for tick in (9.2,9.3,9.5,9.7,9.9,10.1,10.3,10.5):
        x=pos(tick)
        target=tick==9.3
        color='#9f4033' if target else '#526472'
        text(x,110,f'{tick:.1f}',14,'middle',color,700 if target else 400)
        line(x,120,x,height-80,'#b34b35' if target else '#d1d9e1',2 if target else 1)
    y=112
    for events in populations:
        y+=42
        text(24,y,f'{events:,} distinct events',17,weight=700)
        for job,capacity,name,n,lo,med,hi in data:
            if n!=events: continue
            y+=38
            color='#175480' if capacity==40 else '#006958'
            text(24,y,name)
            text(310,y,str(job).split("-")[0],14)
            text(435,y,capacity,15,'middle',color,650)
            text(1090,y,f'{med:.3f}',17,'end',color,650)
            line(pos(lo),y-5,pos(hi),y-5,color,3)
            for x in (pos(lo),pos(hi)):
                line(x,y-10,x,y,color,2)
            out.append(f'<circle cx="{pos(med):.2f}" cy="{y-5}" r="5" fill="{color}"/>')
    text(24,height-49,'The red line marks the 9.3 ms target. Separate job allocations do not isolate a hardware effect.',15)
    text(24,height-23,'Excludes host decoding, Geant4 continuation and DD4hep output. The independent physics gate has not passed.',15)
    return '\n'.join(out+['</g></svg>',''])


if __name__=='__main__':
    data=list(trials(Path(sys.argv[1])))
    for row in data:
        print(row[0],row[3],row[5])
    Path(sys.argv[2]).write_text(render(data))
