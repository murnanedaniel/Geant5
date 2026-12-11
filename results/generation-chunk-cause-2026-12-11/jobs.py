"""Per channel job of the chunk-size packs (job 62941020): counters, timers, MadLoop statistics and end time, from the
kept channel logs. Output: one JSON line per job."""
import json, re, sys, tarfile, glob, os
root = sys.argv[1]
pat = {"calls": r"another call to the function:\s+(\d+)", "ev_novi": r"events generated, novi:\s+(\d+)", "ev_virt": r"events generated, virt:\s+(\d+)",
       "ubf_novi": r"upper bound failure, novi:\s+(\d+)", "ubf_virt": r"upper bound failure, virt:\s+(\d+)",
       "vetoed": r"vetoed calls in inclusive cross section:\s+(\d+)", "failed_cuts": r"failed generation cuts:\s+(\d+)",
       "ml_points": r"Total points tried:\s+(\d+)", "ml_qp": r"Quadruple precision used:\s+(\d+)", "ml_unstable": r"Unstable PS point \(and rescued\):\s+(\d+)",
       "ml_init": r"Initialization phase-space points:\s+(\d+)", "t_total": r"Time spent in Total :\s+(\S+)", "t_reals": r"Time spent in Reals_evaluation:\s+(\S+)",
       "t_virt": r"Time spent in Virtuals :\s+(\S+)", "t_nbody": r"Time spent in Nbody_prefactor :\s+(\S+)", "wall": r"Time in seconds:\s+(\d+)"}
for pack in sorted(glob.glob(os.path.join(root, "chunk*_ev6000"))):
    for run in sorted(glob.glob(os.path.join(pack, "run_*"))):
        try: t = tarfile.open(os.path.join(run, "channel_logs.tgz"))
        except Exception: continue
        for m in t.getmembers():
            if not m.name.endswith("log_MINT2.txt") or "P0_gg_ttxgg" not in m.name: continue
            s = t.extractfile(m).read().decode(errors="replace")
            r = {"pack": os.path.basename(pack), "run": os.path.basename(run), "job": m.name.split("SubProcesses/")[1].rsplit("/", 1)[0], "mtime": m.mtime}
            for k, p in pat.items():
                x = re.search(p, s); r[k] = float(x.group(1)) if x else None
            print(json.dumps(r))
