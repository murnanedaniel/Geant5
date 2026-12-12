"""Upper bound of helicity recycling in a MadGraph real-emission MATRIX_n routine.
For every CALL in the helicity routine, the external legs it depends on; with perfect reuse a call is evaluated once per
distinct helicity tuple of those legs over the good helicities, against once per good helicity today.
    helbound.py matrix_1.f [good helicity count per leg pattern: all]"""
import re, sys, itertools
src = open(sys.argv[1]).read()
body = src.split("SUBROUTINE MATRIX_1(P,NHEL,RES)" if "MATRIX_1(" in src else "SUBROUTINE MATRIX")[1]
body = re.split(r"\n\s+END\s*\n", body)[0]
body = re.sub(r"\n     \$ ?", "", body)             # join continuation lines
nhel = re.findall(r"DATA \(NHEL\(I,\s*(\d+)\),I=1,(\d+)\) /([^/]*)/", src.replace("\n     $", ""))
hels = [tuple(int(x) for x in h[2].split(",")) for h in nhel]
nleg = int(nhel[0][1]) if nhel else 0
slot = {}                                      # W slot -> frozenset of legs
calls = []                                     # (name, legs, kind)
for m in re.finditer(r"CALL\s+(\w+)\(([^\n]*)\)", body):
    name, args = m.group(1), m.group(2)
    if not re.match(r"[A-Z0-9]+_?\w*", name): continue
    ws = [int(k) for k in re.findall(r"W\(1,(\d+)\)", args)]
    ext = re.search(r"NHEL\((\d+)\)", args)
    if ext:
        legs = frozenset([int(ext.group(1))]); slot[ws[-1]] = legs; calls.append((name, legs, "ext")); continue
    if "AMP(" in args:
        legs = frozenset().union(*[slot[w] for w in ws]); calls.append((name, legs, "amp")); continue
    if ws:
        legs = frozenset().union(*[slot[w] for w in ws[:-1]]); slot[ws[-1]] = legs; calls.append((name, legs, "cur"))
print("legs", nleg, "helicity combinations", len(hels), "calls", len(calls),
      "external", sum(k == "ext" for _, _, k in calls), "currents", sum(k == "cur" for _, _, k in calls), "amplitudes", sum(k == "amp" for _, _, k in calls))
for label, good in (("all helicities", hels),):
    N = len(good); today = len(calls) * N
    uniq = sum(len({tuple(h[l - 1] for l in sorted(legs)) for h in good}) for _, legs, _ in calls)
    by = {}
    for _, legs, k in calls:
        u = len({tuple(h[l - 1] for l in sorted(legs)) for h in good}); a = by.setdefault(k, [0, 0]); a[0] += N; a[1] += u
    print(label, "evaluations today", today, "with full reuse", uniq, "ratio %.3f" % (uniq / today))
    for k, (t, u) in by.items(): print("   %-4s today %8d  reuse %8d  ratio %.3f" % (k, t, u, u / t))

# Amplitude split: AMP = W_k . J(other wavefunctions). J is identified by the vertex routine, the coupling, the position of
# the contracted argument and the definitions (numbered in order, never reused) of the other wavefunctions in their order.
# The contraction stays once per helicity.
defn = {}; ndef = 0; jset = {}; contr = 0
for m in re.finditer(r"CALL\s+(\w+)\(([^\n]*)\)", body):
    name, args = m.group(1), m.group(2)
    ws = [int(k) for k in re.findall(r"W\(1,(\d+)\)", args)]
    coup = tuple(re.findall(r"\b(GC_\w+|R2_\w+|UV\w*)\b", args))
    ext = re.search(r"NHEL\((\d+)\)", args)
    if ext:
        ndef += 1; defn[ws[-1]] = (frozenset([int(ext.group(1))]), ndef); continue
    if "AMP(" in args:
        ids = [defn[w] for w in ws]
        k = max(range(len(ids)), key=lambda i: len(ids[i][0]))      # contract with the wavefunction of most legs
        key = (name, coup, k, tuple(ids[i][1] for i in range(len(ids)) if i != k))
        jset[key] = frozenset().union(*[ids[i][0] for i in range(len(ids)) if i != k]); contr += 1; continue
    if ws:
        legs = frozenset().union(*[defn[w][0] for w in ws[:-1]]); ndef += 1; defn[ws[-1]] = (legs, ndef)
N = len(hels)
ju = sum(len({tuple(h[l - 1] for l in sorted(legs)) for h in hels}) for legs in jset.values())
print("amplitude split: distinct currents J %d, their evaluations with reuse %d (today %d amplitude calls), contractions %d" % (len(jset), ju, contr * N, contr * N))
cur = sum(len({tuple(h[l - 1] for l in sorted(legs)) for h in hels}) for _, legs, k in calls if k != "amp")
for c in (0.1, 0.2, 0.3):
    print("   contraction cost %.1f of a vertex call: vertex work with reuse / today = %.3f" % (c, (cur + ju + c * contr * N) / (len(calls) * N)))

# Last-value cache per call site, helicity combinations in the order of the NHEL data: a current is computed again only when
# one of its legs changed since the previous combination.
order = [h for _, h in sorted(zip([int(x[0]) for x in nhel], hels))]
lv = 0
for _, legs, k in calls:
    if k == "amp": lv += N; continue
    prev = None
    for h in order:
        t = tuple(h[l - 1] for l in sorted(legs))
        if t != prev: lv += 1; prev = t
print("last-value cache in the order of the helicity loop: evaluations %d of %d, currents and externals only %d of %d" % (
    lv, len(calls) * N, lv - sum(N for _, _, k in calls if k == "amp"), sum(N for _, _, k in calls if k != "amp")))
