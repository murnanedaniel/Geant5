S=(.0173,.0555,.0537); H=.2129; rest=93.8+13.5; gen=23.0
def f(rem): s=sum(a*r for a,r in zip(S,rem)); return (s+H)/(1-2*(sum(S)-s))
def fom(g,F): return (g+rest)/(1-2*F)**2
base=fom(gen,f((1,1,1)))
rows={'1,1,1':((1,1,1),1),'2,1,1 or 1,2,1':((.55,.75,.90),1.6),'2,2,1':((.26,.55,.80),2.4),'4,4,1':((.14,.37,.70),7.0)}
for k,(r,c) in rows.items():
    F=f(r); print(k,'f %.1f%% power %.3f gen %.0f fom %.0f (%+.0f%%) break-even gen %.0f'%(100*F,(1-2*F)**2,gen*c,fom(gen*c,F),100*(fom(gen*c,F)/base-1),base*(1-2*F)**2-rest))
F=f((0,0,0)); print('all S',F,(1-2*F)**2,fom(gen,F)/base-1, base*(1-2*F)**2-rest)
