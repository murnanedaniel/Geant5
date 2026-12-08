#!/usr/bin/env python3
"""Bit-identity of one build across thread layouts (issue #10).

  python3 bench/gate/layouts.py --tag patched --dir RESULTS --result out.json \
      --pair 16x1 16x8_a --pair 16x8_a 16x8_b ...

For every layout L the directory holds `<tag>_<L>.json` (the bench.py result of the run, with
its Slurm job id) and `fingerprint_<tag>_<L>.json` (bitwise.py merge of the worker outputs, in
worker order, so events are keyed 'worker:event number'). Each pair is compared with
bitwise.compare. Exit code 0 if every pair is identical, 1 otherwise.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bitwise  # noqa: E402

RUN_KEYS = ("slurm_job_id", "git_commit", "image_digest", "host", "date_utc", "overrides", "layout", "label")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--result", required=True)
    ap.add_argument("--pair", nargs=2, action="append", required=True, metavar=("A", "B"))
    a = ap.parse_args(argv)
    layouts = sorted({x for p in a.pair for x in p})
    runs, fps = {}, {}
    for lay in layouts:
        with open(os.path.join(a.dir, "%s_%s.json" % (a.tag, lay))) as f:
            r = json.load(f)
        runs[lay] = {k: r.get(k) for k in RUN_KEYS}
        runs[lay]["all_ok"] = r.get("pool", {}).get("all_ok")
        fps[lay] = bitwise.load(os.path.join(a.dir, "fingerprint_%s_%s.json" % (a.tag, lay)))
        runs[lay]["events"] = len(fps[lay]["events"])
    out = {"schema": "geant5-layouts/1", "tag": a.tag, "slurm_job_id": os.environ.get("SLURM_JOB_ID"),
           "runs": runs, "comparisons": []}
    ok = True
    for x, y in a.pair:
        c = bitwise.compare(fps[x], fps[y])
        c["reference"], c["candidate"] = x, y
        out["comparisons"].append(c)
        ok = ok and c["identical"]
        print("%s: %s vs %s: identical=%s, events differing %d of %d"
              % (a.tag, x, y, c["identical"], c["events_differing"], c["events_compared"]))
    out["all_identical"] = ok
    with open(a.result, "w") as f:
        json.dump(out, f, indent=1)
    print("wrote", a.result)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
