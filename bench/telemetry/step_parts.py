#!/usr/bin/env python3
"""Where the time of calorimeter e-/e+ goes, below the lean electron manager.
  step_parts.py stacks_ctx.tsv.gz [region regex] [depth]
Rows: count, particle, subdetector, stack (root first). Stacks without a root frame are left out and counted."""
import collections, gzip, re, sys
f, reg = sys.argv[1], re.compile(sys.argv[2] if len(sys.argv) > 2 else "ECal|HCal")
depth = int(sys.argv[3]) if len(sys.argv) > 3 else 2
tot = cut = all_ = em = 0
tree = collections.Counter(); self_ = collections.Counter()
outside = collections.Counter()
for l in gzip.open(f, "rt"):
    if l[0] == "#": continue
    n, p, s, st = l.rstrip("\n").split("\t", 3); n = int(n); all_ += n
    if st.startswith("[cut]"): cut += n; continue
    if p not in ("e-", "e+") or not reg.search(s): continue
    em += n
    fr = [x.split("@")[0] for x in st.split(";")]
    idx = [i for i, x in enumerate(fr) if "G5ElectronManager" in x]
    if not idx: outside[fr[min(2, len(fr) - 1)]] += n; continue
    i = idx[-1]; below = fr[i + 1:]
    if not below: tree[("[manager self] " + fr[i],)] += n; self_[("[manager self] " + fr[i],)] += n; continue
    for d in range(1, depth + 1):
        if len(below) >= d: tree[tuple(below[:d])] += n
        if len(below) == d: self_[tuple(below[:d])] += n
print("samples %d, without root %d (%.1f%%), e+- in %s with root %d (%.2f%% of rooted)" % (all_, cut, 100. * cut / all_, reg.pattern, em, 100. * em / (all_ - cut)))
print("outside the manager: %.2f%% of e+- calo" % (100. * sum(outside.values()) / em), outside.most_common(5))
for k, n in sorted(tree.items(), key=lambda kv: (-tree[kv[0][:1]], kv[0][:1], len(kv[0]), -kv[1])):
    if len(k) == 1 or n >= 0.002 * em:
        print("%s%6.2f  self %5.2f  %s" % ("    " * (len(k) - 1), 100. * n / em, 100. * self_[k] / em, k[-1]))
