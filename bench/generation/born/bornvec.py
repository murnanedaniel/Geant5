#!/usr/bin/env python3
"""Born screen: four helicity configurations per call in BORN of one born.f (after screen A, which adds the lane HELAS
routines to matrix_1.f of the same directory).

    bornvec.py <born.f> <output file>

BORN(P,NHEL,HELL,ANS,BORNS) evaluates, for one helicity IHEL of SBORN_SPLITORDERS, the configuration NHEL and, when the
FKS parent is a gluon (GLU_IJ > 0), the same configuration with that gluon's helicity flipped. Each configuration fills
its own slot of BORNS from zero. The script adds:
  BORN_V(P,NHELV,COLV,AMPR,AMPI,JR,JI,BL): four configurations side by side. Per lane, one lane after the other, the
    external wavefunctions and the currents in their original order (scalar HELAS); each result an amplitude reads is
    copied into WVR/WVI(lane, component, definition). Then the amplitudes through the lane routines of screen A, or, when
    CALCULATEDBORN is set, the saved amplitudes SAVEAMP(:,COLV(lane)). Then the colour flows (TMP_JAMP, JAMP) and the
    colour sum of BORNS from zero, in loops over the lanes as real arithmetic (cexpr.py) that follows GCC's lowering of
    complex operations.
  BORN_POST(HELL,LB,LF,...,ANS,BORNS): the rest of BORN for one helicity, scalar and in the original order: the stores
    into SAVEAMP, the sums into AMP2 and JAMP2, JAMPH, BORNS(:,0), ANS(1) and the colour sum of ANS(2).
  In SBORN_SPLITORDERS the helicity loop is kept for the first two points of an FKS configuration (NTRY < 2), when GLU_IJ
  is 0, and in mode "scalar". Otherwise the helicities that the loop would pass to BORN are listed in order, packed two
  per call of BORN_V (lanes: helicity 1, its flip, helicity 2, its flip; a last single helicity repeats itself in lanes 3
  and 4), and BORN_POST and the loop's own sums and GOODHEL updates follow in the original order.
Mode, from the environment variable G5BV_MODE, read once per process:
  vec (default), scalar, check (both paths on the same state; the scalar result is kept; every output compared bit for
  bit), time (blocks of G5BV_BLOCK points alternate between the two paths, each timed with CPU_TIME).
Counters go to g5bv_<pid>_log.txt in the channel directory every 100 points that reach the new code.
The script refuses code it does not recognise."""
import os, re, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "real"))
from cexpr import Compiler, wrap

src_path, out_path = sys.argv[1], sys.argv[2]
src = open(src_path).read()
if "G5BV_" in src or "G5SAV_VER" in src:
    sys.exit("refuse: file was changed already")
lines = src.split("\n")


def find(pat, start=0, stop=None):
    for i in range(start, stop or len(lines)):
        if re.match(pat, lines[i]):
            return i
    sys.exit("refuse: line not found: " + pat)


def stripped(a, b):
    return "\n".join(l.strip() for l in lines[a:b] if l.strip() and l[:1] not in "Cc")


# ---- BORN
bt = find(r"      SUBROUTINE BORN\(P,NHEL,HELL,ANS,BORNS\)$")
b_code = find(r"C     BEGIN CODE$", bt)
b_end = find(r"      END$", b_code)
decl = lines[bt + 1:b_code]
jd = "\n".join(decl).replace("\n     $", "")
par = {k: int(v) for k, v in re.findall(r"\b(NGRAPHS|NWAVEFUNCS|NCOLOR|NAMPSO|NSQAMPSO)\s*=\s*(\d+)", jd)}
if par.get("NAMPSO") != 1 or par.get("NSQAMPSO") != 1:
    sys.exit("refuse: NAMPSO or NSQAMPSO is not 1")
ntmp = re.search(r"COMPLEX\*16 TMP_JAMP\((\d+)\)", jd)
ntmp = int(ntmp.group(1)) if ntmp else 1
h0 = find(r"          IF \(\.NOT\. CALCULATEDBORN\) THEN$", b_code, b_end)
save = find(r"            DO I=1,NGRAPHS$", h0, b_end)
cf = find(r"C         JAMPs contributing to orders", save, b_end)
cs = find(r"          DO M = 1, NAMPSO$", cf, b_end)
want_head = """JAMP(:,:) = (0D0,0D0)
GLU_IJ = IJ_VALUES(NFKSPROCESS)
DO I = 1, NSQAMPSO
ANS(1,I)=0D0
ANS(2,I)=0D0
BORNS(1,I)=0D0
BORNS(2,I)=0D0
ENDDO
BORNS(1,0)=0D0
BORNS(2,0)=0D0
IF (GLU_IJ.NE.0) THEN
BACK_HEL = NHEL(GLU_IJ)
IF (BACK_HEL.NE.0) THEN
STEP_HEL=-2*BACK_HEL
ELSE
STEP_HEL=1
ENDIF
ELSE
BACK_HEL=0
STEP_HEL=1
ENDIF
DO IHEL=BACK_HEL,-BACK_HEL,STEP_HEL
IF (GLU_IJ.NE.0) THEN
COND_IJ=IHEL.EQ.BACK_HEL.OR.NHEL(GLU_IJ).NE.0
ELSE
COND_IJ=IHEL.EQ.BACK_HEL
ENDIF
IF (COND_IJ) THEN
IF (GLU_IJ.NE.0) THEN
IF (NHEL(GLU_IJ).NE.0) NHEL(GLU_IJ) = IHEL
ENDIF
IF (.NOT. CALCULATEDBORN) THEN"""
if stripped(b_code + 1, h0 + 1) != want_head:
    sys.exit("refuse: head of BORN differs from the expected form")
want_save = """DO I=1,NGRAPHS
IF(IHEL.EQ.BACK_HEL)THEN
SAVEAMP(I,HELL)=AMP(I)
ELSEIF(IHEL.EQ.-BACK_HEL)THEN
SAVEAMP(I,HELL+SKIP(NFKSPROCESS))=AMP(I)
ELSE
WRITE(*,*) 'ERROR #1 in born.f'
STOP
ENDIF
ENDDO
ELSEIF (CALCULATEDBORN) THEN
DO I=1,NGRAPHS
IF(IHEL.EQ.BACK_HEL)THEN
AMP(I)=SAVEAMP(I,HELL)
ELSEIF(IHEL.EQ.-BACK_HEL)THEN
AMP(I)=SAVEAMP(I,HELL+SKIP(NFKSPROCESS))
ELSE
WRITE(*,*) 'ERROR #1 in born.f'
STOP
ENDIF
ENDDO
ENDIF"""
if stripped(save, cf) != want_save:
    sys.exit("refuse: saved amplitudes of BORN differ from the expected form")
want_tail = """DO M = 1, NAMPSO
DO I = 1, NCOLOR
ZTEMP = (0.D0,0.D0)
DO J = 1, NCOLOR
ZTEMP = ZTEMP + CF(J,I)*JAMP(J,M)
ENDDO
DO N = 1, NAMPSO
BORNS(2-(1+BACK_HEL*IHEL)/2,SQSOINDEXB(M,N))=BORNS(2
$           -(1+BACK_HEL*IHEL)/2,SQSOINDEXB(M,N))+ZTEMP
$           *DCONJG(JAMP(I,N))
ENDDO
ENDDO
ENDDO
DO I = 1, NGRAPHS
AMP2(I)=AMP2(I)+AMP(I)*DCONJG(AMP(I))
ENDDO
DO J = 1,NAMPSO
DO I = 1, NCOLOR
JAMP2(I,J)=JAMP2(I,J)+JAMP(I,J)*DCONJG(JAMP(I,J))
JAMPH(2-(1+BACK_HEL*IHEL)/2,I,J)=JAMP(I,J)
ENDDO
ENDDO
ENDIF
ENDDO
DO I = 1, NSQAMPSO
BORNS(1,0)=BORNS(1,0)+BORNS(1,I)
BORNS(2,0)=BORNS(2,0)+BORNS(2,I)
ANS(1,I) = BORNS(1,I) + BORNS(2,I)
ENDDO
DO M = 1, NAMPSO
DO I = 1, NCOLOR
ZTEMP = (0.D0,0.D0)
DO J = 1, NCOLOR
ZTEMP = ZTEMP + CF(J,I)*JAMPH(2,J,M)
ENDDO
DO N = 1, NAMPSO
ANS(2,SQSOINDEXB(M,N))= ANS(2,SQSOINDEXB(M,N)) + ZTEMP
$       *DCONJG(JAMPH(1,I,N))
ENDDO
ENDDO
ENDDO
IF (GLU_IJ.NE.0) NHEL(GLU_IJ) = BACK_HEL
END"""
if stripped(cs, b_end + 1) != want_tail:
    sys.exit("refuse: colour sums of BORN differ from the expected form")

# HELAS calls of BORN
call_re = re.compile(r"^\s+CALL ([A-Z0-9_]+)\((.*)\)$")
items = []
for i in range(h0 + 1, save):
    l = lines[i]
    if not l.strip() or l[:1] in "Cc":
        continue
    m = call_re.match(l)
    if not m:
        sys.exit("refuse: line %d in the amplitudes: %s" % (i + 1, l))
    name, args = m.groups()
    if name.endswith("_0"):
        ma = re.match(r"^((?:W\(1,\d+\),)+)(GC_\d+),AMP\((\d+)\)$", args)
        if not ma:
            sys.exit("refuse: amplitude call at line %d" % (i + 1))
        items.append(("amp", name, [int(s) for s in re.findall(r"W\(1,(\d+)\)", ma.group(1))], ma.group(2), int(ma.group(3))))
    else:
        out = re.findall(r"W\(1,(\d+)\)\)$", l.strip())
        if not out:
            sys.exit("refuse: call at line %d" % (i + 1))
        items.append(("scalar", [l.replace("            ", "        ", 1)], int(out[0])))
# colour flows
asg = []
i = cf + 1
while i < cs:
    l = lines[i]
    if not l.strip() or l[:1] in "Cc":
        i += 1
        continue
    if not re.match(r"^\s+(TMP_JAMP|JAMP)\(", l):
        sys.exit("refuse: line %d in the colour flows: %s" % (i + 1, l))
    text = l.strip()
    i += 1
    while i < cs and len(lines[i]) > 5 and lines[i][5] not in " 0" and lines[i][:1] not in "Cc":
        text += lines[i][6:].strip()
        i += 1
    asg.append(re.sub(r"\s*!.*$", "", text))

# lane routines of screen A in matrix_1.f
m1 = open(os.path.join(os.path.dirname(src_path), "matrix_1.f")).read()
need = sorted({it[1] for it in items if it[0] == "amp"})
missing = [n for n in need if "SUBROUTINE %sV(" % n not in m1]
if missing:
    sys.exit("refuse: no lane routines for %s in matrix_1.f (apply screen A first)" % missing)

cur, ndef, used, plan = {}, 0, set(), []
for it in items:
    if it[0] == "scalar":
        ndef += 1
        cur[it[2]] = ndef
        plan.append(("scalar", it[1], it[2], ndef))
    else:
        try:
            defs = [cur[s] for s in it[2]]
        except KeyError:
            sys.exit("refuse: amplitude reads a slot before it is written")
        used.update(defs)
        plan.append(("amp", it[1], defs, it[3], it[4]))

# declarations of BORN without its arguments' declarations
keep = []
for l in decl:
    keep.append(l)
dj = "\n".join(keep)
for pat in [r"      REAL\*8 P\(0:3,NEXTERNAL-1\),BORNS\(2,0:NSQAMPSO\)\n", r"      INTEGER NHEL\(NEXTERNAL-1\), HELL\n",
            r"      COMPLEX\*16 ANS\(2,NSQAMPSO\)\n"]:
    if not re.search(pat, dj + "\n"):
        sys.exit("refuse: declaration not found: " + pat)
    dj = re.sub(pat, "", dj + "\n", count=1).rstrip("\n")
base_decl = dj.split("\n")

# ---- BORN_V
v = ["      SUBROUTINE BORN_V(P,NHELV,COLV,AMPR,AMPI,JR,JI,BL)"] + base_decl
v += ["      REAL*8 P(0:3,NEXTERNAL-1)",
      "      INTEGER NHELV(NEXTERNAL-1,4), COLV(4), NHEL(NEXTERNAL-1), L, G5V_I",
      "      REAL*8 AMPR(4,NGRAPHS), AMPI(4,NGRAPHS)",
      "      REAL*8 JR(4,NCOLOR), JI(4,NCOLOR), BL(4), ZR(4), ZI(4)",
      "      REAL*8 WVR(4,8,%d), WVI(4,8,%d)" % (max(ndef, 1), max(ndef, 1)),
      "      REAL*8 TJR(4,%d), TJI(4,%d)" % (ntmp, ntmp)]
body = ["      IF (.NOT. CALCULATEDBORN) THEN", "      DO L=1,4", "        DO G5V_I=1,NEXTERNAL-1",
        "          NHEL(G5V_I)=NHELV(G5V_I,L)", "        ENDDO"]
for p in plan:
    if p[0] != "scalar":
        continue
    body += p[1]
    if p[3] in used:
        body += ["        DO G5V_I=1,8",
                 "          WVR(L,G5V_I,%d)=DBLE(W(G5V_I,%d))" % (p[3], p[2]),
                 "          WVI(L,G5V_I,%d)=DIMAG(W(G5V_I,%d))" % (p[3], p[2]),
                 "        ENDDO"]
body.append("      ENDDO")
for p in plan:
    if p[0] != "amp":
        continue
    args = []
    for d in p[2]:
        args += ["WVR(1,1,%d)" % d, "WVI(1,1,%d)" % d]
    body += wrap("CALL %sV(%s,%s,AMPR(1,%d),AMPI(1,%d))" % (p[1], ",".join(args), p[3], p[4], p[4]))
body += ["      ELSE", "      DO I=1,NGRAPHS", "        DO L=1,4", "          AMPR(L,I)=DBLE(SAVEAMP(I,COLV(L)))",
         "          AMPI(L,I)=DIMAG(SAVEAMP(I,COLV(L)))", "        ENDDO", "      ENDDO", "      ENDIF"]


def resolve(name, idx):
    if name == "AMP":
        return ("AMPR(L,%s)" % idx, "AMPI(L,%s)" % idx)
    if name == "TMP_JAMP":
        return ("TJR(L,%s)" % idx, "TJI(L,%s)" % idx)
    if name == "JAMP":
        m = re.match(r"(\d+),1$", idx)
        if not m:
            raise ValueError("JAMP index %s" % idx)
        return ("JR(L,%s)" % m.group(1), "JI(L,%s)" % m.group(1))
    raise ValueError("unknown name %s" % name)


maxtemp = 0
for a in asg:
    lhs, rhs = [x.strip() for x in a.split("=", 1)]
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
# BORNS(slot,1) starts from zero for every configuration: ZTEMP = ZTEMP + CF*JAMP with CF as (CF, 0.0), then
# BORNS = BORNS + ZTEMP*DCONJG(JAMP), real part, as GCC computes them
body += """\
      DO L=1,4
        BL(L)=0D0
      ENDDO
      DO I = 1, NCOLOR
        DO L=1,4
          ZR(L)=0D0
          ZI(L)=0D0
        ENDDO
        DO J = 1, NCOLOR
          DO L=1,4
            ZR(L) = ZR(L) + (CF(J,I)*JR(L,J) - 0D0*JI(L,J))
            ZI(L) = ZI(L) + (CF(J,I)*JI(L,J) + 0D0*JR(L,J))
          ENDDO
        ENDDO
        DO L=1,4
          BL(L) = BL(L) + (ZR(L)*JR(L,I) - ZI(L)*(-JI(L,I)))
        ENDDO
      ENDDO
      END
""".split("\n")
v += ["C     ----------", "C     BEGIN CODE", "C     ----------"] + body

# ---- BORN_POST: the rest of BORN for the lanes LB (configuration NHEL, slot 1) and LF (gluon flipped, slot 2)
post_decl = base_decl
pst = ["      SUBROUTINE BORN_POST(HELL,LB,LF,AMPR,AMPI,JR,JI,BL,ANS,BORNS)"] + post_decl
pst += ["      INTEGER HELL, LB, LF, LANE(2), K",
        "      REAL*8 AMPR(4,NGRAPHS), AMPI(4,NGRAPHS)",
        "      REAL*8 JR(4,NCOLOR), JI(4,NCOLOR), BL(4)",
        "      REAL*8 BORNS(2,0:NSQAMPSO)",
        "      COMPLEX*16 ANS(2,NSQAMPSO)",
        "C     ----------", "C     BEGIN CODE", "C     ----------"]
pst += """\
      LANE(1)=LB
      LANE(2)=LF
      GLU_IJ = IJ_VALUES(NFKSPROCESS)
      DO I = 1, NSQAMPSO
        ANS(1,I)=0D0
        ANS(2,I)=0D0
        BORNS(1,I)=0D0
        BORNS(2,I)=0D0
      ENDDO
      BORNS(1,0)=0D0
      BORNS(2,0)=0D0
      DO K=1,2
        DO I=1,NGRAPHS
          AMP(I)=DCMPLX(AMPR(LANE(K),I),AMPI(LANE(K),I))
        ENDDO
        IF (.NOT. CALCULATEDBORN) THEN
          DO I=1,NGRAPHS
            IF (K.EQ.1) THEN
              SAVEAMP(I,HELL)=AMP(I)
            ELSE
              SAVEAMP(I,HELL+SKIP(NFKSPROCESS))=AMP(I)
            ENDIF
          ENDDO
        ENDIF
        DO J = 1, NCOLOR
          JAMP(J,1)=DCMPLX(JR(LANE(K),J),JI(LANE(K),J))
        ENDDO
        BORNS(K,1)=BL(LANE(K))
        DO I = 1, NGRAPHS
          AMP2(I)=AMP2(I)+AMP(I)*DCONJG(AMP(I))
        ENDDO
        DO J = 1,NAMPSO
          DO I = 1, NCOLOR
            JAMP2(I,J)=JAMP2(I,J)+JAMP(I,J)*DCONJG(JAMP(I,J))
            JAMPH(K,I,J)=JAMP(I,J)
          ENDDO
        ENDDO
      ENDDO
      DO I = 1, NSQAMPSO
        BORNS(1,0)=BORNS(1,0)+BORNS(1,I)
        BORNS(2,0)=BORNS(2,0)+BORNS(2,I)
        ANS(1,I) = BORNS(1,I) + BORNS(2,I)
      ENDDO
      DO M = 1, NAMPSO
        DO I = 1, NCOLOR
          ZTEMP = (0.D0,0.D0)
          DO J = 1, NCOLOR
            ZTEMP = ZTEMP + CF(J,I)*JAMPH(2,J,M)
          ENDDO
          DO N = 1, NAMPSO
            ANS(2,SQSOINDEXB(M,N))= ANS(2,SQSOINDEXB(M,N)) + ZTEMP
     $       *DCONJG(JAMPH(1,I,N))
          ENDDO
        ENDDO
      ENDDO
      END
""".split("\n")

# ---- SBORN_SPLITORDERS: the helicity loop
so = find(r"      SUBROUTINE SBORN_SPLITORDERS\(P1,ANS\)$")
so_code = find(r"C     BEGIN CODE$", so)
so_end = find(r"      END$", so_code)
l0 = find(r"      HEL_FAC=1D0$", so_code, so_end) + 1
if lines[l0] != "      DO IHEL=1,NCOMB":
    sys.exit("refuse: helicity loop of SBORN_SPLITORDERS not found")
l1 = find(r"      DO I=1,NSQAMPSO$", l0, so_end) - 1
if lines[l1] != "      ENDDO":
    sys.exit("refuse: end of the helicity loop not found")
want_loop = """DO IHEL=1,NCOMB
COND_IJ=SKIP(NFKSPROCESS).EQ.0
IF (.NOT.COND_IJ) COND_IJ=COND_IJ.OR.NHEL(GLU_IJ,IHEL)
$   .EQ.NHEL(GLU_IJ,1)
IF (COND_IJ) THEN
IF ((GOODHEL(IHEL,NFKSPROCESS) .OR. GOODHEL(IHEL
$     +SKIP(NFKSPROCESS),NFKSPROCESS) .OR. NTRY(NFKSPROCESS) .LT.
$      2) ) THEN
CALL BORN(P1,NHEL(1,IHEL),IHEL,T,BORNS)
DO I=1,NSQAMPSO
ANS(1,I)=ANS(1,I)+T(1,I)
ANS(2,I)=ANS(2,I)+T(2,I)
ENDDO
IF ( BORNS(1,0).NE.0D0 .AND. .NOT. GOODHEL(IHEL
$       ,NFKSPROCESS) ) THEN
GOODHEL(IHEL,NFKSPROCESS)=.TRUE.
ENDIF
IF ( BORNS(2,0).NE.0D0 .AND. .NOT. GOODHEL(IHEL
$       +SKIP(NFKSPROCESS),NFKSPROCESS) ) THEN
GOODHEL(IHEL+SKIP(NFKSPROCESS),NFKSPROCESS)=.TRUE.
ENDIF
ENDIF
ENDIF
ENDDO"""
got = "\n".join(l.strip() for l in lines[l0:l1 + 1] if l.strip() and l[:1] not in "Cc" and not l.strip().startswith("!"))
if got != want_loop:
    sys.exit("refuse: helicity loop of SBORN_SPLITORDERS differs from the expected form")
loop = lines[l0:l1 + 1]
vec_loop = """\
        G5V_N=0
        DO IHEL=1,NCOMB
          IF (NHEL(GLU_IJ,IHEL).EQ.NHEL(GLU_IJ,1)) THEN
            IF (GOODHEL(IHEL,NFKSPROCESS) .OR. GOODHEL(IHEL
     $        +SKIP(NFKSPROCESS),NFKSPROCESS)) THEN
              G5V_N=G5V_N+1
              G5V_LIST(G5V_N)=IHEL
            ENDIF
          ENDIF
        ENDDO
        DO G5V_G=1,G5V_N,2
          DO G5V_K=0,1
            G5V_H=G5V_LIST(MIN(G5V_G+G5V_K,G5V_N))
            DO I=1,NEXTERNAL-1
              G5V_NH(I,2*G5V_K+1)=NHEL(I,G5V_H)
              G5V_NH(I,2*G5V_K+2)=NHEL(I,G5V_H)
            ENDDO
            G5V_NH(GLU_IJ,2*G5V_K+2)=-NHEL(GLU_IJ,G5V_H)
            G5V_COL(2*G5V_K+1)=G5V_H
            G5V_COL(2*G5V_K+2)=G5V_H+SKIP(NFKSPROCESS)
          ENDDO
          CALL BORN_V(P1,G5V_NH,G5V_COL,G5V_AR,G5V_AI,G5V_JR,G5V_JI,
     $      G5V_BL)
          DO G5V_K=0,MIN(1,G5V_N-G5V_G)
            IHEL=G5V_LIST(G5V_G+G5V_K)
            CALL BORN_POST(IHEL,2*G5V_K+1,2*G5V_K+2,G5V_AR,G5V_AI,
     $        G5V_JR,G5V_JI,G5V_BL,T,BORNS)
            DO I=1,NSQAMPSO
              ANS(1,I)=ANS(1,I)+T(1,I)
              ANS(2,I)=ANS(2,I)+T(2,I)
            ENDDO
            IF ( BORNS(1,0).NE.0D0 .AND. .NOT. GOODHEL(IHEL
     $       ,NFKSPROCESS) ) THEN
              GOODHEL(IHEL,NFKSPROCESS)=.TRUE.
            ENDIF
            IF ( BORNS(2,0).NE.0D0 .AND. .NOT. GOODHEL(IHEL
     $       +SKIP(NFKSPROCESS),NFKSPROCESS) ) THEN
              GOODHEL(IHEL+SKIP(NFKSPROCESS),NFKSPROCESS)=.TRUE.
            ENDIF
          ENDDO
        ENDDO""".split("\n")
# check mode: state before, the vector path, its outputs, the state restored, the scalar path, comparison
new = """\
      IF (G5V_MODE.EQ.0) CALL G5BV_INIT(G5V_MODE,G5V_BLOCK)
      G5V_USE=NTRY(NFKSPROCESS).GE.2 .AND. GLU_IJ.NE.0 .AND.
     $  SKIP(NFKSPROCESS).NE.0 .AND. G5V_MODE.NE.2
      IF (G5V_USE) G5V_USE=NHEL(GLU_IJ,1).NE.0
      G5V_VEC=.FALSE.
      G5V_D=0
      IF (G5V_USE) THEN
        G5V_PTS=G5V_PTS+1
        IF (G5V_MODE.EQ.4) THEN
          G5V_VEC=MOD((G5V_PTS-1)/G5V_BLOCK,2).EQ.0
          CALL CPU_TIME(G5V_T0)
        ELSE
          G5V_VEC=.TRUE.
        ENDIF
      ENDIF
      IF (G5V_USE .AND. G5V_MODE.EQ.3) THEN
        G5V_SAMP=SAVEAMP
        G5V_SAMP2=AMP2
        G5V_SJAMP2=JAMP2
        G5V_SGOOD=GOODHEL(:,NFKSPROCESS)
        G5V_SANS=ANS
%(VEC)s
        G5V_VAMP=SAVEAMP
        G5V_VAMP2=AMP2
        G5V_VJAMP2=JAMP2
        G5V_VGOOD=GOODHEL(:,NFKSPROCESS)
        G5V_VANS=ANS
        SAVEAMP=G5V_SAMP
        AMP2=G5V_SAMP2
        JAMP2=G5V_SJAMP2
        GOODHEL(:,NFKSPROCESS)=G5V_SGOOD
        ANS=G5V_SANS
%(LOOP)s
        G5V_D=0
        IF (ANY(TRANSFER(SAVEAMP,(/1_8/)).NE.
     $    TRANSFER(G5V_VAMP,(/1_8/)))) G5V_D=G5V_D+1
        IF (ANY(TRANSFER(AMP2,(/1_8/)).NE.
     $    TRANSFER(G5V_VAMP2,(/1_8/)))) G5V_D=G5V_D+2
        IF (ANY(TRANSFER(JAMP2,(/1_8/)).NE.
     $    TRANSFER(G5V_VJAMP2,(/1_8/)))) G5V_D=G5V_D+4
        IF (ANY(GOODHEL(:,NFKSPROCESS).NEQV.G5V_VGOOD)) G5V_D=G5V_D+8
        IF (ANY(TRANSFER(ANS,(/1_8/)).NE.
     $    TRANSFER(G5V_VANS,(/1_8/)))) G5V_D=G5V_D+16
        G5V_NCHK=G5V_NCHK+1
        IF (G5V_D.NE.0) G5V_NDIF=G5V_NDIF+1
        DO I=1,5
          IF (BTEST(G5V_D,I-1)) G5V_NDIFK(I)=G5V_NDIFK(I)+1
        ENDDO
      ELSEIF (G5V_USE .AND. G5V_VEC) THEN
%(VEC)s
      ELSE
%(LOOP)s
      ENDIF
      IF (G5V_USE .AND. G5V_MODE.EQ.4) THEN
        CALL CPU_TIME(G5V_T1)
        IF (G5V_VEC) THEN
          G5V_TV=G5V_TV+(G5V_T1-G5V_T0)
          G5V_NV=G5V_NV+1
        ELSE
          G5V_TS=G5V_TS+(G5V_T1-G5V_T0)
          G5V_NS=G5V_NS+1
        ENDIF
      ENDIF
C     counters every 100 points and at once after a difference;
C     the plain vector mode (1) writes none
      IF (G5V_USE .AND. G5V_MODE.NE.1 .AND. (MOD(G5V_PTS,100).EQ.0
     $  .OR. G5V_D.NE.0)) CALL G5BV_LOG(G5V_MODE,
     $  G5V_PTS,G5V_NCHK,G5V_NDIF,G5V_NDIFK,G5V_NV,G5V_TV,G5V_NS,G5V_TS)""" % {
    "VEC": "\n".join(vec_loop), "LOOP": "\n".join(loop)}
so_decls = """\
      INTEGER G5V_N, G5V_G, G5V_K, G5V_H, G5V_LIST(NCOMB), G5V_D
      INTEGER G5V_NH(NEXTERNAL-1,4), G5V_COL(4)
      REAL*8 G5V_AR(4,NGRAPHS), G5V_AI(4,NGRAPHS), G5V_JR(4,24)
      REAL*8 G5V_JI(4,24), G5V_BL(4)
      INTEGER G5V_MODE, G5V_BLOCK
      INTEGER*8 G5V_PTS, G5V_NCHK, G5V_NDIF, G5V_NDIFK(5)
      INTEGER*8 G5V_NV, G5V_NS
      REAL*8 G5V_T0, G5V_T1, G5V_TV, G5V_TS
      LOGICAL G5V_USE, G5V_VEC
      DOUBLE COMPLEX G5V_SAMP(NGRAPHS,MAX_BHEL)
      DOUBLE COMPLEX G5V_VAMP(NGRAPHS,MAX_BHEL)
      DOUBLE PRECISION G5V_SAMP2(NGRAPHS), G5V_VAMP2(NGRAPHS)
      DOUBLE PRECISION G5V_SJAMP2(0:24,0:NAMPSO)
      DOUBLE PRECISION G5V_VJAMP2(0:24,0:NAMPSO)
      LOGICAL G5V_SGOOD(NCOMB), G5V_VGOOD(NCOMB)
      COMPLEX*16 G5V_SANS(2,0:NSQAMPSO), G5V_VANS(2,0:NSQAMPSO)
      SAVE G5V_MODE, G5V_BLOCK, G5V_PTS, G5V_NCHK, G5V_NDIF, G5V_NDIFK
      SAVE G5V_NV, G5V_NS, G5V_TV, G5V_TS
      DATA G5V_MODE /0/, G5V_PTS /0/, G5V_NCHK /0/, G5V_NDIF /0/
      DATA G5V_NDIFK /5*0/, G5V_NV /0/, G5V_NS /0/
      DATA G5V_TV /0D0/, G5V_TS /0D0/""".split("\n")
if par["NCOLOR"] != 24:
    so_decls = [d.replace("(4,24)", "(4,%d)" % par["NCOLOR"]) for d in so_decls]
    new = new
helpers = """
      SUBROUTINE G5BV_INIT(MODE,BLOCK)
C     Born screen: mode from G5BV_MODE (vec 1, scalar 2, check 3, time 4) and block length from G5BV_BLOCK
      IMPLICIT NONE
      INTEGER MODE, BLOCK, ST
      CHARACTER*32 V
      MODE=1
      CALL GET_ENVIRONMENT_VARIABLE('G5BV_MODE',V,STATUS=ST)
      IF (ST.EQ.0) THEN
        IF (V.EQ.'scalar') MODE=2
        IF (V.EQ.'check') MODE=3
        IF (V.EQ.'time') MODE=4
      ENDIF
      BLOCK=1000
      CALL GET_ENVIRONMENT_VARIABLE('G5BV_BLOCK',V,STATUS=ST)
      IF (ST.EQ.0) READ(V,*) BLOCK
      END

      SUBROUTINE G5BV_LOG(MODE,PTS,NCHK,NDIF,NDIFK,NV,TV,NS,TS)
      IMPLICIT NONE
      INTEGER MODE
      INTEGER*8 PTS, NCHK, NDIF, NDIFK(5), NV, NS
      REAL*8 TV, TS, CPU
      CHARACTER*40 FNAME
      CALL CPU_TIME(CPU)
      WRITE(FNAME,'(A,I0,A)') 'g5bv_', GETPID(), '_log.txt'
      OPEN(UNIT=96, FILE=FNAME, STATUS='REPLACE')
      WRITE(96,'(A,I2,A,I12,A,F14.3)') 'G5BV mode ', MODE, ' points ',
     $  PTS, ' cpu_s ', CPU
      WRITE(96,'(A,I12,A,I12,A,5I12)') 'checked ', NCHK, ' differ ',
     $  NDIF, ' by output ', NDIFK
      WRITE(96,'(A,I12,F16.6,A,I12,F16.6)') 'vec ', NV, TV, ' scalar ',
     $  NS, TS
      CLOSE(96)
      END
""".split("\n")

# declarations into SBORN_SPLITORDERS: before the first DATA statement of its declarations
first_data = find(r"      DATA ", so, so_code)
out = lines[:first_data] + so_decls + lines[first_data:l0] + new.split("\n") + lines[l1 + 1:b_end + 1] + [""] + v + [""] \
    + pst + helpers + lines[b_end + 1:]
open(out_path, "w").write("\n".join(out))
print("bornvec: %d definitions, %d packed, %d amplitudes, %d colour-flow statements, %d temporaries" % (
    ndef, len(used), sum(1 for p in plan if p[0] == "amp"), len(asg), maxtemp))
