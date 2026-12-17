#!/usr/bin/env python3
"""Tests of the input checks of gen_paired_rule.py on small made-up packs. Run with G5_TEST_DIR set to a scratch folder.

Each case must give the stated verdict: a seed missing from both builds, two negative inputs whose ratio is positive,
zero matching pairs, a seed outside the plan, a failed run, and a complete comparison of identical builds.
"""
import json, os, subprocess, sys, tempfile
import numpy as np, pandas as pd
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
from physics_gate import GENERATION
def pack(root, name, seeds, xs=1.0, wsign=1.0, qsign=1.0, fail=()):
    p = os.path.join(root, name); rng = np.random.default_rng(abs(hash(name)) % 2**32)
    for k, s in enumerate(seeds):
        os.makedirs(f"{p}/run_{k}", exist_ok=True); n = 20
        json.dump({"seed": s, "rc": 1 if s in fail else 0, "events_out": n, "events_requested": 40,
                   "fxfx_xs_pb_as_printed": [xs * (1 + 0.01 * rng.standard_normal())]}, open(f"{p}/run_{k}/run.json", "w"))
        w = wsign * np.ones(n); d = {"w": w} | {"w_" + q: qsign * w * rng.uniform(0.5, 1.5, n) for q in GENERATION}
        pd.DataFrame(d).to_parquet(f"{p}/sum_{k}.parquet")
    return p
def run(root, pa, pb, plan, min_pairs=4):
    r = subprocess.run([sys.executable, f"{here}/gen_paired_rule.py", "--plan", *plan, "--a", pa, "--sa", pa + "/sum_%k.parquet",
                        "--b", pb, "--sb", pb + "/sum_%k.parquet", "--min-pairs", str(min_pairs), "--flips", "2000"],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)
root = tempfile.mkdtemp(dir=os.environ["G5_TEST_DIR"]); S = list(range(100, 108)); cases = []
a = pack(root, "a", S); b = pack(root, "b", S)
cases.append(("complete", run(root, a, b, ["100:8"]), {"accepted", "not accepted"}))
cases.append(("seed missing from both builds", run(root, a, b, ["100:9"]), {"incomplete"}))
cases.append(("seed outside the plan", run(root, a, b, ["100:7"]), {"incomplete"}))
cases.append(("zero matching pairs", run(root, a, pack(root, "c", list(range(200, 208))), ["100:8"]), {"incomplete"}))
cases.append(("negative quantities in both builds", run(root, pack(root, "na", S, qsign=-1), pack(root, "nb", S, qsign=-1), ["100:8"]), {"incomplete"}))
cases.append(("negative weight sum in both builds", run(root, pack(root, "wa", S, wsign=-1), pack(root, "wb", S, wsign=-1), ["100:8"]), {"incomplete"}))
cases.append(("negative cross-section in both builds", run(root, pack(root, "xa", S, xs=-1), pack(root, "xb", S, xs=-1), ["100:8"]), {"incomplete"}))
cases.append(("failed run", run(root, a, pack(root, "f", S, fail={103}), ["100:8"]), {"incomplete"}))
bad = 0
for name, out, want in cases:
    ok = out["verdict"] in want; bad += not ok
    print("%-40s %-13s %s %s" % (name, out["verdict"], "ok" if ok else "FAIL", out["problems"][:2]))
sys.exit(bad)
