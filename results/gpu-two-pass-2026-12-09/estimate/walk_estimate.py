"""What a slab walk on the device could save, and the route total that follows. All in node-ms per event.
Inputs: job 62943697 (diag_4x1_K8, nosd_4x1_K32), 62947111, 62947462, 62943452, 62945360. Nothing here is a timing of a walk."""
steps = {"photon": 6.170, "e-": 2.574, "e+": .552}          # million steps per event on the device
cross = {"photon": 5.231, "e-": .265, "e+": .141}           # of which end at a boundary
ms = dict(charged=38.6, photon=34.2, boundary=29.3, start=16.5, pre=10.6, secondaries=10.2, rest=5.6+5.3+2.9+1.8+1.7+1.7+1.6+1.5+1.4+.9+.3)  # GPU-ms per event by kernel
tot = sum(ms.values()); S = sum(steps.values()); C = sum(cross.values())
walk = 4.49                                                  # million photon steps that end at an ECal plane inside a stack and can become arithmetic
def share(nphot, ncross): return (nphot / steps["photon"] * ms["photon"] + ncross / C * ms["boundary"] + ncross / S * ms["pre"]) / tot
f = share(walk, walk); fall = share(cross["photon"], C)
print("steps %.2fM, crossings %.2fM (photon %.2f, e- %.2f, e+ %.2f); kernels %.0f GPU-ms" % (S, C, cross["photon"], cross["e-"], cross["e+"], tot))
print("per step, ns of one GPU: photon step %.1f, charged step %.1f, boundary %.1f, pre-step %.1f" % (ms["photon"]/steps["photon"], ms["charged"]/(steps["e-"]+steps["e+"]), ms["boundary"]/C, ms["pre"]/S))
print("share of kernel time: walkable photon steps %.1f%%, every crossing of every particle %.1f%%" % (100*f, 100*fall))
nofield, gate = 27.0, 36.2                                   # steady without field; whole event loop in the gate with field
fixed = 980e-6 * 3774 / 128 / 4 * 1e3                        # launch cost of the iterations, 32 events per batch
lo, hi = f*(nofield-fixed) - 1.1, f*nofield - .1; more = (1-f)*fixed/2   # low: the launch cost of the iterations stays as it is
print("saving %.1f to %.1f after the arithmetic of the walk (0.1 to 1.1); iterations cost %.1f in launches, half as many would save %.1f more" % (lo, hi, fixed, more))
start_gate, start_long = 46/(4*1280)*1e3, 46/(4*8192)*1e3    # 46 s per process
first_meas, first_long = 30.7, 26.1 + (30.7-26.1)/2          # 512 and 1,024 events per process, with start-up and tail
merge = 4.7
def row(n, *p):
    t = sum(p); print("%-58s first %.1f, second %.1f, its start %.1f, merge %.1f: %.1f | CPU 85 to 90: %.2f to %.2f times" % (n, *p, t, 85/t, 90/t)); return t
row("as measured", first_meas, gate, start_gate, merge)
row("long processes", first_long, gate, start_long, merge)
row("with the walk, unfavourable", first_long-1.3, gate-lo, start_long, merge)
c = row("with the walk, central", first_long-2.3, gate-(lo+hi)/2, start_long, merge)
b = row("with the walk, all favourable", first_long-3.4, gate-hi-more, start_long, merge)
row("central, plus the photonuclear hand-back (11)", first_long-2.3, gate-(lo+hi)/2+11, start_long, merge)
row("all favourable, plus the hand-back", first_long-3.4, gate-hi-more+11, start_long, merge)
print("needed for 1.5 times: %.1f to %.1f" % (85/1.5, 90/1.5))
