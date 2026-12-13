"""Display medians for fixed-work delivery at each active width."""
from html import escape
import json
from pathlib import Path
import sys


def render(path):
    metadata=json.loads((path/'resources.json').read_text())
    values={(r['cards'],r['hits']):r for r in json.loads((path/'verified.json').read_text())}
    assert set(values)=={(i,h) for i in (1,2,4) for h in (0,1)}
    out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1010 417" role="img">',
         '<title>Delivery scales nearly linearly on the fixed input</title>',
         '<desc>All medians, including those with hit delivery disabled, exceed the 9.3 millisecond target.</desc>',
         '<rect width="1010" height="417" fill="#f8fafc"/><g font-family="system-ui,sans-serif">']

    def label(x,y,s,size=15,weight=400,fill='#163245',anchor='start'):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(str(s))}</text>')

    def rect(x,y,w,h,fill):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>')

    label(22,34,'Time to deliver the same 1,024 events to the host',24,700)
    label(22,61,f"Job {metadata['job']}. Median node milliseconds per event over five trials after warmup.")
    teal,gray='#00685c','#586c89'
    for i,(name,color) in enumerate([('Full output',teal),('Without hits',gray)]):
        rect(23+i*155,81,17,14,color)
        label(49+i*155,94,name)
    for t in (0,10,20,30,40):
        x=119+t*17
        rect(x,137,1,229,'#d1dde7')
        label(x,129,t,13,anchor='middle')
    label(898,129,'ms/event',14,600,anchor='end')
    label(980,129,'Speedup',14,600,anchor='end')
    for i,w in enumerate((1,2,4)):
        y=146+i*79
        label(22,y+31,f"{w} A100"+('s' if w>1 else ''),17,650)
        for h in (1,0):
            r=values[w,h]
            c=teal if h else gray
            line=y+28*(1-h)
            rect(119,line,17*r['median'],21,c)
            label(898,line+16,f"{r['median']:.3f}",16,650,c,'end')
            label(980,line+16,f"{r['speedup']:.2f}×",16,650,c,'end')
    x=119+9.3*17
    out.append(f'<path d="M{x} 137V366" fill="none" stroke="#b23a20" stroke-width="2.4" stroke-dasharray="4 3"/>')
    label(x,392,'9.3 ms target',15,600,'#9d321c','middle')
    label(391,392,'Both paths deliver track endings, ancestry and hand-back records.',15)
    return '\n'.join(out+['</g></svg>',''])


if __name__=='__main__':
    Path(sys.argv[2]).write_text(render(Path(sys.argv[1])))
