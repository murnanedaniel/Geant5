#!/usr/bin/env python3
"""Version number of the saved Born amplitudes: every statement that writes SAVEAMP advances a counter.

    python3 saveamp_version.py <madgraph_process>          (prints a summary; exits non-zero on anything unexpected)

The colour-linked Born routines read the saved Born amplitudes from COMMON /TO_SAVEAMP/. The cache of their outputs
(cache_patch.py, modes vcache and vshadow) keys on a version number of that block instead of comparing it. This script
finds every routine of every Fortran file of the process that declares COMMON /TO_SAVEAMP/, under whatever local name,
and every statement in it that names the block's array. A statement that assigns to the array gets
      G5SAV_VER = G5SAV_VER + 1
after it, and the routine gets the declaration of COMMON /G5SAVV/ G5SAV_VER. A statement in which the array is passed
to a CALL, or appears in DATA, EQUIVALENCE, READ or any form other than an assignment to it or a read of it on the right
of an assignment, stops the script: a write the script cannot see would make the cache wrong. An assignment under a
one-line logical IF advances the counter unconditionally, which can only cause a needless recomputation.
The list of writes goes to <madgraph_process>/saveamp_writes.json.
"""
import glob, json, os, re, sys

UNIT = re.compile(r"^\s+(?:[A-Z*0-9 ]*\s)?(SUBROUTINE|FUNCTION|PROGRAM|BLOCK\s*DATA)\s+(\w+)", re.I)
END = re.compile(r"^\s+END\s*(SUBROUTINE\b.*|FUNCTION\b.*)?$", re.I)
COMMON = re.compile(r"COMMON\s*/\s*TO_SAVEAMP\s*/\s*(\w+)", re.I)


def statements(lines):
    """Statements of fixed-form source: (first line index, last line index, text joined without comments)."""
    out, cur = [], None
    for i, l in enumerate(lines):
        if not l.strip() or l[:1] in "Cc*!":
            continue
        if len(l) > 5 and l[5] not in " 0" and cur is not None:
            cur[1] = i
            cur[2] += l[6:].split("!")[0].strip()
            continue
        if cur is not None:
            out.append(tuple(cur))
        cur = [i, i, l[:72].split("!")[0].rstrip()]
    if cur is not None:
        out.append(tuple(cur))
    return out


def process_file(path, log, write=True):
    lines = open(path).read().split("\n")
    st = statements(lines)
    units, start = [], None
    for k, (a, b, t) in enumerate(st):
        if UNIT.match(t) and start is None:
            start = k
        elif END.match(t) and start is not None:
            units.append((start, k))
            start = None
    inserts = {}   # line index -> lines to insert after it
    for u0, u1 in units:
        name = None
        decl_at = None
        for k in range(u0, u1 + 1):
            m = COMMON.search(st[k][2])
            if m:
                name, decl_at = m.group(1), st[k][1]
        if name is None:
            continue
        unit_name = UNIT.match(st[u0][2]).group(2)
        word = re.compile(r"(?<![\w%])" + name + r"(?!\w)", re.I)
        writes = 0
        for k in range(u0 + 1, u1):
            a, b, t = st[k]
            if not word.search(t):
                continue
            body = re.sub(r"^\s*\d*\s*", "", t)
            if re.match(r"(DOUBLE\s+COMPLEX|COMPLEX|COMMON|SAVE)\b", body, re.I):
                if re.match(r"SAVE\b", body, re.I) and word.search(body):
                    pass
                continue
            if re.match(r"(CALL|DATA|EQUIVALENCE|READ|WRITE|PRINT)\b", body, re.I):
                if re.match(r"(WRITE|PRINT)\b", body, re.I) and not re.match(r"WRITE\s*\(\s*\w*\s*,", body, re.I):
                    pass
                sys.exit("refuse: %s, %s: %s is used in: %s" % (path, unit_name, name, body))
            cond = re.match(r"IF\s*\((.*)\)\s*(?!THEN\b)(\w.*)$", body, re.I)
            stmt = body
            if cond and not re.search(r"\bTHEN\s*$", body, re.I):
                # one-line logical IF: find the statement after the balanced condition
                depth, j = 0, body.upper().index("IF") + 2
                for j in range(j, len(body)):
                    if body[j] == "(":
                        depth += 1
                    elif body[j] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                stmt = body[j + 1:].strip()
            lhs = re.match(r"(\w+)\s*(\((?:[^()]|\([^()]*\))*\))?\s*=(?!=)", stmt)
            if lhs and lhs.group(1).upper() == name.upper():
                writes += 1
                inserts.setdefault(b, []).append("      G5SAV_VER = G5SAV_VER + 1")
                log.append({"file": path, "routine": unit_name, "line": a + 1, "statement": body})
                continue
            if lhs and not word.search(stmt[:lhs.end()]):
                continue   # read on the right of an assignment
            if re.match(r"(IF|ELSE\s*IF)\s*\(", body, re.I) and re.search(r"\bTHEN\s*$", body, re.I):
                continue   # read in a condition
            if re.match(r"DO\b", body, re.I):
                continue
            sys.exit("refuse: %s, %s: unknown use of %s: %s" % (path, unit_name, name, body))
        if writes:
            inserts.setdefault(decl_at, []).extend(["      INTEGER*8 G5SAV_VER", "      COMMON /G5SAVV/ G5SAV_VER"])
    if not inserts:
        return 0
    if not write:
        return sum(1 for v in inserts.values() for x in v if "+ 1" in x)
    out = []
    for i, l in enumerate(lines):
        out.append(l)
        out.extend(inserts.get(i, []))
    open(path, "w").write("\n".join(out))
    return sum(1 for v in inserts.values() for x in v if "+ 1" in x)


END_CHK = """
      SUBROUTINE G5SAV_CHK()
C     Version of the saved Born amplitudes (saveamp_version.py --end)
      IMPLICIT NONE
      INCLUDE 'born_nhel.inc'
      INTEGER NGRAPHS
      PARAMETER (NGRAPHS=%(ngraphs)s)
      DOUBLE COMPLEX SAVEAMP(NGRAPHS,MAX_BHEL), PREV(NGRAPHS,MAX_BHEL)
      COMMON/TO_SAVEAMP/SAVEAMP
      INTEGER*8 G5SAV_VER
      COMMON /G5SAVV/ G5SAV_VER
      SAVE PREV
      IF (ANY(TRANSFER(SAVEAMP,(/1_8/)).NE.TRANSFER(PREV,(/1_8/)))) THEN
        G5SAV_VER = G5SAV_VER + 1
        PREV = SAVEAMP
      ENDIF
      END
"""


COLS_CHK = """
      SUBROUTINE G5SAV_CHK()
C     Versions of the saved Born amplitudes, by column (saveamp_version.py --end --cols)
      IMPLICIT NONE
      INCLUDE 'born_nhel.inc'
      INTEGER NGRAPHS
      PARAMETER (NGRAPHS=%(ngraphs)s)
      DOUBLE COMPLEX SAVEAMP(NGRAPHS,MAX_BHEL), PREV(NGRAPHS,MAX_BHEL)
      COMMON/TO_SAVEAMP/SAVEAMP
      INTEGER*8 G5SAV_VER, G5SAV_CV(MAX_BHEL)
      COMMON /G5SAVC/ G5SAV_VER, G5SAV_CV
      DOUBLE PRECISION TCHK, G5T0, G5T1
      INTEGER*8 NCHK
      COMMON /G5SAVT/ TCHK, NCHK
      CHARACTER*40 FNAME
      INTEGER I, J, M
      SAVE PREV
%(t0)s      DO J=1,MAX_BHEL
        DO I=1,NGRAPHS
          IF (TRANSFER(DBLE(SAVEAMP(I,J)),1_8).NE.
     $      TRANSFER(DBLE(PREV(I,J)),1_8) .OR.
     $      TRANSFER(DIMAG(SAVEAMP(I,J)),1_8).NE.
     $      TRANSFER(DIMAG(PREV(I,J)),1_8)) THEN
            G5SAV_VER = G5SAV_VER + 1
            G5SAV_CV(J) = G5SAV_VER
            DO M=I,NGRAPHS
              PREV(M,J) = SAVEAMP(M,J)
            ENDDO
            GOTO 20
          ENDIF
        ENDDO
 20     CONTINUE
      ENDDO
%(t1)s      END
"""
COLS_T1 = """      CALL CPU_TIME(G5T1)
      TCHK = TCHK + (G5T1 - G5T0)
      NCHK = NCHK + 1
      IF (MOD(NCHK, 1000_8).EQ.0) THEN
        WRITE(FNAME,'(A,I0,A)') 'g5savc_', GETPID(), '_log.txt'
        OPEN(UNIT=96, FILE=FNAME, STATUS='REPLACE')
        WRITE(96,'(A,F14.6,A,I14)') 'G5SAVC chk_s ', TCHK,
     $    ' checks ', NCHK
        CLOSE(96)
      ENDIF
"""


def end_mode(proc, log, cols=False, timed=False):
    """Mode --end: every write must be in SBORN_SPLITORDERS, BORN or BORN_POST (Born screen) of born.f, and BORN and
    BORN_POST must be called only from SBORN_SPLITORDERS. Then SBORN_SPLITORDERS calls G5SAV_CHK before each RETURN and before its END: G5SAV_CHK compares
    SAVEAMP with its copy from the last check, bit for bit, and advances G5SAV_VER only if they differ. A rewrite with the
    same values (the Born cache, a recomputation) leaves the number as it was.
    With cols (--cols) the check goes column by column (one helicity of SAVEAMP): a column that differs from its copy gets
    the next value of the counter G5SAV_VER as its own version, G5SAV_CV(column), in COMMON /G5SAVC/. Columns outside the
    present helicity filter can change without changing the versions of the others. With timed (--timed) the check also
    times itself with CPU_TIME and writes g5savc_<pid>_log.txt (seconds and number of checks) every 1000 checks."""
    files = sorted(glob.glob(os.path.join(proc, "**", "*.f"), recursive=True))
    for w in log:
        if os.path.basename(w["file"]) != "born.f" or w["routine"].upper() not in ("SBORN_SPLITORDERS", "BORN", "BORN_POST"):
            sys.exit("refuse: write outside SBORN_SPLITORDERS and BORN: %s" % w)
    n = 0
    for f in files:
        lines = open(f, errors="replace").read().split("\n")
        st = statements(lines)
        unit = None
        for a, b, t in st:
            m = UNIT.match(t)
            if m:
                unit = m.group(2).upper()
            if re.search(r"\bCALL\s+BORN(_POST)?\s*\(", t, re.I) and unit != "SBORN_SPLITORDERS":
                sys.exit("refuse: BORN or BORN_POST is called from %s in %s" % (unit, f))
    for f in sorted(set(w["file"] for w in log)):
        lines = open(f).read().split("\n")
        st = statements(lines)
        out_ins, unit, ngr = {}, None, None
        for a, b, t in st:
            m = UNIT.match(t)
            if m:
                unit = m.group(2).upper()
                continue
            if unit == "SBORN_SPLITORDERS":
                body = re.sub(r"^\s*\d*\s*", "", t)
                if re.match(r"RETURN$", body, re.I) or END.match(t):
                    out_ins.setdefault(a, []).append("      CALL G5SAV_CHK()")
                    n += 1
                if END.match(t):
                    unit = None
        g = re.search(r"PARAMETER \(NGRAPHS=\s*(\d+)\)", open(f).read())
        if cols:
            chk = COLS_CHK % dict(ngraphs=g.group(1), t0="      CALL CPU_TIME(G5T0)\n" if timed else "",
                                  t1=COLS_T1 if timed else "")
        else:
            chk = END_CHK % dict(ngraphs=g.group(1))
        new = []
        for i, l in enumerate(lines):
            new.extend(out_ins.get(i, []))
            new.append(l)
        open(f, "w").write("\n".join(new) + chk)
    return n


def main():
    end = "--end" in sys.argv
    cols = "--cols" in sys.argv
    timed = "--timed" in sys.argv
    for a in ("--end", "--cols", "--timed"):
        if a in sys.argv:
            sys.argv.remove(a)
    if (cols or timed) and not end:
        sys.exit("--cols and --timed need --end")
    proc = sys.argv[1]
    files = sorted(glob.glob(os.path.join(proc, "**", "*.f"), recursive=True))
    for f in files:
        if "G5SAV_VER" in open(f, errors="replace").read():
            sys.exit("%s is already patched" % f)
    log, n, nf, users = [], 0, 0, 0
    for f in files:
        text = open(f, errors="replace").read()
        if not COMMON.search(text):
            continue
        users += 1
        k = process_file(f, log, not end)
        n += k
        nf += k > 0
    other = [f for f in glob.glob(os.path.join(proc, "**", "*"), recursive=True)
             if os.path.isfile(f) and not f.endswith(".f") and re.search(r"\.(f90|F|F90|inc|for)$", f)
             and re.search(r"TO_SAVEAMP", open(f, errors="replace").read(), re.I)]
    if other:
        sys.exit("refuse: TO_SAVEAMP in files of another form: %s" % other[:5])
    if end:
        nc = end_mode(proc, log, cols, timed)
        print("saveamp_version --end: %d checks before the exits of SBORN_SPLITORDERS" % nc)
    json.dump(log, open(os.path.join(proc, "saveamp_writes.json"), "w"), indent=1)
    print("saveamp_version: %d files use TO_SAVEAMP, %d write statements in %d files" % (users, n, nf))
    if n == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
