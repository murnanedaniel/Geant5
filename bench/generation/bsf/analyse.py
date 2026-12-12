#!/usr/bin/env python3
"""Screen B: colour-linked Born time and repeated calls from the counter files of count_patch.py.

Reads g5bsf_<pid>_log.txt from the channel_logs.tgz of every run, sums per P* directory and writes a JSON summary.
Removable work, per directory:
  repeated   time of the calls with the same momenta as the last call of the same routine (time per call of that
             routine times the number of repeats); an upper limit, since equal momenta do not prove equal inputs
  fused      the rest of the time times the share of operations that one kernel per Born point would not redo
             (static_ops.json); an upper limit when a point calls fewer routines than the directory has

    python3 analyse.py <runs dir with run_*/channel_logs.tgz> <static_ops.json> <out.json>
"""
import glob, json, os, re, sys, tarfile, collections


def parse(text):
    lines = text.strip().split("\n")
    m = re.match(r"G5BSF calls\s+(\d+) cpu_s\s+([\d.]+) points\s+(\d+) kmax\s+(\d+)", lines[0])
    head = {"calls": int(m.group(1)), "cpu_s": float(m.group(2)), "points": int(m.group(3))}
    rows = {}
    for l in lines[1:]:
        k, nc, nr, nrp, t = l.split()
        rows[int(k)] = (int(nc), int(nr), int(nrp), float(t))
    return head, rows


def main():
    runs, static, outp = sys.argv[1], json.load(open(sys.argv[2])), sys.argv[3]
    agg = collections.defaultdict(lambda: {"files": 0, "cpu_s": 0.0, "points": 0, "calls": 0, "repeats": 0,
                                           "repeats_in_point": 0, "t_s": 0.0, "t_repeat_s": 0.0, "routines": {}})
    nfiles = 0
    for tgz in sorted(glob.glob(os.path.join(runs, "run_*", "channel_logs.tgz"))):
        with tarfile.open(tgz) as tf:
            for mem in tf.getmembers():
                if not re.search(r"g5bsf_\d+_log\.txt$", mem.name):
                    continue
                d = os.path.normpath(mem.name).split(os.sep)[1]
                head, rows = parse(tf.extractfile(mem).read().decode())
                a = agg[d]; nfiles += 1
                a["files"] += 1; a["cpu_s"] += head["cpu_s"]; a["points"] += head["points"]
                for k, (nc, nr, nrp, t) in rows.items():
                    if nc == 0:
                        continue
                    a["calls"] += nc; a["repeats"] += nr; a["repeats_in_point"] += nrp
                    a["t_s"] += t * 1e-9; a["t_repeat_s"] += t * 1e-9 * nr / nc
                    r = a["routines"].setdefault(k, [0, 0, 0.0]); r[0] += nc; r[1] += nr; r[2] += t * 1e-9
    tot = collections.Counter()
    for d, a in agg.items():
        share = static[d]["removable_share"]
        a["t_fused_s"] = (a["t_s"] - a["t_repeat_s"]) * share
        a["static_removable_share"] = share
        a["routines_in_dir"] = static[d]["routines"]
        a["distinct_routines_per_point"] = (a["calls"] - a["repeats_in_point"]) / max(a["points"], 1)
        for key in ("cpu_s", "t_s", "t_repeat_s", "t_fused_s", "calls", "repeats", "points"):
            tot[key] += a[key]
    out = {"files": nfiles, "total": dict(tot), "dirs": agg}
    json.dump(out, open(outp, "w"), indent=1)
    print(f"counter files {nfiles}; CPU of the processes {tot['cpu_s']:.0f} s")
    print(f"colour-linked Born {tot['t_s']:.0f} s = {tot['t_s'] / tot['cpu_s']:.4f} of the CPU; repeated calls "
          f"{tot['repeats']} of {tot['calls']}, time {tot['t_repeat_s'] / tot['cpu_s']:.4f}; fused part "
          f"{tot['t_fused_s'] / tot['cpu_s']:.4f}")
    for d, a in sorted(agg.items(), key=lambda x: -x[1]["t_s"])[:8]:
        print(f"{d:18s} share of all CPU {a['t_s'] / tot['cpu_s']:.4f}  in its processes {a['t_s'] / a['cpu_s']:.4f}  "
              f"repeats {a['repeats'] / a['calls']:.3f}  routines per point {a['distinct_routines_per_point']:.2f} of "
              f"{a['routines_in_dir']}  removable {(a['t_repeat_s'] + a['t_fused_s']) / tot['cpu_s']:.4f}")


if __name__ == "__main__":
    main()
