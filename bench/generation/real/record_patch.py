"""Records the first N real-emission calls of a channel job: renames SMATRIX_REAL in real_me_chooser.f of one P directory
and adds a wrapper that writes (NFKSPROCESS, G, P, WGT) as stream records to real_points.bin in the working directory.
    record_patch.py <P directory> [N=2000]
Refuses a file that doesn't have exactly one SMATRIX_REAL definition, or that was patched already. Rebuild with make madevent_mintMC."""
import pathlib, sys
p = pathlib.Path(sys.argv[1]) / "real_me_chooser.f"; n = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
s = p.read_text()
head = "      SUBROUTINE SMATRIX_REAL(P, WGT)\n"
if s.count(head) != 1 or "SMATRIX_REAL_ORIG" in s:
    sys.exit("real_me_chooser.f: not the expected code, or patched already")
(p.parent / "real_me_chooser.f.orig").write_text(s)
wrap = """
      SUBROUTINE SMATRIX_REAL(P, WGT)
C     Geant5 recorder: the first NMAX calls of this process, as stream
C     records (NFKSPROCESS, G, P, WGT) in real_points.bin.
      IMPLICIT NONE
      INCLUDE 'nexternal.inc'
      DOUBLE PRECISION P(0:3, NEXTERNAL)
      DOUBLE PRECISION WGT
      INTEGER NFKSPROCESS
      COMMON/C_NFKSPROCESS/NFKSPROCESS
      DOUBLE PRECISION G
      COMMON/STRONG/ G
      INTEGER NREC, NMAX
      PARAMETER (NMAX=%d)
      DATA NREC/0/
      SAVE NREC
      CALL SMATRIX_REAL_ORIG(P, WGT)
      IF (NREC.LT.NMAX) THEN
        IF (NREC.EQ.0) OPEN(UNIT=4711, FILE='real_points.bin',
     $    ACCESS='STREAM', FORM='UNFORMATTED', STATUS='REPLACE')
        WRITE(4711) NFKSPROCESS, G, P, WGT
        FLUSH(4711)
        NREC=NREC+1
        IF (NREC.EQ.NMAX) CLOSE(4711)
      ENDIF
      END
""" % n
p.write_text(s.replace(head, "      SUBROUTINE SMATRIX_REAL_ORIG(P, WGT)\n") + wrap)
print("patched", p)
