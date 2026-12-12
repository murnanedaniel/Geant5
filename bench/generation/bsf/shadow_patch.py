#!/usr/bin/env python3
"""Shadow check of the repeated colour-linked Born calls (screen B, generation_colour_born.md).

Every "CALL SB_SF_kkk(P_BORN,WGT_COL)" in P*/sborn_sf.f is wrapped as in count_patch.py, and every call is still made.
A call is a repeat when its momenta equal those of the last call of the same routine. For each repeat the wrapper
compares, bit for bit, with that last call:
  the result WGT_COL and the split-order array AMP_SPLIT_CNT that the routine writes (the outputs a cache must give back),
  the strong coupling G (COMMON /STRONG/) and NFKSPROCESS (which selects GOODHEL and IDEN).
Counters per routine go to g5bsfs_<pid>_log.txt in the channel directory after every 500 calls:
  calls, repeats, repeats with a different result, with a different AMP_SPLIT_CNT, with a different G,
  with a different NFKSPROCESS, with a different G but the same result, and the CPU time (CPU_TIME, process CPU) of all
  calls and of the repeated calls. The file starts with the CPU time of the process.
The results of the calls are not touched.

    python3 shadow_patch.py <madgraph_process>
"""
import glob, os, re, sys

CALL = re.compile(r"^(\s+)CALL SB_SF_(\d{3})\(P_BORN,WGT_COL\)\s*$")

HELPERS = """
      SUBROUTINE G5BSS_T0(P,K)
C     Screen B shadow check: before the colour-linked Born K.
      IMPLICIT NONE
      INCLUDE 'nexternal.inc'
      INCLUDE 'coupl.inc'
      DOUBLE PRECISION P(0:3,NEXTERNAL-1)
      INTEGER K, I, J
      INTEGER NFKSPROCESS
      COMMON/C_NFKSPROCESS/NFKSPROCESS
      INCLUDE 'g5bss.inc'
      REP = NCALL(K).GT.0
      DO J=1,NEXTERNAL-1
        DO I=0,3
          IF (P(I,J).NE.PK(I,J,K)) REP = .FALSE.
          PK(I,J,K) = P(I,J)
        ENDDO
      ENDDO
      GDIF = TRANSFER(G,1_8).NE.TRANSFER(GK(K),1_8)
      NFDIF = NFKSPROCESS.NE.NFK(K)
      GK(K) = G
      NFK(K) = NFKSPROCESS
      NCALL(K) = NCALL(K) + 1
      IF (K.GT.KMAX) KMAX = K
      CALL CPU_TIME(C0)
      END

      SUBROUTINE G5BSS_T1(K,WGT)
C     Screen B shadow check: after the colour-linked Born K.
      IMPLICIT NONE
      INCLUDE 'orders.inc'
      INTEGER K, I, J, M
      DOUBLE PRECISION WGT
      LOGICAL RDIF, SDIF
      CHARACTER*40 FNAME
      DOUBLE PRECISION C1
      INCLUDE 'g5bss.inc'
      CALL CPU_TIME(C1)
      TC(K) = TC(K) + (C1 - C0)
      IF (REP) TCREP(K) = TCREP(K) + (C1 - C0)
      RDIF = TRANSFER(WGT,1_8).NE.TRANSFER(WK(K),1_8)
      SDIF = .FALSE.
      DO M=1,NSPLITORDERS
        DO J=1,2
          DO I=1,AMP_SPLIT_SIZE
            IF (TRANSFER(DBLE(AMP_SPLIT_CNT(I,J,M)),1_8).NE.
     $        TRANSFER(DBLE(SK(I,J,M,K)),1_8)) SDIF = .TRUE.
            IF (TRANSFER(DIMAG(AMP_SPLIT_CNT(I,J,M)),1_8).NE.
     $        TRANSFER(DIMAG(SK(I,J,M,K)),1_8)) SDIF = .TRUE.
            SK(I,J,M,K) = AMP_SPLIT_CNT(I,J,M)
          ENDDO
        ENDDO
      ENDDO
      WK(K) = WGT
      IF (REP) THEN
        NREP(K) = NREP(K) + 1
        IF (RDIF) NRDIF(K) = NRDIF(K) + 1
        IF (SDIF) NSDIF(K) = NSDIF(K) + 1
        IF (GDIF) NGDIF(K) = NGDIF(K) + 1
        IF (NFDIF) NNFDIF(K) = NNFDIF(K) + 1
        IF (GDIF .AND. .NOT.RDIF) NGSAME(K) = NGSAME(K) + 1
      ENDIF
      NTOT = NTOT + 1
      IF (MOD(NTOT, 500).EQ.0) THEN
        WRITE(FNAME,'(A,I0,A)') 'g5bsfs_', GETPID(), '_log.txt'
        OPEN(UNIT=97, FILE=FNAME, STATUS='REPLACE')
        WRITE(97,'(A,I12,A,I4,A,F14.3)') 'G5BSS calls ', NTOT,
     $    ' kmax ', KMAX, ' cpu_s ', C1
        DO I=1,KMAX
          WRITE(97,'(I4,7I12,2F16.6)') I, NCALL(I), NREP(I), NRDIF(I),
     $      NSDIF(I), NGDIF(I), NNFDIF(I), NGSAME(I), TC(I), TCREP(I)
        ENDDO
        CLOSE(97)
      ENDIF
      END
"""

INC = """C     Screen B shadow check (shadow_patch.py)
      INTEGER MAXK
      PARAMETER (MAXK=64)
      INTEGER*8 NCALL(MAXK), NREP(MAXK), NRDIF(MAXK), NSDIF(MAXK),
     $  NGDIF(MAXK), NNFDIF(MAXK), NGSAME(MAXK), NTOT
      DOUBLE PRECISION PK(0:3,16,MAXK), GK(MAXK), WK(MAXK), TC(MAXK),
     $  TCREP(MAXK), C0
      DOUBLE COMPLEX SK(4,2,4,MAXK)
      INTEGER NFK(MAXK), KMAX
      LOGICAL REP, GDIF, NFDIF
      COMMON /G5BSS/ PK, GK, WK, TC, TCREP, C0, SK, NCALL, NREP,
     $  NRDIF, NSDIF, NGDIF, NNFDIF, NGSAME, NTOT, NFK, KMAX, REP,
     $  GDIF, NFDIF
"""


def patch(path):
    out, n = [], 0
    for l in open(path).read().split("\n"):
        m = CALL.match(l)
        if m:
            ind, k = m.group(1), int(m.group(2))
            if k > 64:
                sys.exit(f"{path}: SB_SF_{k:03d} is above the 64 counters")
            out += [f"{ind}CALL G5BSS_T0(P_BORN,{k})", l, f"{ind}CALL G5BSS_T1({k},WGT_COL)"]
            n += 1
        else:
            out.append(l)
    if n == 0:
        return 0
    open(path, "w").write("\n".join(out) + HELPERS)
    open(os.path.join(os.path.dirname(path), "g5bss.inc"), "w").write(INC)
    return n


def main():
    proc = sys.argv[1]
    files = sorted(glob.glob(os.path.join(proc, "SubProcesses", "P*", "sborn_sf.f")))
    tot = 0
    for f in files:
        txt = open(f).read()
        if "G5BSF_T0" in txt or "G5BSS_T0" in txt:
            sys.exit(f"{f} is already patched")
        d = os.path.dirname(f)
        o = open(os.path.join(d, "orders.inc")).read()
        size = int(re.search(r"AMP_SPLIT_SIZE\s*=\s*(\d+)", o).group(1))
        nso = int(re.search(r"NSPLITORDERS\s*=\s*(\d+)", o).group(1))
        if size > 4 or nso > 4:
            sys.exit(f"{d}: AMP_SPLIT_SIZE {size} or NSPLITORDERS {nso} above 4")
        tot += patch(f)
    print(f"shadow_patch: {tot} calls wrapped in {len(files)} sborn_sf.f files")
    if tot == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
