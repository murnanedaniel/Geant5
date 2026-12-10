"""Same as compare.py for the relativistic model above 1 GeV: formulas of RBDiffXsCalculator.hh and LPMCalculator.hh (Celeritas 0.7.1) against samples of G4eBremsstrahlungRelModel."""
import numpy as np
D="/tmp/sbcmp/out"; me=.51099895; MIG=4*np.pi*2.8179403262e-13*3.8615926796e-11**2; al=1/137.035999; LPMC=al*me**2/(2*2*np.pi*1.973269804e-11)  # MeV/cm, h c = 2 pi hbar c
X0={74:.3798,29:1.436,14:9.370}
def lpm(Z,x0,ne,E,k):
    eps=E/k; El=x0*LPMC; sp=np.sqrt(El/(8*eps*k*abs(eps-1))); s1=(Z**(1/3)/184.15)**2; l1=np.log(2**.5*s1); h=np.log(sp)/l1
    xi=np.where(sp>1,1,np.where(sp>2**.5*s1,1+h-.08*(1-h)*h*(2-h)/l1,2.)); s=sp/np.sqrt(xi); s=s*(1+ne*MIG*E**2/k**2)
    xi=np.where(s>1,1,np.where(s>s1,1+np.log(s)/np.log(s1),2.)); a=.623+.796*s+.658*s*s
    phi=np.where(s<.01,s*(6-6*np.pi*s),np.where(s<1.55,1-np.exp(np.maximum(s*(-6-6*(3-np.pi)*s+s*s/a),-700)),1-.01190476/s**4))
    xi=np.where((xi*phi>1)|(s>.57),1/phi,xi); a=1+3.936*s+4.97*s**2-.05*s**3+7.5*s**4; psi=1-np.exp(np.maximum(s*(-4-8*s/a),-700))
    g=np.where(s<.01,12*s-2*phi,np.where(s<.415827,3*psi-2*phi,np.where(s<1.9156,np.tanh(-.160723+3.755030*s-1.798138*s**2+.672827*s**3-.120772*s**4),1-.0230655/s**4))); return xi,phi,g
for l in open(D+"/info.txt"):
    n,Z,T,cut,ne,_=l.split(); Z=int(float(Z)); T,cut,ne=map(float,(T,cut,ne))
    if T<1000: continue
    E=T+me; lz=np.log(Z); a2=(al*Z)**2; fc=a2*(1/(1+a2)+.20206-.0369*a2+.0083*a2**2-.002*a2**3); dens=MIG*ne*E*E; on=E>X0[Z]*LPMC*np.sqrt(MIG*ne)
    f1=(np.log(184.15)-lz/3-fc)+(np.log(1194.)-2*lz/3)/Z; f2=(1+1/Z)/12; gf=100*me/Z**(1/3); ef=100*me/Z**(2/3)
    def xs(k):
        y=k/E
        if on: xi,phi,g=lpm(Z,X0[Z],ne,E,k); return np.maximum(xi*(y*y/4*g+(1-y+y*y/2)*phi)*f1+(1-y)*f2,0)
        q=y/(E-k); g=gf*q; e=ef*q; p=16.863-2*np.log(1+.311877*g*g)+2.4*np.exp(-.9*g)+1.6*np.exp(-1.5*g); dp=2/(3+19.5*g+18*g*g); s=24.34-2*np.log(1+13.111641*e*e)+2.8*np.exp(-8*e)+1.2*np.exp(-29.2*e); ds=2/(3+120*e+1200*e*e)
        return np.maximum((1-y+.75*y*y)*((p/4-lz/3-fc)+(s/4-2*lz/3)/Z)+(1-y)/8*(dp+ds/Z),0)
    k=np.fromfile(f"{D}/{n}.f4","f4").astype(float); ed=np.geomspace(cut,T,26); ed[0]=cut; ed[-1]=T; P=[]
    for a,b in zip(ed[:-1],ed[1:]): x=np.geomspace(a,b,2001); x[-1]=min(x[-1],T*(1-1e-9)); f=x*x/(x*x+dens)*xs(x); P.append(np.sum((f[1:]+f[:-1])/2*np.diff(np.log(x))))
    P=np.array(P)/sum(P); h=np.histogram(k,ed)[0]; e=h/h.sum(); z=(P/e-1)*np.sqrt(h); d=100*(P/e-1); i=np.argmax(abs(z)); mk=np.sqrt(ed[1:]*ed[:-1])
    print("%-10s E %6g LPM %s chi2 %.0f/%d, largest %+.2f%% (%.1f sigma) at %.3g MeV, mean k %+.3f%%"%(n,T,on,np.sum(z*z),len(h)-1,d[i],z[i],mk[i],100*(np.sum(P*mk)/np.sum(e*mk)-1)))
