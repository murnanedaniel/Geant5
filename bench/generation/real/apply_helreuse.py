"""Applies helreuse.py (cache mode) to every real-emission file P*/matrix_<n>.f of a process, in place, and writes
helreuse.json with the checksums before and after. Refuses the whole process if one file is refused or if the
process was changed already. Recompile afterwards (make madevent_mintMC in each P directory).
    apply_helreuse.py <madgraph_process>"""
import glob, hashlib, json, os, subprocess, sys
proc = sys.argv[1]; here = os.path.dirname(os.path.abspath(__file__))
if os.path.exists(os.path.join(proc, "helreuse.json")): sys.exit("refuse: helreuse.json exists")
files = sorted(glob.glob(os.path.join(proc, "SubProcesses", "P*", "matrix_*.f")))
if not files: sys.exit("refuse: no real-emission files")
done = []
for f in files:
    n = os.path.basename(f)[len("matrix_"):-2]
    if not n.isdigit(): sys.exit("refuse: unexpected file name " + f)
    r = subprocess.run([sys.executable, os.path.join(here, "helreuse.py"), f, n, "cache", f + ".g5hr"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if r.returncode != 0:
        for _, g in done: os.remove(g)
        os.remove(f + ".g5hr") if os.path.exists(f + ".g5hr") else None
        sys.exit("refuse: %s: %s" % (f, r.stderr.strip() or r.stdout.strip()))
    done.append((json.loads(r.stdout), f + ".g5hr"))
for (info, g), f in zip(done, files):
    os.replace(g, f)
json.dump({"files": [i for i, _ in done]}, open(os.path.join(proc, "helreuse.json"), "w"), indent=1)
print("rewritten", len(files), "files")
