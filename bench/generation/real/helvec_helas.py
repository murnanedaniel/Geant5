"""Screen A: lane versions of the HELAS amplitude routines (names ending in _0), for four helicity combinations at once.

    helvec_helas.py <DHELAS dir> <output .f> NAME [NAME ...]

For NAME in <DHELAS dir>/NAME.f it writes NAMEV. Every complex dummy array X(*) becomes two real arrays XR(4,*) and
XI(4,*) with the lane first, the result VERTEX becomes VR(4) and VI(4), and COUP stays one complex number. The
statements run inside DO L=1,4, written as real arithmetic by cexpr.py, which follows GCC's lowering of complex
operations. The script refuses routines it doesn't recognise."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cexpr import Compiler, wrap


def join(lines):
    out = []
    for l in lines:
        if l[:1] in "Cc*!" or not l.strip():
            continue
        if len(l) > 5 and l[5] not in " 0":
            out[-1] += l[6:].strip()
        else:
            out.append(l.rstrip())
    return out


def lane_routine(path, name):
    st = join(open(path).read().split("\n"))
    m = re.match(r"\s+SUBROUTINE %s\((.*)\)$" % name, st[0])
    if not m:
        sys.exit("refuse: header of %s" % name)
    args = [a.strip() for a in m.group(1).split(",")]
    if args[-2:] != ["COUP", "VERTEX"]:
        sys.exit("refuse: arguments of %s" % name)
    dummies = args[:-2]
    local_arrays, scalars, body = {}, set(), []
    for s in st[1:]:
        t = s.strip()
        if t == "END":
            break
        if t.startswith("IMPLICIT") or t == "COMPLEX*16 CI" or t.startswith("PARAMETER (CI="):
            continue
        md = re.match(r"COMPLEX\*16 (\w+)(\((.*)\))?$", t)
        if md:
            v, dims = md.group(1), md.group(3)
            if v in dummies:
                if dims != "*":
                    sys.exit("refuse: dummy %s of %s" % (v, name))
            elif v in ("VERTEX", "COUP"):
                pass
            elif dims:
                local_arrays[v] = dims
            else:
                scalars.add(v)
            continue
        if not re.match(r"\w+(\([^)]*\))?\s*=", t):
            sys.exit("refuse: statement in %s: %s" % (name, t))
        body.append(t)
    known = {}                     # lattice of local scalars: (re, im) names or None for a known zero

    def resolve(v, idx):
        if v in dummies or v in local_arrays:
            return ("%sR(L,%s)" % (v, idx), "%sI(L,%s)" % (v, idx))
        if v == "COUP":
            return ("COUPR", "COUPI")
        if v in known:
            return known[v]
        raise ValueError("unknown name %s in %s" % (v, name))

    c = Compiler(resolve)
    for t in body:
        lhs, rhs = [x.strip() for x in t.split("=", 1)]
        r, i = c.compile(rhs)
        ml = re.match(r"(\w+)(\((.*)\))?$", lhs)
        v, idx = ml.group(1), ml.group(3)
        if v == "VERTEX":
            c.code.append("VR(L) = %s" % (r or "0D0"))
            c.code.append("VI(L) = %s" % (i or "0D0"))
        elif v in local_arrays:
            c.code.append("%sR(L,%s) = %s" % (v, idx, r or "0D0"))
            c.code.append("%sI(L,%s) = %s" % (v, idx, i or "0D0"))
        elif v in scalars:
            known[v] = (r, i)
        else:
            sys.exit("refuse: assignment to %s in %s" % (v, name))
    temps = sorted(set(re.findall(r"\bQ[RI]\d+\b", "\n".join(c.code))), key=lambda x: (x[1], int(x[2:])))
    argl = []
    for d in dummies:
        argl += [d + "R", d + "I"]
    out = ["      SUBROUTINE %sV(%s)" % (name, ",".join(argl + ["COUP", "VR", "VI"]))]
    out.append("      IMPLICIT NONE")
    out.append("      COMPLEX*16 COUP")
    out.append("      REAL*8 COUPR, COUPI, VR(4), VI(4)")
    for d in dummies:
        out.append("      REAL*8 %sR(4,*), %sI(4,*)" % (d, d))
    for v, dims in local_arrays.items():
        out.append("      REAL*8 %sR(4,%s), %sI(4,%s)" % (v, dims, v, dims))
    for k in range(0, len(temps), 8):
        out.append("      REAL*8 " + ", ".join(temps[k:k + 8]))
    out.append("      INTEGER L")
    out.append("      COUPR = DBLE(COUP)")
    out.append("      COUPI = DIMAG(COUP)")
    out.append("      DO L=1,4")
    for s in c.code:
        out += wrap(s, 8)
    out.append("      ENDDO")
    out.append("      END")
    out.append("")
    return out


if __name__ == "__main__":
    src_dir, out_path, names = sys.argv[1], sys.argv[2], sys.argv[3:]
    out = []
    for name in names:
        if not name.endswith("_0"):
            sys.exit("refuse: %s is not an amplitude routine" % name)
        out += lane_routine(os.path.join(src_dir, name + ".f"), name)
    open(out_path, "w").write("\n".join(out) + "\n")
    print("helvec_helas: %d routines" % len(names))
