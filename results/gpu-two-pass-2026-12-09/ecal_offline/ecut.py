import numpy as np
from stepcmp import CODE
D="runs/steps_62945774"; t="gamma_3"
X=[{k:np.load(f"{D}/{s}_{t}.npz")[k] for k in ("n","names","vol","proc","ppdg","spdg","e0","e1","k")} for s in ("g4","cel")]
for v in sorted(set(X[0]["names"])):
    r=[]
    for x in X:
        q=(x["names"][x["vol"]]==v)&(x["proc"]==CODE["ioni"])&(x["spdg"]==11); k=x["k"][q].astype(float); r.append((k,int(x["n"])))
    if min(len(k) for k,_ in r)<2000: continue
    m=[k.min() for k,_ in r]; ed=np.geomspace(max(m)*1.0001,1e3,9); h=[np.histogram(k,ed)[0] for k,_ in r]
    print("%-8s lowest delta electron %.5f %.5f MeV, per event %.2f %.2f (%+.2f%% +- %.2f)"%(v,m[0],m[1],len(r[0][0])/r[0][1],len(r[1][0])/r[1][1],100*(len(r[1][0])/r[1][1]/(len(r[0][0])/r[0][1])-1),100*(1/len(r[0][0])+1/len(r[1][0]))**.5)," ".join("%.2g:%+.1f(%.1f)"%(ed[i],100*(h[1][i]/r[1][1]/(h[0][i]/r[0][1])-1),100*(1/h[0][i]+1/h[1][i])**.5) for i in range(8) if min(h[0][i],h[1][i])>100))
