import uproot,numpy as np,awkward as ak,sys,warnings
warnings.filterwarnings('ignore')
d=sys.argv[1]; names=sys.argv[2].split(','); parts=sys.argv[3].split(',')
c='ECalBarrelCollection'
redge=np.array([0,5,10,20,40,80,160,400,1e5])
for p in parts:
    ref=None
    for n in names:
        try: t=uproot.open(f'{d}/{n}_{p}/out.edm4hep.root')['events']
        except Exception: print(n,p,'no file'); continue
        ks=t.keys(recursive=True); k=lambda s:[x for x in ks if x.endswith(c+s)][0]
        a=t.arrays([k('.energy'),k('.position.x'),k('.position.y'),k('.position.z')]); e,x,y,z=[a[f] for f in a.fields]
        E=[];N=[];L=[];nl=[]
        for i in range(len(e)):
            ei=e[i].to_numpy()*1e3; X=np.stack([x[i].to_numpy(),y[i].to_numpy(),z[i].to_numpy()],1).astype('f8')
            if len(ei)<5: continue
            # axis: energy weighted line through the vertex region, two passes with a cut on the distance
            ax=(X*ei[:,None]).sum(0); ax/=np.linalg.norm(ax)
            for cut in (50,20):
                r=np.linalg.norm(X-np.outer(X@ax,ax),axis=1); m=r<cut
                if m.sum()<3: break
                cen=(X[m]*ei[m,None]).sum(0)/ei[m].sum(); ax=cen/np.linalg.norm(cen)
            r=np.linalg.norm(X-np.outer(X@ax,ax),axis=1)
            E.append(np.histogram(r,redge,weights=ei)[0]); N.append(np.histogram(r,redge)[0])
            dep=X@ax; L.append((dep*ei).sum()/ei.sum())
        E=np.array(E);N=np.array(N); me,mn=E.mean(0),N.mean(0); se,sn=[q.std(0)/len(q)**.5 for q in(E,N)]
        if ref is None:
            ref=(me,mn); print('==',p,'r edges mm',redge[:-1]); print(n,'E MeV',np.round(me,2),'N',np.round(mn,1),'depth %.1f'%np.mean(L)); print('  err% E',np.round(100*se/me,1),'N',np.round(100*sn/mn,1))
        else: print(n.ljust(8),'dE%',np.round(100*(me/ref[0]-1),1),'dN%',np.round(100*(mn/ref[1]-1),1),'depth %.1f'%np.mean(L))
