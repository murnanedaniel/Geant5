"""Show predeclared totals and every nominal failure, without changing the gate."""
import csv
from html import escape
import json
import math
from pathlib import Path
import sys

selection={
    'tracker_simhits':'Tracker simulation hits',
    'tracks':'Reconstructed tracks',
    'matched_fraction':'Matched fraction',
    'particles':'Truth particles',
    'calo_cells':'Calorimeter cells',
    'calo_energy':'Calorimeter energy',
    'calo_cluster_energy':'Cluster energy',
    'pfos':'Particle-flow objects',
    'pfo_energy':'Particle-flow energy',
    'energy_per_pfo':'Energy per object',
}

def generate(folder,job,out):
    meta=json.loads((folder/'gate.json').read_text())['info']
    data={r['quantity']:r for r in csv.DictReader((folder/'verdicts.csv').open())}
    assert len(data)==66 and meta['threshold']==0.001 and meta['paired']
    names=list(selection)
    names.extend(key for key,r in data.items() if r['verdict']=='fail' and key not in names)
    extent=max(abs(float(data[q][x])) for q in names for x in ['low_pct','high_pct'])
    tick=next(v for v in (0.05,0.1,0.2,0.25,0.5,1,2,2.5,5,10,20) if extent<=2*v)
    height=208+32*len(names)
    center=510
    def x(value):
        return center+value*120/tick
    def text_at(x,y,s,size=15,color='#133347',weight=400,anchor='start'):
        lines.append(f'<text x="{x:.2f}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>')
    lines=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1020 {height}" role="img">',
           f'<title>Paired differences in job {job}, in percent</title>',
           '<desc>Two standard errors on either side of the difference. The shaded band is the equivalence region.</desc>',
           f'<rect width="1020" height="{height}" fill="#fafcfd"/>','<g font-family="system-ui, sans-serif">']
    text_at(24,34,'Paired differences from the Geant4 reference',23,weight=700)
    text_at(24,63,f"Job {job}   ·   {meta['matched_events']:,} pairs   ·   intervals of two standard errors   ·   shaded band ±0.1%",16)
    text_at(24,99,'Quantity',15,weight=600)
    text_at(848,99,'Shift (%)',15,weight=600,anchor='end')
    text_at(878,99,'Decision',15,weight=600)
    last=32*len(names)+113
    lines.append(f'<rect x="{x(-0.1):.2f}" y="112" width="{x(.1)-x(-.1):.2f}" height="{last-112}" fill="#d1eadb"/>')
    for i in range(-2,3):
        at=x(i*tick)
        color='#567282' if not i else '#d4dee5'
        lines.append(f'<path d="M{at} 112V{last}" stroke="{color}"/>')
        text_at(at,99,f'{tick*i:g}',14,anchor='middle')
    for i,q in enumerate(names):
        r=data[q]
        lo,avg,hi=(float(r[k]) for k in ('low_pct','shift_pct','high_pct'))
        assert lo<=avg<=hi
        y=130+32*i
        verdict=r['verdict']
        color={'pass':'#0b674b','identical':'#0b674b','fail':'#a13c20','unresolved':'#2c536c'}[verdict]
        extra={'tracker_simhits_det2':'Simulated hits, detector 2',
               'tracker_hits_det2':'Digitized hits, detector 2',
               'pfo_energy_photon':'Photon object energy'}
        label=selection.get(q,extra.get(q,q.replace('_',' ')))
        text_at(24,y+5,label,14 if len(label)>25 else 15)
        a,b=x(lo),x(hi)
        lines.append(f'<path d="M{a:.3f} {y}H{b:.3f}M{a:.3f} {y-5}v10M{b:.3f} {y-5}v10" stroke-width="2" stroke="{color}"/>')
        lines.append(f'<circle cx="{x(avg):.3f}" cy="{y}" r="4.5" fill="{color}"/>')
        text_at(848,y+5,f'{avg:+.3f}',15,color,600,'end')
        text_at(878,y+5,verdict,15,color,600)
    text_at(24,last+35,'Selected totals and all individual failures. A pass requires the entire interval inside the band.',15)
    text_at(24,last+64,f"Of 66 quantities, {meta['fail_stands_familywise']} failed the family-wise test and {meta['unresolved']} were unresolved.",15)
    lines.append('</g></svg>')
    out.write_text('\n'.join(lines)+'\n')

if __name__=='__main__':
    generate(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
