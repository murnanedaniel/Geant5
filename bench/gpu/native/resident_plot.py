"""Measured ranges of the sustained clock, with shorter clocks in the same rows."""
from html import escape
from pathlib import Path
import csv
import math
import sys


def render(source):
    with source.open() as f:
        rows=[r for r in csv.DictReader(f) if r['preflight_ok']=='1']
    low=math.floor(min([9.3]+[float(r['low20_ms']) for r in rows])*5-0.6)/5
    high=math.ceil(max([9.3]+[float(r['high20_ms']) for r in rows])*5+0.6)/5
    height=234+len(rows)*50
    ink='#133245'
    muted='#4a6070'
    accent='#aa3f18'
    tone='#006957'
    def x(ms):
        return 678+340*(ms-low)/(high-low)
    lines=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 {height}" role="img">',
           '<title>Delivery time on four A100s before Geant4 continuation</title>',
           '<desc>Each row shows one, five and twenty passes through 128 distinct inputs. The right panel shows minimum, median and maximum over five twenty-pass trials.</desc>',
           f'<rect width="1050" height="{height}" fill="#f8fafb"/>',
           '<g font-family="system-ui, sans-serif">']
    def label(u,v,value,size=15,fill=ink,bold=400,anchor='start'):
        lines.append(f'<text x="{u:.2f}" y="{v}" font-size="{size}" fill="{fill}" font-weight="{bold}" text-anchor="{anchor}">{escape(str(value))}</text>')
    def rule(a,b,c,d,color,w=1):
        lines.append(f'<path d="M{a:.2f} {b}L{c:.2f} {d}" stroke="{color}" stroke-width="{w}"/>')
    label(24,37,'Full record delivery on four A100s',25,ink,700)
    label(24,65,'Median ms per event   ·   128 distinct inputs repeated on the same streams   ·   32 events per card',16,muted)
    label(24,112,'Job',15,ink,650)
    label(132,112,'Schedule',15,ink,650)
    for col,passes in enumerate((1,5,20)):
        label(445+94*col,112,f'{passes} pass'+('' if passes==1 else 'es'),15,ink,650,'end')
    label(848,96,'Range of five trials at 20 passes',15,ink,650,'middle')
    yend=123+50*len(rows)
    for tick in range(round(5*low),round(5*high)+1):
        t=tick/5
        label(x(t),yend+22,f'{t:.1f}',13,muted,400,'middle')
        rule(x(t),123,x(t),yend,'#d1dfe3')
    label(x(9.3),117,'9.3 ms',14,accent,650,'middle')
    rule(x(9.3),123,x(9.3),yend,accent,2)
    for i,r in enumerate(rows):
        y=148+i*50
        rule(24,y-25,1020,y-25,'#d9e4e8')
        label(24,y+5,r['job'],15,muted)
        label(132,y+5,r['design'])
        for j,passes in enumerate((1,5,20)):
            median=float(r[f'pass{passes}_ms'])
            label(445+j*94,y+5,f'{median:.3f}',16,ink,650 if j==2 else 400,'end')
        a,b,c=[x(float(r[k])) for k in ('low20_ms','pass20_ms','high20_ms')]
        assert a<=b<=c
        rule(a,y,c,y,tone,3)
        for end in (a,c):
            rule(end,y-7,end,y+7,tone,2)
        lines.append(f'<circle cx="{b:.2f}" cy="{y}" r="5" fill="{tone}"/>')
    label(24,yend+53,'The clock includes upload, transport, sorting, hit and cell checks, and transfer to host memory.',15,muted)
    label(24,yend+78,'It excludes input grouping, decoding and CPU continuation. A timing result alone cannot pass the physics gate.',15,muted)
    return '\n'.join(lines+['</g></svg>'])+'\n'


if __name__=='__main__':
    Path(sys.argv[2]).write_text(render(Path(sys.argv[1])))
