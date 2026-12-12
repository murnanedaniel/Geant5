#!/usr/bin/env python3
"""Keep the last two complete Born evaluations of a MadGraph5_aMC@NLO process, so that a repeated one is copied, not computed.

    gen_born_cache.py <process dir> [--count]

Patches SubProcesses/P*/born.f in place. The event loop of MC@NLO events (driver_mintMC.f) resets the Born matrix element each
time it sets alpha_s, and then evaluates it again for the channel weight: for the n-body term, the shower subtraction
term, the counterterms and the real emission. Some of these calls have the same momenta, the same coupling and the same
FKS configuration as one of the last two. The patch stores everything such a call leaves behind (amplitudes per
helicity, |amplitude|^2 per diagram, colour amplitudes, result) and copies it back when all 4-momenta are equal bit for bit and
the coupling g and the configuration compare equal. Nothing else is meant to change; gen_identical.py checks the events of a build.
The key and the stored state were read from the code that MadGraph 3.5.9 writes. 3.5.17 writes the same text. Another version is refused. The
version and the checksums of the patched files go to <process dir>/born_cache.json. Run it before compiling
(gen_build_process.sh flags with G5_BORN_CACHE=1).
--count writes the number of calls and of copies to the log at every power of two.
"""
import glob, hashlib, json, re, sys
VERSIONS = ("3.5.9", "3.5.17")   # born.f of the two releases differs in the version line only
DECL = '''C     Cache of the last two complete evaluations (gen_born_cache.py)
      INTEGER NCACHE,KC,KCH,KCNEXT
      PARAMETER (NCACHE=2)
      DOUBLE PRECISION G
      COMMON/STRONG/ G
      REAL*8 C_P(0:3,NEXTERNAL-1,NCACHE),C_G(NCACHE)
      INTEGER C_FKS(NCACHE)
      COMPLEX*16 C_ANS(2,0:NSQAMPSO,NCACHE)
      DOUBLE PRECISION C_AMP2(NGRAPHS,NCACHE)
      DOUBLE PRECISION C_JAMP2(0:%(nc)s,0:NAMPSO,NCACHE)
      DOUBLE COMPLEX C_SAVEAMP(NGRAPHS,MAX_BHEL,NCACHE)
      INTEGER*8 C_CALLS,C_HITS
      SAVE C_P,C_G,C_FKS,C_ANS,C_AMP2,C_JAMP2,C_SAVEAMP,KCNEXT
      SAVE C_CALLS,C_HITS
      DATA C_G /NCACHE*0D0/
      DATA C_FKS /NCACHE*-1/, KCNEXT /1/, C_CALLS /0/, C_HITS /0/
'''
LOOK = '''C     A stored evaluation with equal momenta, coupling and configuration
      IF (.NOT.CALCULATEDBORN) THEN
        C_CALLS=C_CALLS+1
%(count)s        KCH=0
        DO KC=1,NCACHE
          IF (C_FKS(KC).EQ.NFKSPROCESS.AND.C_G(KC).EQ.G) THEN
            IF (ALL(TRANSFER(C_P(:,:,KC),(/1_8/)).EQ.
     $       TRANSFER(P1(:,:),(/1_8/)))) KCH=KC
          ENDIF
        ENDDO
        IF (KCH.NE.0) THEN
          C_HITS=C_HITS+1
          DO J=1,NEXTERNAL-1
            SAVEMOM(J,1)=P1(0,J)
            SAVEMOM(J,2)=P1(3,J)
          ENDDO
          SAVEAMP(:,:)=C_SAVEAMP(:,:,KCH)
          AMP2(:)=C_AMP2(:,KCH)
          JAMP2(:,:)=C_JAMP2(:,:,KCH)
          ANS(:,:)=C_ANS(:,:,KCH)
          HEL_FAC=1D0
          CALCULATEDBORN=.TRUE.
          KCNEXT=3-KCH
          RETURN
        ENDIF
        KCH=-1
      ELSE
        KCH=0
      ENDIF
'''
COUNT = '''        IF (IAND(C_CALLS,C_CALLS-1).EQ.0) WRITE(*,*)
     $   'BORN CACHE calls, copies ',C_CALLS,C_HITS
'''
STORE = '''C     Store it. The first calls of a configuration still fix the list of helicities and are not stored.
      IF (KCH.EQ.-1.AND.NTRY(NFKSPROCESS).GT.2) THEN
        C_P(:,:,KCNEXT)=P1(:,:)
        C_G(KCNEXT)=G
        C_FKS(KCNEXT)=NFKSPROCESS
        C_SAVEAMP(:,:,KCNEXT)=SAVEAMP(:,:)
        C_AMP2(:,KCNEXT)=AMP2(:)
        C_JAMP2(:,:,KCNEXT)=JAMP2(:,:)
        C_ANS(:,:,KCNEXT)=ANS(:,:)
        KCNEXT=3-KCNEXT
      ENDIF
'''
out = {"madgraph": None, "patched_sha256": {}}
files = sorted(glob.glob(sys.argv[1] + "/SubProcesses/P*/born.f"))
if not files: sys.exit("no born.f below " + sys.argv[1])
for f in files:
    s = open(f).read()
    if "gen_born_cache.py" in s: sys.exit(f + " is patched already")
    i = s.index("      SUBROUTINE SBORN_SPLITORDERS(P1,ANS)"); j = s.index("\n      END\n", i); b = s[i:j]
    v = [x for x in VERSIONS if "MadGraph5_aMC@NLO v. %s," % x in b]
    if len(v) != 1 or out["madgraph"] not in (None, v[0]): sys.exit(f + " is not from one of MadGraph5_aMC@NLO " + ", ".join(VERSIONS))
    out["madgraph"] = v[0]
    nc = re.search(r"JAMP2\(0:(\d+),0:NAMPSO\)", b).group(1)
    def put(text, mark, new, before):
        if text.count(mark) != 1: sys.exit("%s: %d places for %r" % (f, text.count(mark), mark))
        return text.replace(mark, new + mark if before else mark + new)
    b = put(b, "      LOGICAL COND_IJ\n", DECL % {"nc": nc}, False)
    b = put(b, "      DO JJ=1,NGRAPHS\n        AMP2(JJ)=0D0\n", LOOK % {"count": COUNT if "--count" in sys.argv else ""}, True)
    k = b.rindex("      CALCULATEDBORN=.TRUE."); b = b[:k] + STORE + b[k:]
    s = s[:i] + b + s[j:]
    open(f, "w").write(s)
    out["patched_sha256"][f.split("/SubProcesses/")[1]] = hashlib.sha256(s.encode()).hexdigest()
json.dump(out, open(sys.argv[1] + "/born_cache.json", "w"), indent=1)
print("patched %d files" % len(files))
