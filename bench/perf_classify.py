#!/usr/bin/env python3
"""Sort a flat perf profile of ddsim into navigation, field, physics, hits and I/O.

  perf report --stdio --no-children --sort dso,symbol -F overhead,dso,symbol ... > flat.txt
  python3 bench/perf_classify.py flat.txt --g4-source <geant4 source dir> --result perf.json

Each sample is charged to the function it was taken in (self time). A Geant4 class is
placed by where its header lives in the Geant4 source tree (for example
source/geometry/navigation or source/processes/electromagnetic), so the split does not
depend on a hand-written list of class names. Symbols outside Geant4 are placed by
shared object. Runs on Python 3.6 or later; needs no packages.
"""
import argparse
import collections
import json
import os
import re
import sys

G4_CLASS = re.compile(r"\b(G4[A-Za-z0-9_]+)")

GEOMETRY = {"navigation": "navigation", "volumes": "navigation", "management": "navigation",
            "divisions": "navigation", "biasing": "navigation", "solids": "solids",
            "magneticfield": "field propagation"}
PROCESSES = {"transportation": "transportation process", "electromagnetic": "EM physics",
             "hadronic": "hadronic physics", "decay": "decay", "management": "process management",
             "cuts": "process management"}
TOP = {"tracking": "stepping and tracking kernel", "track": "stepping and tracking kernel",
       "event": "stepping and tracking kernel", "run": "stepping and tracking kernel",
       "particles": "particles and materials", "materials": "particles and materials",
       "global": "math, tables and utilities", "digits_hits": "hits (Geant4 side)",
       "physics_lists": "physics lists", "intercoms": "other Geant4", "externals": "random numbers and CLHEP"}

DSO_RULES = [
    (re.compile(r"libDDG4EDM4HEP|libpodio|libedm4hep|libRIO|libTree|libCore\.|libzstd|liblzma|liblz4|libz\.|libThread|libImt"),
     "output and ROOT I/O"),
    (re.compile(r"libDDG4|libDDCore|libDDParsers|libOpenDataDetector|libDDRec"), "DD4hep actions and hits"),
    (re.compile(r"libGeant5Bench"), "benchmark plugin"),
    (re.compile(r"libCLHEP|libG4clhep"), "random numbers and CLHEP"),
    (re.compile(r"libm[-.]"), "libm"),
    (re.compile(r"libc[-.]|ld-linux"), "libc (malloc, memcpy)"),
    (re.compile(r"libstdc\+\+|libgcc"), "C++ runtime"),
    (re.compile(r"libGeom|libCling|libHist|libMathCore|libNet|libpython|python3"), "ROOT geometry, cling, Python"),
    (re.compile(r"\[kernel|\[unknown|\[vdso"), "kernel and unresolved"),
]
DD4HEP_FIELD = re.compile(r"Geant4Field|MagneticField|OverlayedField|SolenoidField|ConstantField|CartesianField|fieldComponents|magneticField")


def class_map(g4_source):
    """Geant4 class name -> category, from the location of its header."""
    out = {}
    src = os.path.join(g4_source, "source")
    roots = [r for r, _d, _f in os.walk(src) if os.path.basename(r) == "include"]
    # physics_lists last: it repeats a few class names that belong to processes.
    roots.sort(key=lambda r: (os.path.relpath(r, src).split(os.sep)[0] == "physics_lists", r))
    for root in roots:
        files = os.listdir(root)
        rel = os.path.relpath(root, src).split(os.sep)
        top = rel[0]
        sub = rel[1] if len(rel) > 2 else ""
        if top == "geometry":
            cat = GEOMETRY.get(sub, "navigation")
        elif top == "processes":
            cat = PROCESSES.get(sub, "process management")
        elif top == "physics_lists" and "electromagnetic" in rel:
            cat = "EM physics"
        else:
            cat = TOP.get(top, "other Geant4")
        for f in files:
            name, ext = os.path.splitext(f)
            if ext in (".hh", ".icc") and name.startswith("G4"):
                out.setdefault(name, cat)
    return out


def classify(dso, symbol, cmap):
    if "__tls_get_addr" in symbol:
        return "thread-local storage access"
    if ("libDDG4" in dso or "libDDCore" in dso) and DD4HEP_FIELD.search(symbol):
        return "field evaluation (DD4hep)"
    if "libG4" in dso:
        for m in G4_CLASS.finditer(symbol):
            cat = cmap.get(m.group(1))
            if cat:
                return cat
        lib = re.sub(r"^libG4|\.so.*$", "", dso)
        return {"geometry": "navigation", "processes": "other physics (unplaced)", "tracking": "stepping and tracking kernel",
                "track": "stepping and tracking kernel", "event": "stepping and tracking kernel",
                "run": "stepping and tracking kernel", "global": "math, tables and utilities",
                "particles": "particles and materials", "materials": "particles and materials",
                "digits_hits": "hits (Geant4 side)", "clhep": "random numbers and CLHEP"}.get(lib, "other Geant4")
    for rx, cat in DSO_RULES:
        if rx.search(dso):
            return cat
    return "other"


def parse_flat(path):
    rows = []
    rx = re.compile(r"^\s*([0-9.]+)%\s+(\S+)\s+\[.\]\s+(.*\S)\s*$")
    with open(path, errors="replace") as f:
        for line in f:
            if line.startswith("#"):
                continue
            m = rx.match(line)
            if m:
                rows.append((float(m.group(1)), m.group(2), m.group(3)))
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flat")
    ap.add_argument("--g4-source", required=True)
    ap.add_argument("--result")
    ap.add_argument("--top", type=int, default=40)
    a = ap.parse_args()
    cmap = class_map(a.g4_source)
    rows = parse_flat(a.flat)
    total = sum(r[0] for r in rows) or 1.0
    cats = collections.defaultdict(float)
    by_class = collections.defaultdict(float)
    syms = []
    for pct, dso, sym in rows:
        cat = classify(dso, sym, cmap)
        cats[cat] += pct
        m = G4_CLASS.search(sym) if "libG4" in dso else None
        by_class[(m.group(1) if m else dso, cat)] += pct
        syms.append({"percent": pct, "dso": dso, "symbol": sym[:200], "category": cat})
    res = {
        "schema": "geant5-perf/1",
        "source": a.flat,
        "percent_resolved_in_table": round(total, 2),
        "by_category": [{"category": k, "percent": round(100 * v / total, 2)} for k, v in
                        sorted(cats.items(), key=lambda kv: -kv[1])],
        "by_class": [{"class_or_dso": k[0], "category": k[1], "percent": round(100 * v / total, 2)} for k, v in
                     sorted(by_class.items(), key=lambda kv: -kv[1])[:60]],
        "top_symbols": [dict(s, percent=round(100 * s["percent"] / total, 2)) for s in
                        sorted(syms, key=lambda s: -s["percent"])[:a.top]],
    }
    for k in ("SLURM_JOB_ID", "G5_GIT_COMMIT", "G5_IMAGE_DIGEST", "G5_HOST"):
        res[k.lower().replace("g5_", "")] = os.environ.get(k)
    if a.result:
        with open(a.result, "w") as f:
            json.dump(res, f, indent=1)
    for r in res["by_category"]:
        print("%6.2f%%  %s" % (r["percent"], r["category"]))
    print("-- classes")
    for r in res["by_class"][:25]:
        print("%6.2f%%  %-40s %s" % (r["percent"], r["class_or_dso"], r["category"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
