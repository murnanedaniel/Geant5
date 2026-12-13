"""Compare invocation count and work distribution for the four-device hit run."""
import csv
from pathlib import Path
import sys

source,out=map(Path,sys.argv[1:])
rows=[{k:int(v) for k,v in row.items()} for row in csv.DictReader((source/'sizes.csv').open())]
total={k:sum(r[k] for r in rows) for k in ('tracks','launches')}
small=sum(r['launches'] for r in rows if r['max_tracks']<1024)
work=sum(r['tracks'] for r in rows if r['max_tracks']<1024)
lines=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 460" role="img">',
       '<title>Batch sizes in GPU calorimeter transport</title>',
       '<rect width="880" height="460" fill="#fafbf9"/>',
       '<g font-family="sans-serif" fill="#173348" font-size="15">']
def text(x,y,content,size=15,anchor='start',weight=400):
    lines.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}">{content}</text>')

def bar(x,y,w,h,color):
    lines.append(f'<rect x="{x}" y="{y}" width="{w:.3f}" height="{h}" fill="{color}"/>')

text(24,32,'How much work reaches each launch?',23,weight=700)
text(24,58,f"Batches below 1,024 tracks account for {small/total['launches']:.1%} of launches and {work/total['tracks']:.2%} of track updates.")
text(24,98,'Tracks per launch',14,weight=700)
for x,color,label in [(210,'#0e6478','Share of launches'),(540,'#aa4922','Share of track updates')]:
    bar(x,87,13,13,color)
    text(x+20,98,label,14,weight=700)
for i,row in enumerate(rows):
    low,high=row['min_tracks'],row['max_tracks']
    y=113+i*42
    bar(24,y,832,1,'#d5dedd')
    text(24,y+26,'1' if low==high else f'{low:,} to {high:,}')
    for x,field,color in [(210,'launches','#0e6478'),(540,'tracks','#aa4922')]:
        fraction=row[field]/total[field]
        width=255*fraction
        bar(x,y+12,width,18,color)
        label='&lt;0.01%' if 0<fraction<0.0001 else f'{fraction:.2%}'
        text(x+width+6,y+26,label,14)
text(24,438,f'Job {source.name}, four A100 with output. The 24 warm events include hand-back requests and walked planes.',13)
lines.append('</g></svg>')
out.write_text('\n'.join(lines)+'\n')
