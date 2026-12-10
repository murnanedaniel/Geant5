"""Summary of the EM banks: bank.py <dir with w*/bank_*.bin> <events>"""
import numpy as np, glob, sys
dt=np.dtype([('event','i4'),('track','i4'),('parent','i4'),('pdg','i4'),('ptype','i2'),('psub','i2'),('flag','i4'),('x','f8',3),('t','f8'),('e','f8'),('d','f4',3),('w','f4')])
if __name__=='__main__':
    fs=[f for a in sys.argv[1].split(',') for f in glob.glob(a+'/**/bank_*.bin',recursive=True)]; n=int(sys.argv[2])
    b=np.concatenate([np.fromfile(f,dt) for f in fs])
    tr=b['t']-np.linalg.norm(b['x'],axis=1)/299.792458
    print('per event: particles %.0f, bytes %.2f MB, GeV %.1f; tret max %.1f'%(len(b)/n,len(b)*80/n/1e6,b['e'].sum()/n/1e3,tr.max()))
    for f,l in((0,'born'),(1,'entered'),(2,'found')):
        m=b['flag']==f; print(l,'count %.3f energy %.3f  per event %.0f, %.1f GeV'%(m.mean(),b['e'][m].sum()/b['e'].sum(),m.sum()/n,b['e'][m].sum()/n/1e3))
    for (p,s) in [(int(c)//1000,int(c)%1000) for c in np.unique(b['ptype'].astype('i4')*1000+b['psub'])]:
        m=(b['ptype']==p)&(b['psub']==s)&(b['flag']==0)
        if m.sum()>0.005*len(b) or b['e'][m].sum()>0.005*b['e'].sum(): print('  born, process',p,s,'count %.3f energy %.3f'%(m.mean(),b['e'][m].sum()/b['e'].sum()))
    for c in(1e-3,1e-2,1e-1,1,10,100): print('  below %g MeV: count %.3f energy %.4f'%(c,(b['e']<c).mean(),b['e'][b['e']<c].sum()/b['e'].sum()))
    for p in(11,-11,22): m=b['pdg']==p; print('  pdg',p,'count %.3f energy %.3f'%(m.mean(),b['e'][m].sum()/b['e'].sum()))
