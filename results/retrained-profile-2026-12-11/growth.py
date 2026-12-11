import json,glob,math
import numpy as np
H='/pscratch/sd/d/danieltm/geant5_wp2/retrain/'
for d,t in (('63013933','5_base_2048'),('63013934','2_base_2048'),('63013933','6_both_2048'),('63013934','1_both_2048')):
    R=[];dif=[];q=[]
    for f in sorted(glob.glob(H+d+'/workers_'+t+'/*.json')):
        b=json.load(open(f)); ev=b['events']; R.append([e['rss_kb']/1048576 for e in ev])
        c={e['event']:e for e in ev}; assert sorted(c)==list(range(2048)), (min(c),max(c),len(c))
        x=np.array([c[i]['cycle_cpu_s'] for i in range(2048)])
        skip=32
        a,z=x[skip:1024],x[1024+skip:]
        dif.append(100*(z.sum()/a.sum()-1)); q.append([x[i:i+256].sum() for i in range(0,2048,256)])
    q=np.array(q).mean(0)/256
    R=np.array(R); m=R.mean(0); n=np.arange(1,2049); p=np.polyfit(n[1024:],m[1024:],1)
    w=[]
    for r in R:
        pp=np.polyfit(n[1024:],r[1024:],1); w.append(np.polyval(pp,4096))
    print(d,t,'RSS',{k:round(float(m[k-1]),2) for k in (256,512,1024,1536,2048)},'slope %.3f MB/ev'%(p[0]*1024),'line at 4096 %.2f (worst %.2f), max now %.2f'%(np.polyval(p,4096),max(w),R.max()))
    print('   CPU second half vs first: %+.2f%% (%.2f)'%(np.mean(dif),np.std(dif,ddof=1)/4),'by 256 events',[round(float(v),2) for v in q], 'ratio', [round(float(q[i+4]/q[i]),4) for i in range(4)])
