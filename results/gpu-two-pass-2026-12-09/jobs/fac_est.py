import numpy as np, glob, json
R='runs/fac_62943697/'
def it(t,n):
    s=0;w=0;g=0;L=0
    for f in glob.glob(R+t+'/p*.f64'):
        a=np.fromfile(f).reshape(-1,8); d=np.diff(a[:,0]); new=a[1:,5]>3*a[:-1,5]+1000  # first step of a batch holds host work
        s+=d[~new].sum(); g+=d[new].sum(); w+=a[:,3].sum()
    L=sum(json.load(open(f))['event_loop_wall_s'] for f in glob.glob(R+t+'/p?.json'))
    k=1e3/4/n; print('%-14s node-ms: loop %.1f, step iterations %.1f, batch starts %.1f, wait for device %.1f'%(t,L*k,s*k,g*k,w*k)); return s*k
for t,n in (('nosd_4x1_K32',512),('nosd_4x1_K8',256),('nosd_4x1_K1',64),('nomsc_4x1_K8',256)): it(t,n)
K=dict(charged=38.6,neutral=34.2,boundary=29.3,init=16.5,pre=10.6,sec=10.2,rest=5.6+5.3+2.9+1.8+1.7+1.7+1.6+1.5+1.4+.9+.3)
tot=sum(K.values()); rem=5.231*(3.97/4.336)*(1-0.2367/3.726)
w=rem/6.170*K['neutral']+rem/(5.231+.265+.141)*K['boundary']+rem/9.30*K['pre']
print('kernel total %.1f GPU-ms, photon plane steps removed %.2fM of 9.30M; their time %.1f GPU-ms = %.1f node-ms = %.0f%% of kernels'%(tot,rem,w,w/4,100*w/tot))
