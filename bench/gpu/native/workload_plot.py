"""Show all workload decisions, separating the large stack ratios from step counts."""
import csv
from html import escape
from pathlib import Path
import sys


def draw(source,job):
    with source.open() as f:
        rows={r['metric']:r for r in csv.DictReader(f)}
    groups=[('Steps and deposits',[
        ('charged','Charged steps'),('photons','Photon callbacks'),('planes','Planes walked'),
        ('secondary','Secondaries'),('sensitive','Sensitive deposits'),('deposit','Total energy'),
        ('visible','Visible energy')]),
        ('Process shares',[(f'process_{k}_fraction',name) for k,name in [
            (1091,'Transportation'),(2001,'Coulomb scattering'),(2002,'Ionization'),
            (2003,'Bremsstrahlung'),(2005,'Annihilation'),(2010,'Multiple scattering'),
            (2011,'Rayleigh'),(2012,'Photoelectric'),(2013,'Compton'),
            (2014,'Pair conversion'),(4121,'Nuclear'),(7401,'Step limiter')]]),
        ('Random draws',[(f'{pdg}_draw_{tag}',f'{particle}, {label}') for pdg,particle in [
            (11,'Electron'),(-11,'Positron'),(22,'Photon')] for tag,label in [
            ('mean','mean'),('q0.99','99th percentile'),('q0.999','99.9th percentile')]])]
    stack=[(f'live_at_{i}pct',i) for i in range(5,100,10)]
    assert len(rows)==38 and set(rows)=={k for _,g in groups for k,_ in g}|{k for k,_ in stack}
    ink='#173447'
    pale='#dcefe9'
    muted='#466476'
    good='#096c66'
    bad='#ad4118'
    lines=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 920" role="img">',
           '<title>Native to CPU Geant4 workload ratios</title>',
           '<desc>Markers outside the shaded band fail. All ten live stack checkpoints have ratios above one hundred.</desc>',
           '<rect width="1050" height="920" fill="#fafcfd"/>',
           '<g font-family="system-ui, sans-serif">']
    def label(x,y,text,size=15,color=ink,bold=400,align='start'):
        lines.append(f'<text x="{x:.2f}" y="{y}" font-size="{size}" fill="{color}" font-weight="{bold}" text-anchor="{align}">{escape(text)}</text>')
    def rule(x,y,u,v,color,stroke=1):
        lines.append(f'<path d="M{x:.2f} {y}L{u:.2f} {v}" stroke="{color}" stroke-width="{stroke}"/>')
    def marker(x,y,value):
        if 0.8<=value<=1.2:
            lines.append(f'<circle cx="{x:.2f}" cy="{y}" r="5" fill="{good}"/>')
        else:
            lines.append(f'<path d="M{x:.2f} {y-7}l7 7 -7 7 -7 -7Z" fill="{bad}"/>')
    def pos(r):
        return 264+(r-0.5)*320
    passed=sum(int(r['within_20pct']) for r in rows.values())
    label(24,38,'Where the workload differs',26,ink,700)
    label(1020,38,f'{passed} of 38 within 20%',23,bad,700,'end')
    label(24,67,f'Job {job}   ·   native divided by CPU Geant4   ·   128 paired development events',17,muted)
    lines.append(f'<rect x="{pos(.8)}" y="116" width="128" height="760" fill="{pale}"/>')
    for v in (.5,.8,1,1.2,1.5):
        label(pos(v),106,f'{v:g}×',14,muted,400,'middle')
        rule(pos(v),116,pos(v),876,'#789894' if v==1 else '#b9cfd1')
    y=112
    for title,items in groups:
        y+=32
        label(24,y,title,17,ink,700)
        for k,name in items:
            y+=23
            value=float(rows[k]['ratio'])
            assert .5<=value<=1.5
            ok=int(rows[k]['within_20pct'])
            assert ok==(abs(value-1)<=.2)
            color=good if ok else bad
            label(24,y,name)
            rule(pos(1),y-5,pos(value),y-5,color,2)
            marker(pos(value),y-5,value)
            label(662,y,f'{value:.3f}×',15,color,600,'end')
    rule(685,94,685,875,'#c4d3d7')
    label(713,114,'Live host stack',19,ink,700)
    label(713,143,'Separate scale for the queue ratios',15,muted)
    for v in (0,100,200,300):
        x=769+v*.53
        label(x,188,f'{v}×',13,muted,400,'middle')
        rule(x,202,x,585,'#c4d3d7')
    for j,(k,percent) in enumerate(stack):
        value=float(rows[k]['ratio'])
        assert value>100 and not int(rows[k]['within_20pct'])
        y=222+39*j
        label(713,y+5,f'{percent}%')
        x=769+value*.53
        rule(769,y,x,y,bad,3)
        marker(x,y,value)
        label(1022,y+5,f'{value:.1f}×',15,bad,600,'end')
    for j,line in enumerate(['Each checkpoint samples the stack','at a fraction of the observed steps.',
                             'Deferred transport leaves many more','tracks waiting in the hybrid run.']):
        label(713,632+23*j,line,15,muted)
    marker(721,776,1.)
    label(741,781,'Inside the 0.8× to 1.2× band')
    marker(721,810,1.5)
    label(741,815,'Outside the band')
    label(24,901,'The workload screen measures how much work is done. The independent physics test uses a 0.1% tolerance.',15,muted)
    return '\n'.join(lines+['</g></svg>'])+'\n'


if __name__=='__main__':
    path=Path(sys.argv[1])
    Path(sys.argv[2]).write_text(draw(path,path.parent.name))
