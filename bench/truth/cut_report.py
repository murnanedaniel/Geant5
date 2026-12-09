#!/usr/bin/env python3
"""Report of an offline truth cut and the stages after Geant4 on it (bench/jobs/truth_cut_role.sh).

    cut_report.py <truth_cut result dir> [--runs N]

Lists: the cut statistics (particles before and after, links moved, by collection); the Geant4 collections the cut
changed (bitwise.py); the size of the Geant4 files and the published tables; every stage with its units that
ended well and the per-unit CPU; units that failed with the last lines of their logs; and, file type by file
type, how many outputs differ and which columns or branches. Runs in the image (python 3.13) or on the host
with python 3.6 or later.
"""
import argparse
import collections
import glob
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "chain"))
from fingerprint import items  # noqa: E402


def kind(path):
    p = path.split("/")
    if p[0] == "runs":
        return p[2]
    return "/".join(p[:3])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--runs", type=int, default=32)
    a = ap.parse_args()
    d = a.dir

    # 1. The cut.
    tot = collections.Counter()
    links = collections.Counter()
    moved = collections.Counter()
    for f in sorted(glob.glob(os.path.join(d, "cut_stats", "*.json"))):
        s = json.load(open(f))
        for k in ("events", "particles_in", "particles_out", "born_in_calo", "kept_for_tracker_hit"):
            tot[k] += s.get(k, 0)
        for r, v in s["born_by_region"].items():
            tot["born_" + r] += v
        for c, (nl, nm) in s["links"].items():
            links[c] += nl
            moved[c] += nm
    if not tot["events"]:
        print("== no offline cut: the files come from a run with the truncated truth record")
    print("== cut: %d files" % len(glob.glob(os.path.join(d, "cut_stats", "*.json"))))
    print("events %d; MCParticles %d -> %d (%.1f%% kept); dropped as born in a calorimeter region %d, as descendants %d" % (
        tot["events"], tot["particles_in"], tot["particles_out"], 100.0 * tot["particles_out"] / max(1, tot["particles_in"]),
        tot["born_in_calo"], tot["particles_in"] - tot["particles_out"] - tot["born_in_calo"]))
    print("kept for a tracker hit although born in a calorimeter region or below a dropped particle: %d" % tot["kept_for_tracker_hit"])
    print("born in: " + ", ".join("%s %d" % (k[5:], v) for k, v in sorted(tot.items()) if k.startswith("born_") and k != "born_in_calo"))
    print("%-36s %12s %12s %8s" % ("links to a particle", "links", "moved", "share"))
    for c in sorted(links):
        print("%-36s %12d %12d %7.2f%%" % (c, links[c], moved[c], 100.0 * moved[c] / max(1, links[c])))

    # 2. Geant4 files.
    try:
        b = json.load(open(os.path.join(d, "bitwise_geant4_ref_vs_cut.json")))
        print("== Geant4 files, cut against uncut: %s events compared; collections that differ: %s" % (
            b.get("events_compared"), b.get("differing_events_by_collection")))
    except (OSError, ValueError) as e:
        print("== Geant4 bitwise comparison missing: %s" % e)
    sizes = collections.defaultdict(int)
    try:
        for line in open(os.path.join(d, "geant4_file_sizes.txt")):
            n, p = line.split()
            sizes["cut" if "/cut/runs/" in p else "ref"] += int(n)
        print("Geant4 files: uncut %.1f MB, cut %.1f MB (%+.1f%%)" % (
            sizes["ref"] / 1e6, sizes["cut"] / 1e6, 100.0 * (sizes["cut"] / sizes["ref"] - 1)))
    except (OSError, ValueError, ZeroDivisionError):
        pass
    for arm in ("ref", "cut"):
        try:
            t = collections.Counter()
            for line in open(os.path.join(d, "parquet_sizes_%s.txt" % arm)):
                n, p = line.split()
                t[p.split("/parquet/")[1].rsplit("/", 1)[0]] += int(n)
            print("published tables %s: %s" % (arm, ", ".join("%s %.2f MB" % (k, v / 1e6) for k, v in sorted(t.items()))))
        except (OSError, ValueError):
            pass

    # 3. Stages.
    print("== stages")
    for s, n in (("digi", a.runs), ("pandora", a.runs), ("tables", a.runs), ("package", 1)):
        for arm in ("ref", "cut"):
            try:
                r = json.load(open(os.path.join(d, "%s_%s.json" % (s, arm))))
            except (OSError, ValueError):
                print("%-8s %-4s no record" % (s, arm))
                continue
            print("%-8s %-4s units ok %s of %d, CPU s per event %s, peak RSS per unit %s GiB" % (
                s, arm, r.get("units_ok"), n, r.get("cpu_s_per_event"), r.get("peak_rss_gib_per_unit_max")))
            for u in r.get("per_unit", []):
                if u.get("rc_container") not in (0, None) or u.get("rc") not in (0, None):
                    log = os.path.join(d, "work_%s_%s" % (s, arm), "units", "%s.log" % u.get("unit"))
                    tail = open(log).read().strip().splitlines()[-4:] if os.path.exists(log) else []
                    print("   unit %s failed: %s" % (u.get("unit"), " | ".join(tail)[:600]))

    # 4. Outputs.
    try:
        fr = json.load(gzip.open(os.path.join(d, "fp_ref.json.gz")))["files"]
        fc = json.load(gzip.open(os.path.join(d, "fp_cut.json.gz")))["files"]
    except (OSError, ValueError) as e:
        print("== no fingerprints: %s" % e)
        return 0
    print("== outputs: %d files uncut, %d cut; only uncut %d, only cut %d" % (
        len(fr), len(fc), len(set(fr) - set(fc)), len(set(fc) - set(fr))))
    for f in sorted(set(fr) - set(fc))[:10]:
        print("   only uncut:", f)
    n_files = collections.Counter(kind(f) for f in fr)
    n_diff = collections.Counter()
    cols = collections.defaultdict(collections.Counter)
    for f in sorted(set(fr) & set(fc)):
        ri, ci = items(fr[f]), items(fc[f])
        dd = [k for k in set(ri) | set(ci) if ri.get(k) != ci.get(k)]
        if dd:
            n_diff[kind(f)] += 1
            for k in dd:
                cols[kind(f)][k] += 1
    print("%-34s %6s %6s  items that differ (files)" % ("output", "files", "differ"))
    for k in sorted(n_files):
        c = cols.get(k, {})
        print("%-34s %6d %6d  %s" % (k, n_files[k], n_diff[k], ", ".join("%s (%d)" % (x, v) for x, v in sorted(c.items()))[:2000]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
