"""Plot clocks only where event identities, record coverage and device count agree."""
from html import escape
import json
from pathlib import Path
import sys

root,out=map(Path,sys.argv[1:])
small=json.loads((root/'63107919/phased_distinct/summary.json').read_text())
big=json.loads((root/'63108094/summary.json').read_text())
assert small['counts']==big['ordered']['counts']==big['balanced']['counts']
samples=[('8 events, input order','63107919',small),('16 events, input order','63108094',big['ordered']),
         ('16 events, energy balanced','63108094',big['balanced'])]
blue='#165e70'
pale='#adbfca'
text='#153146'
muted='#4b6576'
accent='#a13c20'
lines=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 432" role="img">',
       '<title>Time to transport and deliver the same 128 events</title>',
       '<desc>Each configuration includes full birth records and hit scoring. Overlap helps in all three cases. All exceed the target before host processing of returns.</desc>',
       '<rect width="960" height="432" fill="#f9fbfc"/>',
       '<g font-family="system-ui, sans-serif" fill="'+text+'">']
def label(x,y,s,size=15,color=text,weight=400,anchor='start'):
    lines.append(f'<text x="{x:.2f}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(s)}</text>')

def bar(x,y,w,h,fill):
    lines.append(f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="{h}" rx="2" fill="{fill}"/>')

def pos(t):
    return 285+30*t

label(26,36,'What changes the delivery time?',25,weight=700)
label(26,64,'Same 128 events on four A100s, including hits, secondary births, track ends and returns',17,muted)
for i,(name,color) in enumerate([('Serial copies',pale),('Overlapping copies',blue)]):
    x=26+166*i
    bar(x,88,18,13,color)
    label(x+26,100,name,15,weight=600)
label(932,100,'Median ms per event',15,muted,600,'end')
for t in [0,5,10,15,20]:
    x=pos(t)
    bar(x,127,1,235,'#d0dde5')
    label(x,384,str(t),14,muted,400,'middle')
for index,(name,job,item) in enumerate(samples):
    y=140+77*index
    label(26,y+18,name,16,weight=600)
    label(26,y+40,'Job '+job,14,muted)
    for j,(key,col) in enumerate([('sequential',pale),('overlap',blue)]):
        value=item[key]['median_ms']
        bar(pos(0),y+25*j,pos(value)-pos(0),19,col)
        label(pos(value)+9,y+15+25*j,f'{value:.2f}',15,text,600)
x=pos(9.3)
lines.append(f'<path d="M{x} 126 V362" fill="none" stroke="{accent}" stroke-width="2.5" stroke-dasharray="6 4"/>')
label(x,120,'9.3 ms',14,accent,700,'middle')
label(26,415,'The clock ends when the host has the records. Input packing and Geant4 continuation are separate.',14,muted)
lines.append('</g></svg>')
out.write_text('\n'.join(lines)+'\n')
