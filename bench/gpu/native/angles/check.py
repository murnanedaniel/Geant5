from statistics import mean,stdev
import csv,math
with open('angle.csv') as f:
    data=[{k:float(v) for k,v in row.items()} for row in csv.DictReader(f)]
assert len(data)==16
sums={k:sum(r[k] for r in data) for k in data[0]}
err=max(r['max'] for r in data)
print('total',sums,'max_component',err)
for k in ('model','fresh'):
    ratio=sums[k]/sums['ref']
    z=[r[k]-ratio*r['ref'] for r in data]
    print(k,'shift_pct',100*(ratio-1),'two_se_pct',200*stdev(z)*4/sums['ref'])
assert sums['photo']==4232009 and sums['above']==917567 and sums['trials']==32*917567
assert abs(sums['ref']-184804.5813095827)<1.e-6
assert sums['emitted']>917567 and not sums['disagree'] and err<1e-9
