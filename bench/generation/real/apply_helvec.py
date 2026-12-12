"""Screen A: applies helvec.py to the real-emission files P0_gg_ttxgg/matrix_<n>.f of a process that already has helicity
reuse A (apply_helreuse.py), in place, and appends the lane HELAS routines (helvec_helas.py) for the amplitude routines
these files call to matrix_1.f. Only P0_gg_ttxgg is changed: it holds 89% of the real-emission CPU and is the
subprocess of the replay. Writes helvec.json with the checksums before and after. Refuses the whole process if one file
is refused. Recompile afterwards.
    apply_helvec.py <madgraph_process>"""
import glob, hashlib, json, os, re, subprocess, sys
proc = sys.argv[1]; here = os.path.dirname(os.path.abspath(__file__))
if not os.path.exists(os.path.join(proc, "helreuse.json")): sys.exit("refuse: no helreuse.json, apply A first")
if os.path.exists(os.path.join(proc, "helvec.json")): sys.exit("refuse: helvec.json exists")
pdir = os.path.join(proc, "SubProcesses", "P0_gg_ttxgg")
files = sorted(glob.glob(os.path.join(pdir, "matrix_*.f")))
if not files or not os.path.exists(os.path.join(pdir, "matrix_1.f")): sys.exit("refuse: no real-emission files")
sha = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()
info, outs = [], []
for f in files:
    n = os.path.basename(f)[len("matrix_"):-2]
    if not n.isdigit(): sys.exit("refuse: unexpected file name " + f)
    r = subprocess.run([sys.executable, os.path.join(here, "helvec.py"), f, n, f + ".g5v"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if r.returncode != 0:
        for g in outs + [f + ".g5v"]:
            os.path.exists(g) and os.remove(g)
        sys.exit("refuse: %s: %s" % (f, r.stderr.strip() or r.stdout.strip()))
    outs.append(f + ".g5v"); info.append({"file": f, "before": sha(f), "summary": r.stdout.strip()})
names = sorted(set(m for g in outs for m in re.findall(r"CALL ([A-Z0-9]+_0)V\(", open(g).read())))
lane = os.path.join(pdir, "helas_vec.f.g5v")
r = subprocess.run([sys.executable, os.path.join(here, "helvec_helas.py"), os.path.join(proc, "Source", "DHELAS"), lane]
                   + names, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
if r.returncode != 0:
    for g in outs: os.remove(g)
    sys.exit("refuse: lane HELAS: " + (r.stderr.strip() or r.stdout.strip()))
for g, f in zip(outs, files):
    os.replace(g, f)
with open(os.path.join(pdir, "matrix_1.f"), "a") as m1:
    m1.write("\n" + open(lane).read())
os.remove(lane)
for i in info: i["after"] = sha(i["file"])
json.dump({"files": info, "lane_routines": names}, open(os.path.join(proc, "helvec.json"), "w"), indent=1)
print("helvec applied to", len(files), "files, lane routines", " ".join(names))
