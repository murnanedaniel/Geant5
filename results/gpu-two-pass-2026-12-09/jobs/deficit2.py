import uproot,numpy as np,sys,os
d=sys.argv[1]
cols=['ECalBarrelCollection','ECalEndcapCollection','HCalBarrelCollection','HCalEndcapCollection']
def load(n,p):
    t=uproot.open(f'{d}/{n}_{p}/out.edm4hep.root')['events']; r={}
    keys=t.keys(recursive=True)
    for c in cols:
        k=[x for x in keys if x.endswith(c+'.energy')]
        if k: r[c]=t[k[0]].array(library='ak')
    return r
import awkward as ak
for p in ('gamma','e-'):
    ref=None
    print('==',p)
    for n in ('g4','g4u','celu','g4un','celun','g4um','celum','g4up','celup'):
        try: r=load(n,p)
        except Exception as ex: print(n,ex); continue
        a=r['ECalBarrelCollection']; e=ak.sum(a,axis=1).to_numpy()*1e3; row=[e]
        edges=[0,1e-6,1e-5,2e-5,5e-5,1e-4,2e-4,5e-4,1e-3,1e9]   # GeV
        for lo in edges[:-1]: row.append(ak.sum(a>lo,axis=1).to_numpy().astype(float))
        row.append(ak.sum(a==0,axis=1).to_numpy().astype(float))
        row.append(ak.sum(r['HCalBarrelCollection'],axis=1).to_numpy()*1e3)
        M=np.array([x.mean() for x in row]); S=np.array([x.std()/len(x)**.5 for x in row])
        if ref is None: ref=(M,S); print('thresholds MeV',[x*1e3 for x in edges[:-1]]); print('g4 values',np.round(M,2)); print('rel err %',np.round(100*S/M,2)); continue
        print(n.ljust(7),'E %+.2f%%'%(100*(M[0]/ref[0][0]-1)),'cells>thr %',np.round(100*(M[1:10]/ref[0][1:10]-1),1),'zeroE cells',round(M[10],2),'HCal',round(M[11],3))
