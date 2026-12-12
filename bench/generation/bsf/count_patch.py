#!/usr/bin/env python3
"""Counting and timing patch for the colour-linked Born calls (screen B, generation_colour_born.md).

Every "CALL SB_SF_kkk(P_BORN,WGT_COL)" in P*/sborn_sf.f is wrapped by two calls that count the call, note whether
the same routine was called last with the same Born momenta (a repeated call) and add its time from SYSTEM_CLOCK.
The counters and the CPU time of the process are written to g5bsf_<pid>_log.txt in the channel directory after every
500 calls, so a process loses at most its last 499 calls. The results of the calls are not touched.

    python3 count_patch.py <madgraph_process>
"""
import glob, os, re, sys

CALL = re.compile(r"^(\s+)CALL SB_SF_(\d{3})\(P_BORN,WGT_COL\)\s*$")

HELPERS = """
      SUBROUTINE G5BSF_T0(P,K)
C     Screen B counters: before the colour-linked Born K.
      IMPLICIT NONE
      INCLUDE 'nexternal.inc'
      DOUBLE PRECISION P(0:3,NEXTERNAL-1)
      INTEGER K, I, J
      LOGICAL SAMEK, SAMEP
      INCLUDE 'g5bsf.inc'
      SAMEP = NPT.GT.0
      SAMEK = NCALL(K).GT.0
      DO J=1,NEXTERNAL-1
        DO I=0,3
          IF (P(I,J).NE.PPT(I,J)) SAMEP = .FALSE.
          IF (P(I,J).NE.PK(I,J,K)) SAMEK = .FALSE.
          PPT(I,J) = P(I,J)
          PK(I,J,K) = P(I,J)
        ENDDO
      ENDDO
      IF (.NOT.SAMEP) THEN
        NPT = NPT + 1
        SEEN(1:MAXK) = .FALSE.
      ENDIF
      IF (SEEN(K)) NREPPT(K) = NREPPT(K) + 1
      SEEN(K) = .TRUE.
      IF (SAMEK) NREP(K) = NREP(K) + 1
      NCALL(K) = NCALL(K) + 1
      IF (K.GT.KMAX) KMAX = K
      CALL SYSTEM_CLOCK(T0)
      END

      SUBROUTINE G5BSF_T1(K)
C     Screen B counters: after the colour-linked Born K.
      IMPLICIT NONE
      INTEGER K, I
      INTEGER*8 T1, RATE
      REAL CPU
      CHARACTER*40 FNAME
      INCLUDE 'g5bsf.inc'
      CALL SYSTEM_CLOCK(T1, RATE)
      TNS(K) = TNS(K) + DBLE(T1 - T0) * 1D9 / DBLE(RATE)
      NTOT = NTOT + 1
      IF (MOD(NTOT, 500).EQ.0) THEN
        CALL CPU_TIME(CPU)
        WRITE(FNAME,'(A,I0,A)') 'g5bsf_', GETPID(), '_log.txt'
        OPEN(UNIT=97, FILE=FNAME, STATUS='REPLACE')
        WRITE(97,'(A,I12,A,F14.3,A,I12,A,I4)') 'G5BSF calls ', NTOT,
     $    ' cpu_s ', CPU, ' points ', NPT, ' kmax ', KMAX
        DO I=1,KMAX
          WRITE(97,'(I4,3I12,F20.1)') I, NCALL(I), NREP(I),
     $      NREPPT(I), TNS(I)
        ENDDO
        CLOSE(97)
      ENDIF
      END
"""

INC = """C     Screen B counters (count_patch.py)
      INTEGER MAXK
      PARAMETER (MAXK=64)
      INTEGER*8 NCALL(MAXK), NREP(MAXK), NREPPT(MAXK), NTOT, NPT, T0
      DOUBLE PRECISION TNS(MAXK), PPT(0:3,16), PK(0:3,16,MAXK)
      LOGICAL SEEN(MAXK)
      INTEGER KMAX
      COMMON /G5BSF/ TNS, PPT, PK, NCALL, NREP, NREPPT, NTOT, NPT, T0,
     $  KMAX, SEEN
"""


def patch(path):
    lines = open(path).read().split("\n")
    out, n = [], 0
    for l in lines:
        m = CALL.match(l)
        if m:
            ind, k = m.group(1), int(m.group(2))
            if k > 64:
                sys.exit(f"{path}: SB_SF_{k:03d} is above the 64 counters")
            out += [f"{ind}CALL G5BSF_T0(P_BORN,{k})", l, f"{ind}CALL G5BSF_T1({k})"]
            n += 1
        else:
            out.append(l)
    if n == 0:
        return 0
    open(path, "w").write("\n".join(out) + HELPERS)
    open(os.path.join(os.path.dirname(path), "g5bsf.inc"), "w").write(INC)
    return n


def main():
    proc = sys.argv[1]
    files = sorted(glob.glob(os.path.join(proc, "SubProcesses", "P*", "sborn_sf.f")))
    tot = 0
    for f in files:
        if "G5BSF_T0" in open(f).read():
            sys.exit(f"{f} is already patched")
        tot += patch(f)
    print(f"count_patch: {tot} calls wrapped in {len(files)} sborn_sf.f files")
    if tot == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
