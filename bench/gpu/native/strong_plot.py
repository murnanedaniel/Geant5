"""Plot fixed-work scaling with the observed range of the five warm trials."""
from html import escape
import json
import math
from pathlib import Path
import sys


def chart(data,job):
    full,quiet=data['results']
    assert (full['hits'],quiet['hits'])==(1,0)
    colors=['#096968','#a8c6cd']
    ink='#112d3c'
    muted='#466472'
    limit='#b34219'
    width=990
    left=246
    maxvalue=max(case[side]['high'] for case in data['results'] for side in ('one','four'))
    top=10*math.ceil(maxvalue/10)
    def x(t):
        return left+t*590/top
    lines=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 460" role="img">',
           '<title>Delivery time for the same 128 events on one or four A100s</title>',
           f'<desc>Job {job} measured {full["speedup"]:.2f} times the throughput with four GPUs including hits. Times stop at delivery to host memory.</desc>',
           f'<rect width="{width}" height="460" fill="#fafcfd"/>',
           '<g font-family="system-ui, sans-serif">']
    def text(u,v,value,size=15,fill=ink,weight=400,anchor='start'):
        lines.append(f'<text x="{u:.2f}" y="{v}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')
    def rule(u,v,z,w,color,stroke=1):
        lines.append(f'<path d="M{u:.2f} {v}L{z:.2f} {w}" stroke="{color}" stroke-width="{stroke}"/>')
    text(28,40,'Same events, one GPU or four',26,weight=700)
    text(28,69,f'Job {job}   ·   host delivery in ms per event   ·   five passes per trial',17,muted)
    text(950,41,f'{full["speedup"]:.2f}× with hits',21,colors[0],700,'end')
    for k in range(0,top+1,10):
        rule(x(k),111,x(k),365,'#d7e1e7')
        text(x(k),387,k,14,muted,anchor='middle')
    for index,(name,side) in enumerate([('One A100','one'),('Four A100s','four')]):
        y0=151+138*index
        text(28,y0-29,name,17,weight=700)
        for j,case in enumerate((full,quiet)):
            y=y0+46*j
            values=case[side]
            lo,median,hi=[x(values[k]) for k in ('low','median','high')]
            assert left<lo<=median<=hi
            text(28,y+5,('Hit output on','Hit output off')[j])
            lines.append(f'<rect x="{left}" y="{y-13}" width="{median-left:.2f}" height="26" rx="2" fill="{colors[j]}"/>')
            rule(lo,y,hi,y,ink,2)
            for at in (lo,hi):
                rule(at,y-7,at,y+7,ink,2)
            text(950,y+6,f'{values["median"]:.2f}',18,weight=650,anchor='end')
    rule(x(9.3),252,x(9.3),364,limit,2)
    text(x(9.3)+8,260,'9.3 ms target',15,limit,650)
    text(28,424,'Bars show medians. Marks span five trials. Each pass uses the same 128 distinct events.',15,muted)
    text(28,445,'The clock excludes decoding and further Geant4 processing of returned particles.',15,muted)
    lines.append('</g></svg>')
    return '\n'.join(lines)+'\n'


if __name__=='__main__':
    summary=Path(sys.argv[1])
    Path(sys.argv[2]).write_text(chart(json.loads(summary.read_text()),summary.parent.name))
