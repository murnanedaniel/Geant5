#!/usr/bin/env python3
"""Cache of repeated colour-linked Born calls (screen B, generation_colour_born.md), keyed on all inputs of the call.

    python3 cache_patch.py <madgraph_process> <cache|shadow>

SB_SF_kkk(P_BORN, WGT_COL) computes its outputs, WGT_COL and the split-order array AMP_SPLIT_CNT, from:
  the saved Born amplitudes SAVEAMP of the helicities with GOODHEL(:,NFKSPROCESS) set, that helicity filter, the factor
  IDEN_VALUES(NFKSPROCESS), the split-order filter KEEP_ORDER_CNT, and constants. Its checks read P_BORN, SAVEMOM and
  CALCULATEDBORN.
The wrapper in SBORN_SF keeps one snapshot of the state shared by all routines of the directory: SAVEAMP of the good
helicities, the helicity filter, IDEN, KEEP_ORDER_CNT and SAVEMOM. When CALCULATEDBORN is not set the routine is always
called, so its own checks (CALCULATEDBORN, SAVEMOM against the momenta) run as before on every call that is not a hit;
a hit needs the same SAVEMOM and P_BORN as the stored call, which passed those checks. Before every call it compares the present state with the snapshot bit for bit;
if anything differs the snapshot is replaced and its version number advances. A routine's stored outputs are used
(a hit) only if they were stored at the present version, with the same P_BORN bit for bit, and CALCULATEDBORN is set.
Otherwise the routine is called and its outputs stored.
cache: a hit copies the stored outputs back and skips the call.
shadow: a hit also calls the routine, compares both outputs bit for bit with the stored ones (counted), and returns the
  stored ones. It times the comparison and storing (the cost of the cache) and the calls a hit would skip (the saving)
  with CPU_TIME. Counters go to g5bsfc_<pid>_log.txt in the channel directory after every 2000 calls of the wrapper and
  at once after a differing hit, so a process with fewer than 2000 calls leaves no file.
ecache/eshadow, vcache/vshadow: a version number of SAVEAMP replaces its comparison (saveamp_version.py).
ccache/cshadow: one version per helicity column of SAVEAMP (saveamp_version.py --end --cols); a hit needs the same
  versions in the columns of the present helicity filter. cshadow also times the column check (g5savc_<pid>_log.txt).
"""
import glob, os, re, sys

CALL = re.compile(r"^(\s+)CALL SB_SF_(\d{3})\(P_BORN,WGT_COL\)\s*$")


def joined(path):
    out = []
    for l in open(path).read().split("\n"):
        if l[:1] in "Cc*!":
            continue
        if len(l) > 5 and l[5] not in " 0" and out:
            out[-1] += l[6:].strip()
        else:
            out.append(l.rstrip())
    return "\n".join(out)


def params(pdir):
    files = sorted(glob.glob(os.path.join(pdir, "b_sf_*.f")))
    if not files:
        return None
    vals = set()
    for f in files:
        t = joined(f)
        ncomb = int(re.search(r"PARAMETER\s*\(\s*NCOMB\s*=\s*(\d+)\s*\)", t).group(1))
        ngraphs = int(re.search(r"PARAMETER\s*\(\s*NGRAPHS\s*=\s*(\d+)\s*\)", t).group(1))
        nfks = int(re.search(r"LOGICAL GOODHEL\(NCOMB,(\d+)\)", t).group(1))
        iden = re.search(r"DATA IDEN_VALUES\s*/([^/]*)/", t).group(1).replace(" ", "")
        vals.add((ncomb, ngraphs, nfks, iden))
    if len(vals) != 1:
        sys.exit("refuse: %s: the b_sf files differ in NCOMB, NGRAPHS, GOODHEL or IDEN_VALUES" % pdir)
    return vals.pop()


def helpers(mode, ncomb, ngraphs, nfks, iden):
    shadow = mode in SHADOW
    ver = mode in ("vcache", "vshadow", "ecache", "eshadow")
    cols = mode in ("ccache", "cshadow")
    s = """
      SUBROUTINE G5C_LOOK(P,K,HIT,WGT)
C     Screen B cache: is there a stored result for routine K at this state?
      IMPLICIT NONE
      INCLUDE 'nexternal.inc'
      INCLUDE 'orders.inc'
      INCLUDE 'born_nhel.inc'
      INTEGER NCOMB, NGRAPHS, NFKS
      PARAMETER (NCOMB=%(ncomb)d, NGRAPHS=%(ngraphs)d, NFKS=%(nfks)d)
      DOUBLE PRECISION P(0:3,NEXTERNAL-1), WGT
      INTEGER K, I, J, M, IDEN
      LOGICAL HIT, SAME
      INTEGER IDEN_VALUES(NFKS)
      DATA IDEN_VALUES /%(iden)s/
      LOGICAL GOODHEL(NCOMB,NFKS)
      COMMON /C_GOODHEL/ GOODHEL
      DOUBLE COMPLEX SAVEAMP(NGRAPHS,MAX_BHEL)
      COMMON/TO_SAVEAMP/SAVEAMP
      DOUBLE PRECISION SAVEMOM(NEXTERNAL-1,2)
      COMMON/TO_SAVEMOM/SAVEMOM
      LOGICAL CALCULATEDBORN
      COMMON/CCALCULATEDBORN/CALCULATEDBORN
      INTEGER NFKSPROCESS
      COMMON/C_NFKSPROCESS/NFKSPROCESS
      LOGICAL KEEP_ORDER_CNT(NSPLITORDERS,1)
      COMMON /C_KEEP_ORDER_CNT/ KEEP_ORDER_CNT
      INCLUDE 'g5bsfc.inc'
""" % dict(ncomb=ncomb, ngraphs=ngraphs, nfks=nfks, iden=iden)
    if ver:
        s += """      INTEGER*8 G5SAV_VER
      COMMON /G5SAVV/ G5SAV_VER
"""
    if cols:
        s += """      INTEGER*8 G5SAV_VER, G5SAV_CV(MAX_BHEL)
      COMMON /G5SAVC/ G5SAV_VER, G5SAV_CV
"""
    if shadow:
        s += "      CALL CPU_TIME(C0)\n"
    s += """      IDEN = IDEN_VALUES(NFKSPROCESS)
C     the shared state against the snapshot, bit for bit
      SAME = VER.GT.0 .AND. IDEN.EQ.SIDEN
      DO I=1,NCOMB
        IF (GOODHEL(I,NFKSPROCESS).NEQV.SGOOD(I)) SAME = .FALSE.
      ENDDO
      DO I=1,NSPLITORDERS
        IF (KEEP_ORDER_CNT(I,1).NEQV.SKEEP(I)) SAME = .FALSE.
      ENDDO
      IF (SAME) THEN
        DO J=1,2
          DO I=1,NEXTERNAL-1
            IF (TRANSFER(SAVEMOM(I,J),1_8).NE.TRANSFER(SMOM(I,J),1_8))
     $        SAME = .FALSE.
          ENDDO
        ENDDO
      ENDIF
"""
    if ver:
        s += """      IF (G5SAV_VER.NE.SSAVV) SAME = .FALSE.
"""
    elif cols:
        s += """      IF (SAME) THEN
        DO J=1,NCOMB
          IF (SGOOD(J).AND.G5SAV_CV(J).NE.SCV(J)) SAME = .FALSE.
        ENDDO
      ENDIF
"""
    else:
        s += """      IF (SAME) THEN
        DO J=1,NCOMB
          IF (SGOOD(J)) THEN
            DO I=1,NGRAPHS
              IF (TRANSFER(DBLE(SAVEAMP(I,J)),1_8).NE.
     $          TRANSFER(DBLE(SAMP(I,J)),1_8) .OR.
     $          TRANSFER(DIMAG(SAVEAMP(I,J)),1_8).NE.
     $          TRANSFER(DIMAG(SAMP(I,J)),1_8)) THEN
                SAME = .FALSE.
                GOTO 10
              ENDIF
            ENDDO
          ENDIF
        ENDDO
      ENDIF
"""
    s += """ 10   CONTINUE
      IF (.NOT.SAME) THEN
        VER = VER + 1
        SIDEN = IDEN
        DO I=1,NCOMB
          SGOOD(I) = GOODHEL(I,NFKSPROCESS)
        ENDDO
        DO I=1,NSPLITORDERS
          SKEEP(I) = KEEP_ORDER_CNT(I,1)
        ENDDO
        DO J=1,2
          DO I=1,NEXTERNAL-1
            SMOM(I,J) = SAVEMOM(I,J)
          ENDDO
        ENDDO
"""
    if ver:
        s += """        SSAVV = G5SAV_VER
"""
    elif cols:
        s += """        DO J=1,NCOMB
          SCV(J) = G5SAV_CV(J)
        ENDDO
"""
    else:
        s += """        DO J=1,NCOMB
          IF (SGOOD(J)) THEN
            DO I=1,NGRAPHS
              SAMP(I,J) = SAVEAMP(I,J)
            ENDDO
          ENDIF
        ENDDO
"""
    s += """      ENDIF
      HIT = CALCULATEDBORN .AND. KVER(K).EQ.VER
      IF (HIT) THEN
        DO J=1,NEXTERNAL-1
          DO I=0,3
            IF (TRANSFER(P(I,J),1_8).NE.TRANSFER(PK(I,J,K),1_8))
     $        HIT = .FALSE.
          ENDDO
        ENDDO
      ENDIF
      IF (HIT) THEN
        WGT = WK(K)
        DO M=1,NSPLITORDERS
          DO J=1,2
            DO I=1,AMP_SPLIT_SIZE
              AMP_SPLIT_CNT(I,J,M) = SK(I,J,M,K)
            ENDDO
          ENDDO
        ENDDO
      ELSE
        DO J=1,NEXTERNAL-1
          DO I=0,3
            PK(I,J,K) = P(I,J)
          ENDDO
        ENDDO
      ENDIF
"""
    if shadow:
        s += """      CALL CPU_TIME(C1)
      TLOOK = TLOOK + (C1 - C0)
      NCALL(K) = NCALL(K) + 1
      IF (HIT) NHIT(K) = NHIT(K) + 1
      NSH = NSH + 1
      IF (MOD(NSH, 2000_8).EQ.0) CALL G5C_WRITE()
"""
    s += """      END

      SUBROUTINE G5C_STORE(K,WGT)
C     Screen B cache: store the outputs of routine K at this state.
      IMPLICIT NONE
      INCLUDE 'orders.inc'
      INCLUDE 'nexternal.inc'
      INTEGER K, I, J, M
      DOUBLE PRECISION WGT
      INCLUDE 'g5bsfc.inc'
"""
    if shadow:
        s += "      CALL CPU_TIME(C0)\n"
    s += """      WK(K) = WGT
      DO M=1,NSPLITORDERS
        DO J=1,2
          DO I=1,AMP_SPLIT_SIZE
            SK(I,J,M,K) = AMP_SPLIT_CNT(I,J,M)
          ENDDO
        ENDDO
      ENDDO
      KVER(K) = VER
"""
    if shadow:
        s += """      CALL CPU_TIME(C1)
      TLOOK = TLOOK + (C1 - C0)
"""
    s += "      END\n"
    if shadow:
        s += """
      SUBROUTINE G5C_SHADOW(P,K,WGT)
C     Screen B cache, shadow mode: after a hit, call routine K again,
C     compare its outputs with the stored ones, and give back the stored.
      IMPLICIT NONE
      INCLUDE 'orders.inc'
      INCLUDE 'nexternal.inc'
      DOUBLE PRECISION P(0:3,NEXTERNAL-1), WGT, W2, T0, T1
      INTEGER K, I, J, M
      LOGICAL DIF
      CHARACTER*40 FNAME
      INCLUDE 'g5bsfc.inc'
      CALL CPU_TIME(T0)
      CALL G5C_DISPATCH(P,K,W2)
      CALL CPU_TIME(T1)
      TSKIP = TSKIP + (T1 - T0)
      DIF = TRANSFER(W2,1_8).NE.TRANSFER(WK(K),1_8)
      DO M=1,NSPLITORDERS
        DO J=1,2
          DO I=1,AMP_SPLIT_SIZE
            IF (TRANSFER(DBLE(AMP_SPLIT_CNT(I,J,M)),1_8).NE.
     $        TRANSFER(DBLE(SK(I,J,M,K)),1_8)) DIF = .TRUE.
            IF (TRANSFER(DIMAG(AMP_SPLIT_CNT(I,J,M)),1_8).NE.
     $        TRANSFER(DIMAG(SK(I,J,M,K)),1_8)) DIF = .TRUE.
            AMP_SPLIT_CNT(I,J,M) = SK(I,J,M,K)
          ENDDO
        ENDDO
      ENDDO
      WGT = WK(K)
      IF (DIF) THEN
        NDIF(K) = NDIF(K) + 1
        CALL G5C_WRITE()
      ENDIF
      END

      SUBROUTINE G5C_WRITE()
      IMPLICIT NONE
      INTEGER I
      REAL*8 CPU
      CHARACTER*40 FNAME
      INCLUDE 'g5bsfc.inc'
%(cd)s      CALL CPU_TIME(CPU)
      WRITE(FNAME,'(A,I0,A)') 'g5bsfc_', GETPID(), '_log.txt'
      OPEN(UNIT=97, FILE=FNAME, STATUS='REPLACE')
      WRITE(97,'(A,F14.3,A,F14.6,A,F14.6,A,I10%(cf)s)')
     $  'G5BSFC cpu_s ', CPU, ' look_s ', TLOOK,
     $  ' skipped_s ', TSKIP, ' versions ', VER%(cv)s
      DO I=1,64
        IF (NCALL(I).GT.0) WRITE(97,'(I4,3I12)') I, NCALL(I),
     $    NHIT(I), NDIF(I)
      ENDDO
      CLOSE(97)
      END
"""
    if cols:
        # the column check of this process at the same moment as the other counters (cshadow)
        s = s.replace("%(cf)s", ",A,F14.6,A,I14").replace("%(cv)s", ",\n     $  ' chk_s ', TCHK, ' checks ', NCHK").replace(
            "%(cd)s", "      DOUBLE PRECISION TCHK\n      INTEGER*8 NCHK\n      COMMON /G5SAVT/ TCHK, NCHK\n")
    else:
        s = s.replace("%(cf)s", "").replace("%(cv)s", "").replace("%(cd)s", "")
    return s


INC = """C     Screen B cache (cache_patch.py)
      INTEGER MAXK, MAXG, MAXC
      PARAMETER (MAXK=64, MAXG=%(ngraphs)d, MAXC=%(ncomb)d)
      DOUBLE PRECISION PK(0:3,16,MAXK), WK(MAXK), SMOM(16,2)
      DOUBLE COMPLEX SK(4,2,4,MAXK), SAMP(MAXG,MAXC)
      INTEGER*8 VER, KVER(MAXK)
      INTEGER SIDEN
      LOGICAL SGOOD(MAXC), SKEEP(4)
      INTEGER*8 SSAVV, SCV(MAXC)
      COMMON /G5BSFC/ PK, WK, SMOM, SK, SAMP, VER, KVER, SSAVV, SCV,
     $  SIDEN, SGOOD, SKEEP
"""
SHADOW = ("shadow", "vshadow", "eshadow", "cshadow")
INC_SHADOW = """      INTEGER*8 NCALL(MAXK), NHIT(MAXK), NDIF(MAXK), NSH
      DOUBLE PRECISION TLOOK, TSKIP, C0, C1
      COMMON /G5BSFCS/ TLOOK, TSKIP, C0, C1, NCALL, NHIT, NDIF, NSH
"""


def dispatch(calls):
    """G5C_DISPATCH(P,K,W): the call of routine K, for the shadow mode."""
    s = ["", "      SUBROUTINE G5C_DISPATCH(P,K,W)", "      IMPLICIT NONE", "      INCLUDE 'nexternal.inc'",
         "      DOUBLE PRECISION P(0:3,NEXTERNAL-1), W", "      INTEGER K"]
    for i, k in enumerate(sorted(set(calls))):
        s.append("      %sIF (K.EQ.%d) THEN" % ("ELSE" if i else "", k))
        s.append("        CALL SB_SF_%03d(P,W)" % k)
    s += ["      ENDIF", "      END", ""]
    return "\n".join(s)


def patch(path, mode):
    pdir = os.path.dirname(path)
    pr = params(pdir)
    if pr is None:
        return 0
    ncomb, ngraphs, nfks, iden = pr
    o = open(os.path.join(pdir, "orders.inc")).read()
    if int(re.search(r"AMP_SPLIT_SIZE\s*=\s*(\d+)", o).group(1)) > 4 or \
            int(re.search(r"NSPLITORDERS\s*=\s*(\d+)", o).group(1)) > 4:
        sys.exit("refuse: %s: split-order arrays above 4" % pdir)
    if not re.search(r"PARAMETER \(NSQAMPSO = 1\)", open(path).read()):
        sys.exit("refuse: %s: NSQAMPSO is not 1" % path)
    out, calls = [], []
    for l in open(path).read().split("\n"):
        m = CALL.match(l)
        if m:
            ind, k = m.group(1), int(m.group(2))
            if k > 64:
                sys.exit("refuse: %s: SB_SF_%03d is above 64" % (path, k))
            calls.append(k)
            out += ["%sCALL G5C_LOOK(P_BORN,%d,G5C_HIT,WGT_COL)" % (ind, k),
                    "%sIF (.NOT.G5C_HIT) THEN" % ind,
                    "%s  %s" % (ind, l.strip()),
                    "%s  CALL G5C_STORE(%d,WGT_COL)" % (ind, k)]
            if mode in SHADOW:
                out += ["%sELSE" % ind, "%s  CALL G5C_SHADOW(P_BORN,%d,WGT_COL)" % (ind, k)]
            out.append("%sENDIF" % ind)
        else:
            out.append(l)
    if not calls:
        return 0
    text = "\n".join(out)
    decl = "      DOUBLE PRECISION WGT_COL\n"
    if decl not in text:
        sys.exit("refuse: %s: declaration of WGT_COL not found" % path)
    text = text.replace(decl, decl + "      LOGICAL G5C_HIT\n", 1)
    text += helpers(mode, ncomb, ngraphs, nfks, iden)
    if mode in SHADOW:
        text += dispatch(calls)
    open(path, "w").write(text)
    inc = INC % dict(ngraphs=ngraphs, ncomb=ncomb) + (INC_SHADOW if mode in SHADOW else "")
    open(os.path.join(pdir, "g5bsfc.inc"), "w").write(inc)
    return len(calls)


def main():
    proc, mode = sys.argv[1], sys.argv[2]
    if mode not in ("cache", "shadow", "vcache", "vshadow", "ecache", "eshadow", "ccache", "cshadow"):
        sys.exit("mode is cache, shadow, vcache, vshadow, ecache, eshadow, ccache or cshadow")
    if mode in ("vcache", "vshadow", "ecache", "eshadow", "ccache", "cshadow"):
        # the version number of the saved Born amplitudes replaces their comparison (saveamp_version.py)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import saveamp_version
        sys.argv = [sys.argv[0], proc] + (["--end"] if mode[0] in "ec" else []) + \
            (["--cols"] if mode[0] == "c" else []) + (["--timed"] if mode == "cshadow" else [])
        saveamp_version.main()
    files = sorted(glob.glob(os.path.join(proc, "SubProcesses", "P*", "sborn_sf.f")))
    tot = 0
    for f in files:
        t = open(f).read()
        if "G5BSF" in t or "G5BSS" in t or "G5C_" in t:
            sys.exit("%s is already patched" % f)
    for f in files:
        tot += patch(f, mode)
    print("cache_patch %s: %d calls wrapped in %d sborn_sf.f files" % (mode, tot, len(files)))
    if tot == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
