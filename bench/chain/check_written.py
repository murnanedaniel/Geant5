#!/usr/bin/env python3
"""Is the output of a chain stage complete? For a file system that may refuse writes (quota, no space).

    check_written.py manifest <chain dir> -o manifest.json          sizes of the files of a chain that is known to be good
    check_written.py check <chain dir> <digi|pandora|tables|package> --manifest manifest.json --logs <work dir>

A program can log a failed write and still end with 0. Checked are, for the stage:
  every file of the manifest is there, and its size is within 3% or 64 kB of the manifest's, whichever is more (--ratio for other limits)
  ROOT files are closed: the end recorded in the header is the size of the file
  Parquet files end with their magic bytes
  no log of a unit holds a write error
Ends with 1 and lists the problems if one is found.
"""
import argparse
import glob
import json
import os
import re
import struct
import sys
from concurrent.futures import ThreadPoolExecutor

TABLES = {"calo_cells", "calo_clusters", "pfos", "particles_full", "generator_particles"}
ERRORS = re.compile(r"quota|no space left|EDQUOT|ENOSPC|input/output error|WriteBuffer|error writing|write error|short write"
                    r"|failed to write|cannot write|SysError", re.I)


def stage_of(rel):
    p = rel.split("/")
    if p[0] == "parquet":
        return "package"
    if p[0] != "runs" or len(p) < 3 or not rel.endswith((".root", ".parquet", ".csv")) or p[-1] == "timing.csv":
        return None
    return "tables" if p[2] in TABLES else "pandora" if p[2] == "reco_parts" else "digi"


def walk(base):
    for top in ("runs", "parquet"):
        for r, _, fs in os.walk(os.path.join(base, top)):
            for f in fs:
                p = os.path.join(r, f)
                rel = os.path.relpath(p, base)
                if not os.path.islink(p) and stage_of(rel):
                    yield rel, os.path.getsize(p)


def closed(path):
    with open(path, "rb") as f:
        n = os.path.getsize(path)
        if path.endswith(".root"):
            h = f.read(24)
            if h[:4] != b"root":
                return "no ROOT header"
            end = struct.unpack(">Q", h[12:20])[0] if struct.unpack(">I", h[4:8])[0] >= 1000000 else struct.unpack(">I", h[12:16])[0]
            return None if end == n else "not closed: header says %d bytes, file has %d" % (end, n)
        if path.endswith(".parquet"):
            f.seek(max(0, n - 4))
            return None if f.read() == b"PAR1" else "no Parquet footer"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["manifest", "check"])
    ap.add_argument("chain")
    ap.add_argument("stage", nargs="?")
    ap.add_argument("-o")
    ap.add_argument("--manifest")
    ap.add_argument("--logs")
    ap.add_argument("--ratio", nargs=2, type=float, default=[0.97, 1.03], metavar=("LOW", "HIGH"),
                    help="allowed size over the size in the manifest, for input that differs from that of the manifest")
    a = ap.parse_args()
    if a.cmd == "manifest":
        m = dict(walk(a.chain))
        json.dump(m, open(a.o, "w"), indent=0, sort_keys=True)
        print("%d files, %.1f GB" % (len(m), sum(m.values()) / 1e9))
        return 0
    want = {k: v for k, v in json.load(open(a.manifest)).items() if stage_of(k) == a.stage}
    assert want, "nothing to check for stage %s" % a.stage
    bad = []

    def one(kv):
        p = os.path.join(a.chain, kv[0])
        if not os.path.isfile(p):
            return "%s: missing" % kv[0]
        n = os.path.getsize(p)
        if not min(a.ratio[0] * kv[1], kv[1] - 65536) <= n <= max(a.ratio[1] * kv[1], kv[1] + 65536):
            return "%s: %d bytes, expected about %d" % (kv[0], n, kv[1])
        c = closed(p)
        return "%s: %s" % (kv[0], c) if c else None
    with ThreadPoolExecutor(64) as ex:
        bad += [x for x in ex.map(one, want.items()) if x]
    logs = glob.glob(os.path.join(a.logs, "units", "*.log")) if a.logs else []
    for p in logs:
        hit = [line.strip() for line in open(p, errors="replace") if ERRORS.search(line)]
        if hit:
            bad.append("%s: %s" % (os.path.basename(p), hit[0][:200]))
    print("stage %s: %d files and %d logs checked, %d problems" % (a.stage, len(want), len(logs), len(bad)))
    for b in bad[:20]:
        print("  " + b)
    return 1 if bad or (a.logs and not logs) else 0


if __name__ == "__main__":
    sys.exit(main())
