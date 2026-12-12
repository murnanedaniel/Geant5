"""Screen A: four helicity combinations per call in one real-emission file matrix_<n>.f that has helicity reuse A.

    helvec.py <matrix_n.f with A> <n> <output file>

Adds MATRIX_<n>V(P,NHELV,RESV), which evaluates the combinations NHELV(:,1..4) side by side:
  1. per lane, one lane after the other: the external wavefunctions and the currents in their original order, with the
     current table of A; each result that an amplitude reads is copied into WVR/WVI(lane, component, definition), one
     column per definition, because the scalar code reuses its W slots
  2. the amplitudes, through the lane routines of helvec_helas.py
  3. the colour flows (TMP_JAMP, JAMP) and the colour sum in loops over the four lanes, as real arithmetic (cexpr.py);
     a real factor such as CF(J,I) enters as (CF, 0.0) with the full complex product, as GCC computes it
Each lane computes the same operations in the same order as MATRIX_<n>.
SMATRIX<n>_SPLITORDERS keeps its loop for the first point (NTRY < 2). After that it lists the combinations that need a
call (GOODHEL set, T_IDENT not set), calls MATRIX_<n>V for groups of four (a last group repeats its last combination
in the free lanes), and then adds the results to ANS in the original order of the combinations.
The script refuses code it doesn't recognise."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cexpr import Compiler, wrap

src_path, n, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
src = open(src_path).read()
if "G5HR" not in src:
    sys.exit("refuse: no helicity reuse A in this file")
if "G5V_" in src:
    sys.exit("refuse: file was changed already")
lines = src.split("\n")


def find(pat, start=0):
    for i in range(start, len(lines)):
        if re.match(pat, lines[i]):
            return i
    sys.exit("refuse: line not found: " + pat)


# ---- the helicity loop of SMATRIX<n>_SPLITORDERS
so = find(r"      SUBROUTINE SMATRIX%s_SPLITORDERS\(P,ANS\)$" % n)
so_decl = find(r"      SAVE T_SAVE,T_IDENT$", so)
loop0 = find(r"      DO IHEL=1,NCOMB$", so_decl)
loop1 = find(r"      ENDDO$", loop0 + 1)
loop = lines[loop0:loop1 + 1]
if "CALL MATRIX_%s(P ,NHEL(1,IHEL),T)" % n not in "\n".join(loop):
    sys.exit("refuse: helicity loop not recognised")
new_loop = ["      IF (NTRY.LT.2) THEN"] + loop + ["      ELSE"] + """\
        G5V_N=0
        DO IHEL=1,NCOMB
          IF (GOODHEL(IHEL) .AND. T_IDENT(IHEL).LE.0) THEN
            G5V_N=G5V_N+1
            G5V_LIST(G5V_N)=IHEL
          ENDIF
        ENDDO
        DO G5V_G=1,G5V_N,4
          DO G5V_L=1,4
            G5V_H(G5V_L)=G5V_LIST(MIN(G5V_G+G5V_L-1,G5V_N))
            DO I=1,NEXTERNAL
              G5V_NH(I,G5V_L)=NHEL(I,G5V_H(G5V_L))
            ENDDO
          ENDDO
          CALL MATRIX_%sV(P,G5V_NH,G5V_T)
          DO G5V_L=1,MIN(4,G5V_N-G5V_G+1)
            DO I=0,NSQAMPSO
              T_SAVE(G5V_H(G5V_L),I)=G5V_T(G5V_L,I)
            ENDDO
          ENDDO
        ENDDO
        DO IHEL=1,NCOMB
          IF (GOODHEL(IHEL)) THEN
            IF (T_IDENT(IHEL).GT.0) THEN
              DO I=0,NSQAMPSO
                T(I)=T_SAVE(T_IDENT(IHEL),I)
                T_SAVE(IHEL,I)=T(I)
              ENDDO
            ELSE
              DO I=0,NSQAMPSO
                T(I)=T_SAVE(IHEL,I)
              ENDDO
            ENDIF
            DO I=1,NSQAMPSO
              ANS(I)=ANS(I)+T(I)
            ENDDO
          ENDIF
        ENDDO
      ENDIF""".replace("%s", n).split("\n")
so_decls = """\
      INTEGER G5V_N, G5V_G, G5V_L, G5V_LIST(NCOMB), G5V_H(4)
      INTEGER G5V_NH(NEXTERNAL,4)
      REAL*8 G5V_T(4,0:NSQAMPSO)""".split("\n")

# ---- MATRIX_<n>
mt = find(r"      SUBROUTINE MATRIX_%s\(P,NHEL,RES\)$" % n)
mt_code = find(r"C     BEGIN CODE$", mt)
mt_end = find(r"      END$", mt_code)
csum = find(r"      DO I=0,NSQAMPSO$", mt_code)
if csum > mt_end:
    sys.exit("refuse: colour sum not found")
decl = lines[mt + 1:mt_code]
joined_decl = "\n".join(decl).replace("\n     $", "")
par = {k: int(v) for k, v in re.findall(r"\b(NGRAPHS|NWAVEFUNCS|NCOLOR|NAMPSO)\s*=\s*(\d+)", joined_decl)}
ntmp = int(re.search(r"COMPLEX\*16 TMP_JAMP\((\d+)\)", joined_decl).group(1))
for k in ("NGRAPHS", "NWAVEFUNCS", "NCOLOR"):
    if k not in par:
        sys.exit("refuse: parameter %s not found" % k)

# items of the body before the colour sum
call_re = re.compile(r"^\s+CALL ([A-Z0-9_]+)\((.*)\)$")
items = []            # ("scalar", [lines], out slot) | ("amp", name, [slots], coupling, amp index) | ("asg", text)
i = mt_code + 1
while i < csum:
    l = lines[i]
    if not l.strip() or l[:1] in "Cc":
        i += 1
        continue
    if l.startswith("      G5HR_K="):
        j = i + 1
        while lines[j] != "      ENDIF":
            j += 1
        block = lines[i:j + 1]
        calls = [call_re.match(b) for b in block if "CALL " in b]
        if len(calls) != 1 or not calls[0]:
            sys.exit("refuse: cached block at line %d" % (i + 1))
        out = re.findall(r"W\(1,(\d+)\)", calls[0].group(2))[-1]
        items.append(("scalar", block, int(out)))
        i = j + 1
        continue
    m = call_re.match(l)
    if m:
        name, args = m.groups()
        if name.endswith("_0"):
            ma = re.match(r"^((?:W\(1,\d+\),)+)(GC_\d+),AMP\((\d+)\)$", args)
            if not ma:
                sys.exit("refuse: amplitude call at line %d" % (i + 1))
            slots = [int(s) for s in re.findall(r"W\(1,(\d+)\)", ma.group(1))]
            items.append(("amp", name, slots, ma.group(2), int(ma.group(3))))
        else:
            out = re.findall(r"W\(1,(\d+)\)\)$", l.strip())
            if not out:
                sys.exit("refuse: call at line %d" % (i + 1))
            items.append(("scalar", [l], int(out[0])))
        i += 1
        continue
    if re.match(r"^      (TMP_JAMP|JAMP)\(", l):
        text = l.strip()
        i += 1
        while i < csum and len(lines[i]) > 5 and lines[i][5] not in " 0" and lines[i][:1] not in "Cc":
            text += lines[i][6:].strip()
            i += 1
        items.append(("asg", re.sub(r"\s*!.*$", "", text)))
        continue
    sys.exit("refuse: line %d: %s" % (i + 1, l))

# definitions: a new column per scalar item; amplitudes read the latest definition of each slot
cur, ndef, used, plan = {}, 0, set(), []
for it in items:
    if it[0] == "scalar":
        ndef += 1
        cur[it[2]] = ndef
        plan.append(("scalar", it[1], it[2], ndef))
    elif it[0] == "amp":
        try:
            defs = [cur[s] for s in it[2]]
        except KeyError:
            sys.exit("refuse: amplitude reads a slot before it is written")
        used.update(defs)
        plan.append(("amp", it[1], defs, it[3], it[4]))
    else:
        plan.append(it)

# ---- write MATRIX_<n>V
v = []
v.append("      SUBROUTINE MATRIX_%sV(P,NHELV,RESV)" % n)
v += decl
v.append("      INTEGER NHELV(NEXTERNAL,4), L, G5V_I")
v.append("      REAL*8 RESV(4,0:NSQAMPSO), ZR(4), ZI(4)")
v.append("      REAL*8 WVR(4,8,%d), WVI(4,8,%d)" % (ndef, ndef))
v.append("      REAL*8 AMPR(4,NGRAPHS), AMPI(4,NGRAPHS)")
v.append("      REAL*8 TJR(4,%d), TJI(4,%d)" % (ntmp, ntmp))
v.append("      REAL*8 JR(4,NCOLOR,NAMPSO), JI(4,NCOLOR,NAMPSO)")
body = []
body.append("      DO L=1,4")
body.append("        DO G5V_I=1,NEXTERNAL")
body.append("          NHEL(G5V_I)=NHELV(G5V_I,L)")
body.append("        ENDDO")
for p in plan:
    if p[0] != "scalar":
        continue
    body += p[1]
    if p[3] in used:
        body.append("        DO G5V_I=1,8")
        body.append("          WVR(L,G5V_I,%d)=DBLE(W(G5V_I,%d))" % (p[3], p[2]))
        body.append("          WVI(L,G5V_I,%d)=DIMAG(W(G5V_I,%d))" % (p[3], p[2]))
        body.append("        ENDDO")
body.append("      ENDDO")
for p in plan:
    if p[0] != "amp":
        continue
    args = []
    for d in p[2]:
        args += ["WVR(1,1,%d)" % d, "WVI(1,1,%d)" % d]
    body += wrap("CALL %sV(%s,%s,AMPR(1,%d),AMPI(1,%d))" % (p[1], ",".join(args), p[3], p[4], p[4]))


def resolve(name, idx):
    if name == "AMP":
        return ("AMPR(L,%s)" % idx, "AMPI(L,%s)" % idx)
    if name == "TMP_JAMP":
        return ("TJR(L,%s)" % idx, "TJI(L,%s)" % idx)
    if name == "JAMP":
        return ("JR(L,%s)" % idx, "JI(L,%s)" % idx)
    raise ValueError("unknown name %s" % name)


maxtemp = 0
for p in plan:
    if p[0] != "asg":
        continue
    lhs, rhs = [x.strip() for x in p[1].split("=", 1)]
    c = Compiler(resolve)
    r, im = c.compile(rhs)
    maxtemp = max(maxtemp, c.n)
    lr, li = resolve(re.match(r"(\w+)", lhs).group(1), re.match(r"\w+\((.*)\)$", lhs).group(1))
    body.append("      DO L=1,4")
    for s in c.code + ["%s = %s" % (lr, r), "%s = %s" % (li, im)]:
        body += wrap(s, 8)
    body.append("      ENDDO")
temps = ["QR%d" % k for k in range(1, maxtemp + 1)] + ["QI%d" % k for k in range(1, maxtemp + 1)]
for k in range(0, len(temps), 8):
    v.append("      REAL*8 " + ", ".join(temps[k:k + 8]))
v.append("C     ----------")
v.append("C     BEGIN CODE")
v.append("C     ----------")
v += body
v += """\
      DO G5V_I=0,NSQAMPSO
        DO L=1,4
          RESV(L,G5V_I)=0D0
        ENDDO
      ENDDO
      DO M = 1, NAMPSO
        DO I = 1, NCOLOR
          DO L=1,4
            ZR(L)=0D0
            ZI(L)=0D0
          ENDDO
          DO J = 1, NCOLOR
            DO L=1,4
              ZR(L) = ZR(L) + (CF(J,I)*JR(L,J,M) - 0D0*JI(L,J,M))
              ZI(L) = ZI(L) + (CF(J,I)*JI(L,J,M) + 0D0*JR(L,J,M))
            ENDDO
          ENDDO
          DO N = 1, NAMPSO
            DO L=1,4
              RESV(L,SQSOINDEX%s(M,N)) = RESV(L,SQSOINDEX%s(M,N))
     $          + (ZR(L)*JR(L,I,N) - ZI(L)*(-JI(L,I,N)))
            ENDDO
          ENDDO
        ENDDO
      ENDDO
      DO I=1,NSQAMPSO
        DO L=1,4
          RESV(L,0)=RESV(L,0)+RESV(L,I)
        ENDDO
      ENDDO
      END
""".replace("%s", n).split("\n")

# the original colour sum must be the one this code mirrors
orig_csum = "\n".join(l.strip() for l in lines[csum:mt_end + 1] if l.strip())
want = """DO I=0,NSQAMPSO
RES(I)=0D0
ENDDO
DO M = 1, NAMPSO
DO I = 1, NCOLOR
ZTEMP = (0.D0,0.D0)
DO J = 1, NCOLOR
ZTEMP = ZTEMP + CF(J,I)*JAMP(J,M)
ENDDO
DO N = 1, NAMPSO
RES(SQSOINDEX%s(M,N)) = RES(SQSOINDEX%s(M,N)) + ZTEMP
$       *DCONJG(JAMP(I,N))
ENDDO
ENDDO
ENDDO
DO I=1,NSQAMPSO
RES(0)=RES(0)+RES(I)
ENDDO
END""".replace("%s", n)
if orig_csum != want:
    sys.exit("refuse: colour sum differs from the expected form")

out = lines[:so_decl + 1] + so_decls + lines[so_decl + 1:loop0] + new_loop + lines[loop1 + 1:mt_end + 1] + [""] + v \
    + lines[mt_end + 1:]
open(out_path, "w").write("\n".join(out))
print("helvec %s: %d definitions, %d packed, %d amplitudes, %d colour-flow statements, %d temporaries" % (
    n, ndef, len(used), sum(1 for p in plan if p[0] == "amp"), sum(1 for p in plan if p[0] == "asg"), maxtemp))
