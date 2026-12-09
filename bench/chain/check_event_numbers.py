import sys, glob, uproot
bad = 0
for arm in ("ref", "cand"):
    for w in range(32):
        f = "%s/%s/runs/%d/edm4hep.root" % (sys.argv[1], arm, w)
        ev = uproot.open(f)["events"]["EventHeader/EventHeader.eventNumber"].array(library="np")
        ids = [int(x[0]) for x in ev]
        if ids != list(range(8 * w, 8 * w + 8)):
            bad += 1; print(arm, w, ids)
print("bad", bad)
