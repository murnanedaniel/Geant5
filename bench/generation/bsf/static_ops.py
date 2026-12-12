#!/usr/bin/env python3
"""Arithmetic of the colour-linked Born routines B_SF_kkk, per helicity, from the generated Fortran (screen B).

For each P* directory and routine: the complex operations of the colour amplitudes (TMP_JAMP, JAMP1, JAMP2), of the
colour contraction (NCOLOR1 x NCOLOR2 terms) and the AMP copies from SAVEAMP. Expressions are numbered by value
(a TMP_JAMP is replaced by the number of its expression), so the same expression under different names counts once.
"union" is the work of a kernel that computes every distinct expression of the directory once; the contraction is
kept per routine, because its colour matrix differs.

    python3 static_ops.py <madgraph_process> <out.json>
"""
import glob, json, os, re, sys

ASG = re.compile(r"^(TMP_JAMP|JAMP1|JAMP2)\((\d+)(?:,\d+)?\)\s*=\s*(.*)$")
REF = re.compile(r"TMP_JAMP\((\d+)\)")


def statements(path, k):
    lines = open(path).read().split("\n")
    start = [i for i, l in enumerate(lines) if re.match(r"\s+SUBROUTINE B_SF_%s\(" % k, l)][0]
    out = []
    for l in lines[start:]:
        if l[:1] in "Cc*!":
            continue
        if len(l) > 5 and l[5] not in " 0":
            out[-1] += l[6:].strip()
            continue
        out.append(re.sub(r"\s*!.*$", "", l.strip()))
    return out


def ops(rhs):
    r = re.sub(r"\d\.\d+D[+-]\d+", "C", rhs)   # constants carry no operator signs
    return r.count("+") + r.count("-") + r.count("*")


def routine(path, k, table):
    st = statements(path, k)
    par = {m.group(1): int(m.group(2)) for s in st for m in re.finditer(r"(NCOLOR1|NCOLOR2|NGRAPHS)\s*=\s*(\d+)", s)}
    names, keys, total = {}, [], 0
    for s in st:
        m = ASG.match(s)
        if not m:
            continue
        kind, idx, rhs = m.groups()
        key = REF.sub(lambda r: "V%d" % names[int(r.group(1))], rhs.replace(" ", ""))
        vid = table.setdefault(key, (len(table), ops(rhs)))[0]
        if kind == "TMP_JAMP":
            names[int(idx)] = vid
        keys.append(key)
        total += ops(rhs)
    contraction = par["NCOLOR1"] * (2 * par["NCOLOR2"] + 2)
    return {"jamp_ops": total, "keys": keys, "contraction_ops": contraction, "amp_copies": par["NGRAPHS"],
            "ncolor": [par["NCOLOR1"], par["NCOLOR2"]]}


def main():
    proc, outp = sys.argv[1], sys.argv[2]
    res = {}
    for d in sorted(glob.glob(os.path.join(proc, "SubProcesses", "P*"))):
        files = sorted(glob.glob(os.path.join(d, "b_sf_*.f")))
        if not files:
            continue
        table, rows = {}, {}
        for f in files:
            k = re.search(r"b_sf_(\d+)\.f$", f).group(1)
            rows[int(k)] = routine(f, k, table)
        distinct = set(key for r in rows.values() for key in r["keys"])
        union = sum(table[key][1] for key in distinct)
        jsum = sum(r["jamp_ops"] for r in rows.values())
        csum = sum(r["contraction_ops"] for r in rows.values())
        asum = sum(r["amp_copies"] for r in rows.values())
        amp = next(iter(rows.values()))["amp_copies"]
        res[os.path.basename(d)] = {
            "routines": len(rows), "ncolor": next(iter(rows.values()))["ncolor"],
            "jamp_ops_sum": jsum, "jamp_ops_union": union, "contraction_ops_sum": csum, "amp_copies_sum": asum,
            "removable_share": (jsum - union + asum - amp) / (jsum + csum + asum),
            "per_routine": {k: {"jamp_ops": r["jamp_ops"], "contraction_ops": r["contraction_ops"]} for k, r in rows.items()}}
    json.dump(res, open(outp, "w"), indent=1)
    for d, r in sorted(res.items(), key=lambda x: -x[1]["jamp_ops_sum"]):
        print(f"{d:18s} routines {r['routines']:3d} colours {r['ncolor']} jamp sum {r['jamp_ops_sum']:6d} union "
              f"{r['jamp_ops_union']:6d} contraction {r['contraction_ops_sum']:6d} copies {r['amp_copies_sum']:5d} "
              f"removable share {r['removable_share']:.3f}")


if __name__ == "__main__":
    main()
