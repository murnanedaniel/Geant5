"""Event errors describe the reference, stream dispersion describes the device."""
import csv
import math
import statistics
import sys

def shift(reference,test):
    ratio=sum(test)/sum(reference)
    err=statistics.stdev(y-ratio*x for x,y in zip(reference,test))/math.sqrt(len(test))/statistics.mean(reference)
    return 100*(ratio-1),200*err

with open('paths.csv') as f:
    data={(int(r['group']),int(r['event']),int(r['stream'])):r for r in csv.DictReader(f)}
assert len(data)==4*16*65
with open(sys.argv[1]) as f:
    gpu,=[r for r in csv.DictReader(f) if r['metric']=='15_11_1']
with open('projection.csv','x',newline='') as f:
    output=csv.writer(f,lineterminator='\n')
    output.writerow(['group','accepted','fallback','original_pct','original_two_se_pct','ensemble_pct',
                     'ensemble_two_se_pct','stream_sd_pct','ensemble_mc_se_pct'])
    for k,name in enumerate(['all','boundary','new_interior','continuing_interior']):
        base=[data[k,e,0] for e in range(16)]
        ref=[float(r['reference_mm']) for r in base]
        original=[float(r['replay_mm']) for r in base]
        matrix=[[float(data[k,e,j]['replay_mm']) for e in range(16)] for j in range(1,65)]
        means=list(map(statistics.mean,zip(*matrix)))
        sd=statistics.stdev(100*sum(row)/sum(ref) for row in matrix)
        if k==0:
            for label,values in [('cpu_mean',ref),('gpu_mean',original)]:
                error=100*(statistics.mean(values)/float(gpu[label])-1)
                print(label,'vs job 63102402 (%)',error)
                assert abs(error)<0.001
        output.writerow([name,sum(int(r['count']) for r in base),sum(int(r['fallback']) for r in base),
                         *shift(ref,original),*shift(ref,means),sd,sd/8])
