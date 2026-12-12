#!/usr/bin/env python3
"""Counts Born calls and exact-input repeats per caller (docs/benchmarks/generation_born_repeats.md).

    python3 mc_count.py <madgraph_process>

Every `call sborn(` in SubProcesses/fks_singular.f and montecarlocounter.f (shared by all subprocess directories) gets
`CALL G5BC_SET(<site>)` before it and `CALL G5BC_SET(0)` after it; the sites are listed in mc_count_sites.json. In SBORN
of every born.f, `CALL SBORN_SPLITORDERS(P,ANS)` is wrapped by G5BC_ENTER(P) and G5BC_EXIT(), appended to born.f.

G5BC_ENTER sorts each call into one class:
  8: CALCULATEDBORN is set (the amplitudes of the call before are reused; no HELAS calls).
  1-7: otherwise. The key is everything SBORN_SPLITORDERS and BORN read that can change during a run: the momenta P, the
     FKS configuration NFKSPROCESS, the helicity filter GOODHEL(:,NFKSPROCESS), the couplings GC_4, GC_5, GC_6 and the
     top mass and width, all bit for bit. (BORN reads no other coupling, and the coupling G enters only through GC_4 to
     GC_6.) The key is looked up in a list of the last 64 distinct keys, most recent first: class 1 for position 1, 2 for
     2, 3 for 3-4, 4 for 5-8, 5 for 9-16, 6 for 17-64, 7 for not found. The existing Born copies (gen_born_cache.py)
     keep two entries, so classes 1 and 2 are about what they already find.
The CPU time of SBORN_SPLITORDERS is added to its class and site (CPU_TIME around the call; the lookup is outside it).
Counters go to g5bc_<pid>_log.txt in the channel directory every 2000 calls: a header `G5BC cpu_s <process CPU> calls
<n>`, then lines `site class calls seconds`.
"""
import glob, json, os, re, sys

CALL = re.compile(r"^(\s+)call sborn\(.*\)\s*$", re.I)
SITE_FILES = ("fks_singular.f", "montecarlocounter.f")
NSITE = 64

HELPERS = """
      SUBROUTINE G5BC_SET(S)
C     Born repeat counter (mc_count.py): the call site of the next SBORN
      IMPLICIT NONE
      INTEGER S
      INCLUDE 'nexternal.inc'
      INCLUDE 'g5bc.inc'
      G5BC_SITE = S
      END

      SUBROUTINE G5BC_ENTER(P)
C     Born repeat counter: class of this call, then the clock
      IMPLICIT NONE
      INCLUDE 'nexternal.inc'
      INCLUDE 'coupl.inc'
      INTEGER NCOMB, NFKSMAX
      PARAMETER (NCOMB=%(ncomb)d, NFKSMAX=%(nfks)d)
      REAL*8 P(0:3,NEXTERNAL-1)
      LOGICAL CALCULATEDBORN
      COMMON/CCALCULATEDBORN/CALCULATEDBORN
      INTEGER NFKSPROCESS
      COMMON/C_NFKSPROCESS/NFKSPROCESS
      LOGICAL GOODHEL(NCOMB,NFKSMAX)
      COMMON /C_GOODHEL/GOODHEL
      INCLUDE 'g5bc.inc'
      INTEGER*8 K(G5KN), H
      INTEGER I, J, N, D, F, S
      IF (CALCULATEDBORN) THEN
        G5BC_CLS = 8
      ELSE
        N = 0
        DO J=1,NEXTERNAL-1
          DO I=0,3
            N = N + 1
            K(N) = TRANSFER(P(I,J),1_8)
          ENDDO
        ENDDO
        K(N+1) = NFKSPROCESS
        H = 0
        DO I=1,NCOMB
          IF (GOODHEL(I,NFKSPROCESS)) H = IBSET(H, I-1)
        ENDDO
        K(N+2) = H
        K(N+3) = TRANSFER(DBLE(GC_4),1_8)
        K(N+4) = TRANSFER(DIMAG(GC_4),1_8)
        K(N+5) = TRANSFER(DBLE(GC_5),1_8)
        K(N+6) = TRANSFER(DIMAG(GC_5),1_8)
        K(N+7) = TRANSFER(DBLE(GC_6),1_8)
        K(N+8) = TRANSFER(DIMAG(GC_6),1_8)
        K(N+9) = TRANSFER(MDL_MT,1_8)
        K(N+10) = TRANSFER(MDL_WT,1_8)
        F = 0
        DO D=1,G5NK
          IF (ALL(G5KEYS(:,G5ORD(D)).EQ.K)) THEN
            F = D
            EXIT
          ENDIF
        ENDDO
        IF (F.EQ.0) THEN
          G5BC_CLS = 7
          IF (G5NK.LT.64) G5NK = G5NK + 1
          S = G5ORD(G5NK)
          IF (S.EQ.0) S = G5NK
          G5KEYS(:,S) = K
          F = G5NK
        ELSE
          S = G5ORD(F)
          IF (F.EQ.1) THEN
            G5BC_CLS = 1
          ELSEIF (F.EQ.2) THEN
            G5BC_CLS = 2
          ELSEIF (F.LE.4) THEN
            G5BC_CLS = 3
          ELSEIF (F.LE.8) THEN
            G5BC_CLS = 4
          ELSEIF (F.LE.16) THEN
            G5BC_CLS = 5
          ELSE
            G5BC_CLS = 6
          ENDIF
        ENDIF
C       the found or new key goes to the front
        DO D=F,2,-1
          G5ORD(D) = G5ORD(D-1)
        ENDDO
        G5ORD(1) = S
      ENDIF
      CALL CPU_TIME(G5BC_T0)
      END

      SUBROUTINE G5BC_EXIT()
      IMPLICIT NONE
      INCLUDE 'nexternal.inc'
      INCLUDE 'g5bc.inc'
      DOUBLE PRECISION T1, CPU
      INTEGER I, J, S
      CHARACTER*40 FNAME
      CALL CPU_TIME(T1)
      S = MIN(MAX(G5BC_SITE,0),%(nsite)d)
      G5BC_N(G5BC_CLS,S) = G5BC_N(G5BC_CLS,S) + 1
      G5BC_T(G5BC_CLS,S) = G5BC_T(G5BC_CLS,S) + (T1 - G5BC_T0)
      G5BC_CALLS = G5BC_CALLS + 1
      IF (MOD(G5BC_CALLS, 2000_8).EQ.0) THEN
        CALL CPU_TIME(CPU)
        WRITE(FNAME,'(A,I0,A)') 'g5bc_', GETPID(), '_log.txt'
        OPEN(UNIT=95, FILE=FNAME, STATUS='REPLACE')
        WRITE(95,'(A,F14.3,A,I14)') 'G5BC cpu_s ', CPU,
     $    ' calls ', G5BC_CALLS
        DO S=0,%(nsite)d
          DO I=1,8
            IF (G5BC_N(I,S).GT.0) WRITE(95,'(I4,I3,I14,F16.6)') S, I,
     $        G5BC_N(I,S), G5BC_T(I,S)
          ENDDO
        ENDDO
        CLOSE(95)
      ENDIF
      END
"""

INC = """C     Born repeat counter (mc_count.py)
      INTEGER G5KN
      PARAMETER (G5KN=4*(NEXTERNAL-1)+10)
      INTEGER*8 G5KEYS(G5KN,64), G5BC_N(8,0:%(nsite)d), G5BC_CALLS
      DOUBLE PRECISION G5BC_T(8,0:%(nsite)d), G5BC_T0
      INTEGER G5ORD(64), G5NK, G5BC_SITE, G5BC_CLS
      COMMON /G5BC/ G5KEYS, G5BC_N, G5BC_CALLS, G5BC_T, G5BC_T0,
     $  G5ORD, G5NK, G5BC_SITE, G5BC_CLS
"""


def main():
    proc = sys.argv[1]
    sub = os.path.join(proc, "SubProcesses")
    sites = []
    for name in SITE_FILES:
        path = os.path.join(sub, name)
        lines = open(path).read().split("\n")
        if any("G5BC_SET" in l for l in lines):
            sys.exit("%s is already patched" % path)
        out, routine = [], None
        for i, l in enumerate(lines):
            m = re.match(r"^\s+(?:[a-z ]*\s)?(subroutine|function)\s+(\w+)", l, re.I)
            if m and l[:1] not in "cC*!":
                routine = m.group(2)
            if l[:1] not in "cC*!" and re.search(r"\bcall\s+sborn\s*\(", l, re.I):
                cm = CALL.match(l)
                if not cm or l[:5].strip():
                    sys.exit("refuse: %s:%d: call of sborn in an unexpected form: %s" % (name, i + 1, l))
                sites.append({"site": len(sites) + 1, "file": name, "line": i + 1, "routine": routine,
                              "call": l.strip()})
                if len(sites) > NSITE:
                    sys.exit("refuse: more than %d call sites" % NSITE)
                ind = cm.group(1)
                out += ["%sCALL G5BC_SET(%d)" % (ind, len(sites)), l, "%sCALL G5BC_SET(0)" % ind]
            else:
                out.append(l)
        open(path, "w").write("\n".join(out))
    if not sites:
        sys.exit("refuse: no call of sborn found")
    nb = 0
    for born in sorted(glob.glob(os.path.join(sub, "P*", "born.f"))):
        t = open(born).read()
        if "G5BC_ENTER" in t:
            sys.exit("%s is already patched" % born)
        call = "      CALL SBORN_SPLITORDERS(P,ANS)\n"
        if t.count(call) != 1:
            sys.exit("refuse: %s: the call of SBORN_SPLITORDERS in SBORN is not found once" % born)
        ncomb = set(int(x) for x in re.findall(r"PARAMETER \( NCOMB=\s*(\d+) \)", t))
        nfks = set(int(x) for x in re.findall(r"LOGICAL GOODHEL\(NCOMB,(\d+)\)", t))
        if len(ncomb) != 1 or len(nfks) != 1 or max(ncomb) > 64:
            sys.exit("refuse: %s: NCOMB %s or GOODHEL %s not unique, or NCOMB above 64" % (born, ncomb, nfks))
        t = t.replace(call, "      CALL G5BC_ENTER(P)\n" + call + "      CALL G5BC_EXIT()\n")
        t += HELPERS % dict(ncomb=ncomb.pop(), nfks=nfks.pop(), nsite=NSITE)
        open(born, "w").write(t)
        open(os.path.join(os.path.dirname(born), "g5bc.inc"), "w").write(INC % dict(nsite=NSITE))
        nb += 1
    json.dump(sites, open(os.path.join(proc, "mc_count_sites.json"), "w"), indent=1)
    print("mc_count: %d call sites of sborn in %s, %d born.f files" % (len(sites), " and ".join(SITE_FILES), nb))


if __name__ == "__main__":
    main()
