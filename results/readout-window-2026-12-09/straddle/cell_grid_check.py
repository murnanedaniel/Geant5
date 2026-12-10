# distance between a stored cell position and the points of its cell: local frame of the sensitive slice
import sys, numpy as np, uproot, ROOT, dd4hep
f=sys.argv[1]
d=dd4hep.Detector.getInstance(); d.fromXML('/opt/odd/xml/OpenDataDetector.xml')
vm=d.volumeManager(); t=uproot.open(f)['events']; rng=np.random.default_rng(1)
for c,pitch in(('ECalBarrelCollection',5.1),('ECalEndcapCollection',5.1),('HCalBarrelCollection',30.),('HCalEndcapCollection',30.)):
    g=lambda x:t[f'{c}/{c}.{x}'].array(library='np')[0]
    ids,xs=g('cellID'),np.stack([g('position.'+a) for a in'xyz'],1)
    off=[];thin=[];ext=[]
    for i in rng.choice(len(ids),min(2000,len(ids)),False):
        ctx=vm.lookupContext(int(ids[i]))

        w=np.array(xs[i]/10,dtype=float)
        loc=ctx.worldToLocal(ROOT.Math.XYZVector(*w)); l=10*np.array([loc.x(),loc.y(),loc.z()])
        off.append(l)
    off=np.array(off); k=off/pitch; r=np.abs(k-np.round(k))*pitch
    print(c,'sampled',len(off),'max distance from a grid node per local axis (mm)',r.max(0).round(4),'max |local| per axis',np.abs(off).max(0).round(3))
