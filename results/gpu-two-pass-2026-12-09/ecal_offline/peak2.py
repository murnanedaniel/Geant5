import numpy as np
from stepcmp import CODE
D="runs/steps_62945774"; inv={v:k for k,v in CODE.items()}
for t in ("gamma_3","e_1"):
    A,B=[{k:np.load(f"{D}/{s}_{t}.npz")[k] for k in ("n","names","vol","proc","ppdg","spdg","e1","k")} for s in ("g4","cel")]
    print("==",t)
    for nm,X in (("g4",A),("cel",B)):
        n=int(X["n"]); k=X["k"].astype(float); sl=(X["names"][X["vol"]]=="slice1")&(X["spdg"]==22)&(X["ppdg"]==-11); pk=sl&(abs(k-.511)<.0005)
        print(nm,"511 keV photons from positrons, per event and label:",{inv.get(p,p):round(float((pk&(X["proc"]==p)).sum()/n),3) for p in np.unique(X["proc"][pk])},"all annihilation-labelled %.3f"%((sl&(X["proc"]==CODE.get("annih",-1))).sum()/n), "labelled brem in the peak: share with parent energy after = 0: %.3f"%np.mean(X["e1"][pk&(X["proc"]==CODE["brem"])]==0) if (pk&(X["proc"]==CODE["brem"])).any() else "")
    for lab,pd,cut in (("electrons",11,False),("positrons, peak left out",-11,True),("both, peak left out",0,True),("both, as before",0,False)):
        c=[]
        for X in (A,B):
            k=X["k"].astype(float);E=k+X["e1"]; q=(X["names"][X["vol"]]=="slice1")&(X["proc"]==CODE["brem"])&(X["spdg"]==22)&(E>=.3)&(E<3)&(k>=.5)&(k<1)
            q&=(X["ppdg"]==pd) if pd else (abs(X["ppdg"])==11)
            if cut: q&=~((abs(k-.511)<.0005)&(X["ppdg"]==-11))
            c.append((q.sum(),int(X["n"])))
        (a,na),(b,nb)=c; print("  0.5-1 MeV from %s: %+.2f (%.2f)%%  n %d %d"%(lab,100*(b/nb/(a/na)-1),100*(1/a+1/b)**.5,a,b))
