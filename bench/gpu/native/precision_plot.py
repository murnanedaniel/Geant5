"""Describe sensitivity to draw sharing on a small, reused reconstruction sample."""
import csv
from html import escape
import math
from pathlib import Path
import sys

LABELS = {
    'tracker_simhits': 'Simulated tracker hits',
    'tracker_hits': 'Digitized tracker hits',
    'tracks': 'Reconstructed tracks',
    'tracks_matched': 'Matched tracks',
    'particles': 'Truth particles',
    'calo_energy': 'Calorimeter energy',
    'pfo_energy': 'Particle-flow energy',
    'res_abs_qop_rel': 'Mean absolute relative q/p error',
    'bias_qop_rel': 'Relative q/p bias',
    'bias_z0': 'Longitudinal impact parameter bias',
}


def render(source,job):
    values = {}
    with source.open() as stream:
        for row in csv.DictReader(stream):
            assert int(row['pairs']) == 32
            key=row['arm'],row['quantity']
            assert key not in values
            values[key] = None if row['error'] else float(row['dispersion'])
    assert len(values)==264
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1110 632" role="img">',
           '<title>Effect of shared host draws through reconstruction</title>',
           '<desc>For each observable compare the estimated deviation of the paired differences on ordinary and shared host draws. Shorter is better. Only development events were used.</desc>',
           '<rect width="1110" height="632" fill="#f8fafc"/><g font-family="system-ui,sans-serif">']

    def text(x, y, label, anchor='start', size=16, weight=400, color='#203749'):
        out.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(label)}</text>')

    def line(x1,y1,x2,y2,color,width=1):
        out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"/>')

    text(24,36,'Does sharing the host draws reduce noise?',size=25,weight=700)
    text(24,66,f'Job {job}, 32 paired development events. Estimated standard deviation on the gate scale, in percent.')
    arms = [('ordinary','Ordinary','#805336'), ('consume','Shared host','#00695c')]
    for i,(_,label,color) in enumerate(arms):
        text(939+i*143,107,label,'end',15,650,color)
    valid = [100*values[a,k] for a,_,_ in arms for k in LABELS if values[a,k]]
    low=min(math.floor(math.log10(min(valid))),0)
    high=max(math.ceil(math.log10(max(valid))),1)
    def pos(v):
        return 350+460*(math.log10(v)-low)/(high-low)
    for power in range(low, high+1):
        x=pos(10**power)
        line(x,122,x,548,'#c8d4dd')
        text(x,107,f'{10**power:g}%','middle',14)
    for i,(key,label) in enumerate(LABELS.items()):
        y=148+42*i
        text(24,y+5,label)
        points=[]
        for j,(arm,_,color) in enumerate(arms):
            raw=values[arm,key]
            text(939+j*143,y+5,'unstable' if raw is None else f'{100*raw:.2f}%', 'end',16,600,color)
            if raw:
                points.append((pos(raw*100),color))
        if len(points)==2:
            line(points[0][0],y,points[1][0],y,'#96a8b4',3)
        for x,color in points:
            out.append(f'<circle cx="{x}" cy="{y}" r="6" fill="{color}" stroke="#fff" stroke-width="1"/>')
    text(24,582,'The horizontal scale is logarithmic. A point farther left indicates less dispersion.',size=15)
    text(24,608,'These estimates include the uncertainty of the normalization. They do not establish equivalence.',size=15)
    return '\n'.join(out+['</g></svg>',''])


if __name__=='__main__':
    Path(sys.argv[3]).write_text(render(Path(sys.argv[1]), sys.argv[2]))
