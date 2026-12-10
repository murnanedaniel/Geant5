#!/usr/bin/env python3
"""Share of the perf samples inside madevent_mintMC by group of functions, from counts.tsv.gz of generation_profile_job.sh.

    gen_profile_groups.py <counts.tsv.gz> [<out.json>]

The samples are those of the window in which every run generates parton events. The object decides first (libraries are one
group each), then rules on the symbol in order. The JSON holds the 60 largest symbols of every group. A requested frequency without recorded periods gives a
distribution of samples, which is close to that of cycles only within one long-running program.
"""
import collections, gzip, json, re, sys
OBJ = [("loop reduction (Ninja)", r"ninja|avh|oneloop|collier|libcts"), ("mathematical library", r"^libm\.|libmvec"),
       ("C library, loader, Fortran runtime", r"^libc\.|^ld-|gfortran|libgcc|libstdc"), ("clustering and scales", r"fastjet"), ("object without a name", r"^\[unknown\]$")]
SYM = [("loop coefficients", r"^update_wl|loop_coefs|^sloopmatrix|l\dp?\d?_|^ml5|loop_"),
       ("helicity amplitudes", r"^(ffv|vvv|vvvv|ffs|gggg)\d|^[oiv]xxxxx_|^gghgg"),
       ("Born and colour-linked Born", r"^born_|^b_sf_|^sborn|^sqsoindexb"),
       ("real emission: diagrams and colour sums", r"^s?matrix_?\d"),
       ("loop reduction (Ninja)", r"ninja|avh|collier|^cts|^dp_|kinematic_matrix"),
       ("clustering and scales", r"cluster|sudakov|alphas|update_valid|gamma_|newton|dgauss|scale|fastjet"),
       ("madevent itself, no symbol", r"^\[unknown\]$")]
f = gzip.open(sys.argv[1], "rt"); head = f.readline().strip("# \n"); c = collections.Counter(); s = collections.defaultdict(collections.Counter); every = 0
for l in f:
    a, _, comm, obj, sym = l.rstrip("\n").split("\t"); a = int(a); every += a
    if not comm.startswith("madevent") or not a: continue
    g = next((n for n, r in OBJ if re.search(r, obj, re.I)), None) or next((n for n, r in SYM if re.search(r, sym, re.I)), "other")
    c[g] += a; s[g][sym] += a
n = sum(c.values()); assert n, "no samples of madevent in the window"
print("%s; %d samples in the window, %d inside madevent_mintMC" % (head, every, n))
for k, v in c.most_common(): print("%-42s %5.1f%%  %s" % (k, 100 * v / n, ", ".join(x for x, _ in s[k].most_common(4))[:90]))
u = sum(x["[unknown]"] for x in s.values()); print("function unresolved in any group: %.1f%%" % (100 * u / n))
if len(sys.argv) > 2: json.dump({"source": head, "samples_window": every, "samples_madevent": n, "unresolved_share": u / n, "share": {k: v / n for k, v in c.most_common()}, "symbols": {k: dict(v.most_common(60)) for k, v in s.items()}}, open(sys.argv[2], "w"), indent=1)
