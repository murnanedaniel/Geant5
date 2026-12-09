import uproot,os,glob,numpy as np,sys
S=os.environ['PSCRATCH']+'/geant5_wp5/'
def load(d):
    out={}
    for w in sorted(glob.glob(S+d+'/*/edm4hep.root')):
        f=uproot.open(w)['events']
        keys=[k for k in f.keys() if k.endswith('.energy') or k.endswith('.eDep') or k=='MCParticles/MCParticles.PDG']
        arrs=f.arrays(keys,library='np')
        for k in keys:
            c=k.split('/')[0]
            out.setdefault(c+':n',[]).extend(len(x) for x in arrs[k])
            if 'PDG' not in k: out.setdefault(c+':E',[]).extend(float(np.sum(x)) for x in arrs[k])
    return {k:np.array(v,float) for k,v in out.items()}
a=load('screen_62928113/g4_8x8'); b=load('screen_62928545/celer_8x8')
print('events',len(a['MCParticles:n']),len(b['MCParticles:n']))
for k in sorted(a):
    if 'Contributions' in k or a[k].sum()==0: continue
    d=b[k]-a[k]; m=a[k].mean()
    print(f"{k:34s} g4 {m:12.4f} celer {b[k].mean():12.4f} diff {100*d.mean()/m:+7.2f}% +- {100*d.std(ddof=1)/np.sqrt(len(d))/m:.2f}")
