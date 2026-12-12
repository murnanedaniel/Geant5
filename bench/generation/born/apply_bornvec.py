#!/usr/bin/env python3
"""Born screen: applies bornvec.py to P0_gg_ttxgg/born.f of a process that has screen A (helvec.json), in place.

    apply_bornvec.py <madgraph_process>

Writes bornvec.json (file, hashes before and after) into the process directory."""
import hashlib, json, os, subprocess, sys
proc = sys.argv[1]
if not os.path.exists(os.path.join(proc, "helvec.json")):
    sys.exit("refuse: no helvec.json, apply screen A first")
f = os.path.join(proc, "SubProcesses", "P0_gg_ttxgg", "born.f")
before = hashlib.sha256(open(f, "rb").read()).hexdigest()
tmp = f + ".bornvec"
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "bornvec.py"), f, tmp],
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
if r.returncode:
    sys.exit(r.stdout)
os.replace(tmp, f)
after = hashlib.sha256(open(f, "rb").read()).hexdigest()
json.dump({"file": "SubProcesses/P0_gg_ttxgg/born.f", "sha256_before": before, "sha256_after": after,
           "summary": r.stdout.strip()}, open(os.path.join(proc, "bornvec.json"), "w"), indent=1)
print(r.stdout.strip())
