import sys,time,numpy as np,pyarrow as pa,pyarrow.parquet as pq
sys.path.insert(0,'/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp8/cml/scripts/postprocessing')
pa.set_cpu_count(1)
from pathlib import Path
import convert_calo_digi as c
from utils.jagged import open_tree
import convert_reco_tables as r
d=Path('/pscratch/sd/d/danieltm/geant5_wp8/chain_62938932/new/runs/0')
calls=[]; orig=c.merge_per_particle
def spy(p,e,n): calls.append((p.copy(),e.copy(),n.copy())); return orig(p,e,n)
c.merge_per_particle=spy
t=open_tree(d/'reco_parts/reco_part_000.root'); s=open_tree(d/'edm4hep.root')
ids=r.ddsim_positions(d/'reco_parts/reco_part_000.root',d/'edm4hep.root')[:64]
da=t.arrays(c.digi_branches(),entry_start=0,entry_stop=64); sa=c.read_entries(s,c.sim_branches(),ids)
t0=time.perf_counter(); c.cells_of(da,sa,64); print('cells_of',round(time.perf_counter()-t0,2),'contributions',sum(len(x[0]) for x in calls))
def stable(pid,energy,counts):
    if len(pid)==0: return orig(pid,energy,counts)
    m=int(pid.max())+1; pid=pid.astype(np.int64)
    key=np.repeat(np.arange(len(counts),dtype=np.int64),counts)*m+pid
    o=np.argsort(key,kind='stable'); k=key[o]; new=np.empty(len(k),bool); new[0]=True; np.not_equal(k[1:],k[:-1],out=new[1:])
    g=np.cumsum(new)-1; u=k[new]
    s=np.bincount(g,weights=energy.astype(np.float64)[o]); cu=u//m
    return (u-cu*m).astype(np.uint64),s.astype(np.float32),np.bincount(cu,minlength=len(counts)).astype(np.int64)
def runs(pid,energy,counts):
    # first join neighbours with the same cell and particle into runs, then sort only the runs; the sums stay in order
    if len(pid)==0: return orig(pid,energy,counts)
    m=int(pid.max())+1; pid=pid.astype(np.int64)
    key=np.repeat(np.arange(len(counts),dtype=np.int64),counts)*m+pid
    new=np.empty(len(key),bool); new[0]=True; np.not_equal(key[1:],key[:-1],out=new[1:])
    rk=key[new]; o=np.argsort(rk,kind='stable'); k=rk[o]; n2=np.empty(len(k),bool); n2[0]=True; np.not_equal(k[1:],k[:-1],out=n2[1:])
    gr=np.empty(len(k),np.int64); gr[o]=np.cumsum(n2)-1
    u=k[n2]; s=np.bincount(gr[np.cumsum(new)-1],weights=energy.astype(np.float64)); cu=u//m
    return (u-cu*m).astype(np.uint64),s.astype(np.float32),np.bincount(cu,minlength=len(counts)).astype(np.int64)
for n,f in(('np.unique',orig),('stable',stable),('runs',runs)):
    for rep in range(2):
        t0=time.perf_counter(); out=[f(*x) for x in calls]; dt=time.perf_counter()-t0
    if n=='np.unique': ref=out
    print(n,round(dt,3),'identical',all(a.tobytes()==b.tobytes() and a.dtype==b.dtype for x,y in zip(out,ref) for a,b in zip(x,y)))
for obj in ('calo_cells','particles_full'):
    f=pq.ParquetFile(next((d/obj).glob('*.parquet'))); tb=f.read_row_groups([0,1])
    for n,k in(('now',{}),('lz4',dict(compression='lz4')),('no dictionary, snappy',dict(use_dictionary=False)),('no dictionary, lz4',dict(use_dictionary=False,compression='lz4')),('plain',dict(use_dictionary=False,compression='none'))):
        t0=time.process_time(); o=pa.BufferOutputStream(); pq.write_table(tb,o,row_group_size=128,**k); b=o.getvalue(); w=time.process_time()-t0
        t0=time.process_time(); back=pq.read_table(pa.BufferReader(b),use_threads=False); rd=time.process_time()-t0
        print(obj,n,'write %.2f s read %.2f s  %.0f MB  equal %s'%(w,rd,len(b)/1e6,back.equals(tb)))
