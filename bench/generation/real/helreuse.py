"""Prototype A: reuse internal currents across helicity combinations in one generated real-emission file matrix_<n>.f.

    helreuse.py <matrix_n.f> <n> <cache|shadow> <output file>

In MATRIX_<n>, every call that computes an internal current from fewer than all external legs gets a table slot per
helicity setting of the legs it depends on. Within one phase-space point the first helicity combination that needs the
current computes it, later ones copy it. Amplitudes, colour sums and the helicity loop of SMATRIX<n>_SPLITORDERS stay as
they are. The first point of the process (NTRY = 1, where the helicity filter is set) runs without the table.
A point is one call of SMATRIX<n>_SPLITORDERS: it advances a 64-bit counter, and a table entry is valid only if it carries
the current counter (entries start at 0, the counter at 0 and it is advanced before use).
shadow: a reused current is computed again as before, the computed value is kept, and every one of its 8 components is
compared bit for bit with the table entry; G5HR_REPORT<n> prints the counts.
The script refuses code it doesn't recognise: unknown call forms, a current whose output slot is also an input, a W slot read
before it is written, helicity values other than -1 and +1, or a file that was changed already."""
import hashlib, json, re, sys

src_path, n, mode, out_path = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
assert mode in ("cache", "shadow")
src = open(src_path).read()
if "G5HR" in src: sys.exit("refuse: file was changed already")
lines = src.split("\n")

def find(pat, start=0):
    for i in range(start, len(lines)):
        if re.match(pat, lines[i]): return i
    sys.exit("refuse: line not found: " + pat)

so = find(r"      SUBROUTINE SMATRIX%s_SPLITORDERS\(P,ANS\)$" % n)
so_code = find(r"C     BEGIN CODE$", so)
ntry = find(r"      NTRY=NTRY\+1$", so_code)
mt = find(r"      SUBROUTINE MATRIX_%s\(P,NHEL,RES\)$" % n)
mt_code = find(r"C     BEGIN CODE$", mt)
mt_end = find(r"      END$", mt_code)

# helicity table of the process: values must be -1 or +1
joined = src.replace("\n     $", "")
nh = re.findall(r"DATA \(NHEL\(I,\s*\d+\),I=1,(\d+)\) /([^/]*)/", joined)
nleg = int(nh[0][0])
if any(int(v) not in (-1, 1) for _, h in nh for v in h.split(",")): sys.exit("refuse: helicity other than -1, +1")

call_re = re.compile(r"^      CALL ([A-Z0-9_]+)\((.*)\)$")
ext_re = re.compile(r"^P\(0,(\d+)\),(ZERO|MDL_MT),NHEL\((\d+)\),([+-]1\*IC\(\d+\)),W\(1,(\d+)\)$")
cur_re = re.compile(r"^((?:W\(1,\d+\),)+)(GC_\d+),(ZERO|MDL_MT),(ZERO|MDL_WT),W\(1,(\d+)\)$")
amp_re = re.compile(r"^((?:W\(1,\d+\),)+)(GC_\d+),AMP\(\d+\)$")
legs_of = {}            # W slot -> legs of its present definition
sites = []              # (line index, legs, output slot)
ncall = {"ext": 0, "cur": 0, "amp": 0}
for i in range(mt_code, mt_end):
    l = lines[i]
    if "CALL" not in l: continue
    m = call_re.match(l)
    if not m: sys.exit("refuse: call form at line %d" % (i + 1))
    name, args = m.groups()
    e, c, a = ext_re.match(args), cur_re.match(args), amp_re.match(args)
    if e and name in ("VXXXXX", "OXXXXX", "IXXXXX"):
        if e.group(1) != e.group(3): sys.exit("refuse: momentum and helicity of different legs at line %d" % (i + 1))
        legs_of[int(e.group(5))] = frozenset([int(e.group(3))]); ncall["ext"] += 1
    elif c and re.match(r"(VVV1P0_1|VVVV[134]P0_1|FFV1_1|FFV1_2|FFV1P0_3)$", name):
        ins = [int(k) for k in re.findall(r"W\(1,(\d+)\)", c.group(1))]; out = int(c.group(5))
        if out in ins: sys.exit("refuse: output slot is an input at line %d" % (i + 1))
        if any(k not in legs_of for k in ins): sys.exit("refuse: slot read before written at line %d" % (i + 1))
        legs = frozenset().union(*[legs_of[k] for k in ins])
        legs_of[out] = legs; ncall["cur"] += 1
        if len(legs) < nleg: sites.append((i, sorted(legs), out))
    elif a and re.match(r"(VVV1_0|VVVV[134]_0|FFV1_0)$", name):
        ins = [int(k) for k in re.findall(r"W\(1,(\d+)\)", a.group(1))]
        if any(k not in legs_of for k in ins): sys.exit("refuse: slot read before written at line %d" % (i + 1))
        ncall["amp"] += 1
    else:
        sys.exit("refuse: unknown routine or arguments at line %d: %s" % (i + 1, l.strip()))

# table layout
base, tot = [], 0
for _, legs, _ in sites:
    base.append(tot); tot += 2 ** len(legs)

cb = "      INTEGER*8 G5HR_IPT, G5HR_NHIT, G5HR_NMIS\n      LOGICAL G5HR_ON\n      COMMON/G5HR%s/G5HR_IPT, G5HR_NHIT, G5HR_NMIS, G5HR_ON" % n
decl_mt = cb + "\n      INTEGER G5HR_K, G5HR_I\n      COMPLEX*16 G5HR_W(8,%d)\n      INTEGER*8 G5HR_ST(%d)\n      DATA G5HR_ST/%d*0/\n      SAVE G5HR_W, G5HR_ST" % (tot, tot, tot)
if mode == "shadow":
    decl_mt += "\n      INTEGER*8 G5HR_B1, G5HR_B2"
new = {}
for (i, legs, out), b in zip(sites, base):
    key = "+".join("%d*((NHEL(%d)+1)/2)" % (2 ** j, l) for j, l in enumerate(legs))
    call = lines[i]
    store = ["        IF (G5HR_ON) THEN",
             "          DO G5HR_I=1,8",
             "            G5HR_W(G5HR_I,G5HR_K)=W(G5HR_I,%d)" % out,
             "          ENDDO",
             "          G5HR_ST(G5HR_K)=G5HR_IPT",
             "        ENDIF"]
    if mode == "cache":
        hit = ["        DO G5HR_I=1,8", "          W(G5HR_I,%d)=G5HR_W(G5HR_I,G5HR_K)" % out, "        ENDDO"]
    else:
        hit = ["  " + call,
               "        DO G5HR_I=1,8",
               "          G5HR_B1=TRANSFER(DBLE(W(G5HR_I,%d)),1_8)" % out,
               "          G5HR_B2=TRANSFER(DBLE(G5HR_W(G5HR_I,G5HR_K)),1_8)",
               "          IF (G5HR_B1.NE.G5HR_B2) G5HR_NMIS=G5HR_NMIS+1",
               "          G5HR_B1=TRANSFER(DIMAG(W(G5HR_I,%d)),1_8)" % out,
               "          G5HR_B2=TRANSFER(DIMAG(G5HR_W(G5HR_I,G5HR_K)),1_8)",
               "          IF (G5HR_B1.NE.G5HR_B2) G5HR_NMIS=G5HR_NMIS+1",
               "        ENDDO"]
    new[i] = ["      G5HR_K=%d+%s" % (b + 1, key),
              "      IF (G5HR_ON .AND. G5HR_ST(G5HR_K).EQ.G5HR_IPT) THEN",
              "        G5HR_NHIT=G5HR_NHIT+1"] + hit + ["      ELSE", "  " + call] + store + ["      ENDIF"]

out_lines = []
for i, l in enumerate(lines):
    if i == so_code: out_lines += cb.split("\n")
    if i == mt_code: out_lines += decl_mt.split("\n")
    if i in new: out_lines += new[i]; continue
    out_lines.append(l)
    if i == ntry: out_lines += ["      G5HR_IPT=G5HR_IPT+1", "      G5HR_ON=NTRY.GE.2"]
out_lines += ["", "      SUBROUTINE G5HR_REPORT%s()" % n, "      IMPLICIT NONE", cb,
              "      WRITE(*,'(A,I12,A,I12)') 'G5HR%s reused ', G5HR_NHIT," % n,
              "     $  ' differing components ', G5HR_NMIS", "      END",
              "      BLOCK DATA G5HR_INIT%s" % n, "      IMPLICIT NONE", cb,
              "      DATA G5HR_IPT/0/, G5HR_NHIT/0/, G5HR_NMIS/0/", "      DATA G5HR_ON/.FALSE./", "      END", ""]
res = "\n".join(out_lines)
open(out_path, "w").write(res)
info = {"source": src_path, "source_sha256": hashlib.sha256(src.encode()).hexdigest(), "mode": mode, "legs": nleg,
        "calls": ncall, "cached_sites": len(sites), "table_entries": tot, "table_bytes": tot * 8 * 16,
        "output_sha256": hashlib.sha256(res.encode()).hexdigest()}
print(json.dumps(info))
