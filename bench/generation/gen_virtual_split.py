#!/usr/bin/env python3
"""Splits the virtual samples of a call-stack profile (gen_fold_stacks.py) into parts
(docs/benchmarks/generation_virtual_split.md).

    gen_virtual_split.py <stacks.tsv.gz> <node-ms per event of the generation> <out.json>

A sample is virtual by the rule of gen_born_split.py. Its part is the first rule that matches any of its frames:
multiple-precision code (mp_ frames), Ninja reduction (a frame in libninja or the wrapper ninja_*), scalar integrals,
loop numerator, then the rest.
"""
import collections, gzip, json, re, sys

VIRT_SYM = re.compile(r"^(binothlha|sloopmatrix|ml5_|ninja|update_wl|loop_)", re.I)
VIRT_OBJ = re.compile(r"ninja|avh|libcts|collier|iregi|MadLoop", re.I)
NUM = re.compile(r"^(create_loop_coefs|coef_construction_|update_wl_|loop_ct_calls_|helas_calls_)", re.I)
HELAS = re.compile(r"^(ffv|vvv|vvvv|vvs|vss|ffs|sss|ixxxxx|oxxxxx|vxxxxx|sxxxxx)\w*_$", re.I)


def part(syms, objs):
    if any(re.match(r"^mp_|.*_mp_", s, re.I) for s in syms):
        return "multiple-precision code"
    if any("libninja" in o for o in objs) or any(s.lower().startswith("ninja_") for s in syms):
        return "Ninja reduction"
    if any("avh_olo" in o for o in objs):
        return "scalar integrals"
    low = [s.lower() for s in syms]
    if any(NUM.match(s) for s in low):
        return "loop numerator"
    if "sloopmatrix_" in low:
        k = low.index("sloopmatrix_")
        if any(HELAS.match(s) for s in low[k + 1:]):
            return "loop numerator"
    return "the rest"


stacks, gen_ms, outp = sys.argv[1], float(sys.argv[2]), sys.argv[3]
tot = 0
parts = collections.Counter()
entry = collections.Counter()
leaves = collections.defaultdict(collections.Counter)
for l in gzip.open(stacks, "rt"):
    if l.startswith("#"):
        continue
    c, sub, st = l.rstrip("\n").split("\t")
    c = int(c)
    tot += c
    fr = st.split(";")
    syms = [f.rsplit("@", 1)[0] for f in fr]
    objs = [f.rsplit("@", 1)[-1] for f in fr]
    if not (any(VIRT_SYM.match(s) for s in syms) or any(VIRT_OBJ.search(o) for o in objs)):
        continue
    p = part(syms, objs)
    parts[p] += c
    leaves[p][fr[-1][:90]] += c
    e = [s for s in syms if s.lower().startswith("sloopmatrix")]
    entry[e[0] if e else "(no sloopmatrix frame)"] += c
virt = sum(parts.values())
out = {"samples": tot, "virtual_samples": virt, "virtual_share": virt / tot, "virtual_node_ms": virt / tot * gen_ms,
       "parts": {p: {"samples": n, "share_of_virtual": n / virt, "node_ms": n / tot * gen_ms,
                     "top_leaves": leaves[p].most_common(8)} for p, n in parts.most_common()},
       "entry_points": {k: v / virt for k, v in entry.most_common()}}
json.dump(out, open(outp, "w"), indent=1)
print("virtual: %.1f%% of samples, %.2f node-ms per event" % (100 * virt / tot, virt / tot * gen_ms))
for p, n in parts.most_common():
    print("  %-28s %5.1f%% of virtual  %.2f node-ms" % (p, 100 * n / virt, n / tot * gen_ms))
print("entry points:", {k: round(v, 3) for k, v in entry.most_common(4)})
