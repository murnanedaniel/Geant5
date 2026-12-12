#!/usr/bin/env bash
# One node: what mode direct of the electron manager saves per eligible e- step, from user-mode cycles and instructions (perf stat)
# of one-thread runs in pairs on the same golden events (docs/benchmarks/step_parts.md, step 3).
#   step_cost_node.sh <result dir>
# C_PAIRS pairs (default 64, two cores of one CCX each, the side on the even core alternates), C_EVENTS events per run (default 4),
# official options, lean against direct. Then 8 runs with no event give the cycles of the start, so that the share of the event loop
# can be computed. The runs are bit-identical (ep5), so a pair differs only by the step code and by noise of the machine.
# G5_G4_PREFIX, G5_DD4HEP_PREFIX, G5_PRELOAD, G5_PLUGIN_PATH: the build and plugin.
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res"
export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}" "${G5_G4_PREFIX:?}" "${G5_DD4HEP_PREFIX:?}" "${G5_PRELOAD:?}" "${G5_INPUT:?}"
scr="$(mktemp -d "$G5_SCRATCH/cost.XXXXXX")"; NP="${C_PAIRS:-64}" NE="${C_EVENTS:-4}"
opts=(--slab-walk both --electron-manager lean --zero-field on --constant-field on --late-limit 25.5 --readout-window 25 --late-finish hit
      --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so; echo "pairs=$NP events=$NE options=${opts[*]}"; } > "$res/code.txt"
python3 - "$scr" "$G5_INPUT" "$NP" "$NE" "$here/bench" <<'P' || exit 1
import sys
sys.path.insert(0, sys.argv[5])
import bench
n, e = int(sys.argv[3]), int(sys.argv[4])
bench.slice_inputs([{"input": sys.argv[2], "skip": e * i, "events": e, "tag": "in_%d" % i} for i in range(n)], sys.argv[1])
P
[ -e "$scr/in_0" ] || { mkdir -p "$scr/in_0"; ln -s "$G5_INPUT" "$scr/in_0/input.hepmc3"; }
run() { # run <core> <tag> <input> <events> <mode>
    perf stat -x, -e cycles:u,instructions:u -o "$scr/$2.perf" -- taskset -c "$1" "$here/stack/run_in_image.sh" python3 "$here/stack/ddsim_golden.py" \
        --input "$3" --output "$scr/$2.root" --events "$4" --threads 1 --seed 1001 "${opts[@]}" --electron-manager "$5" > "$scr/$2.log" 2>&1
    rm -f "$scr/$2.root"
}
stamp "pairs: $NP x 2 runs of $NE events"
for p in $(seq 0 $((NP - 1))); do
    a=$((2 * p)) b=$((2 * p + 1)); [ $((p % 2)) = 1 ] && { a=$((2 * p + 1)) b=$((2 * p)); }
    run $a lean_$p "$scr/in_$p/input.hepmc3" "$NE" lean & run $b direct_$p "$scr/in_$p/input.hepmc3" "$NE" direct &
done; wait
stamp "start: 8 runs with no event"
for p in 0 1 2 3; do run $((16 * p)) start_lean_$p "$scr/in_0/input.hepmc3" 0 lean & run $((16 * p + 1)) start_direct_$p "$scr/in_0/input.hepmc3" 0 direct & done; wait
grep -H "G5_ELECTRON_MANAGER\|G5_DDSIM_DONE" "$scr"/*.log | sed "s#$scr/##" > "$res/logs.txt"
for f in "$scr"/*.perf; do grep -v "^#\|^$" "$f" | sed "s#^#$(basename "$f" .perf),#"; done > "$res/perf.csv"   # perf -x ends the cycles line with a comma
python3 - "$res/perf.csv" "$res/logs.txt" "$NP" "$NE" "$res/step_cost.json" <<'P'
import json, re, statistics as st, sys
perf, logs, n, ne, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
v = {}
for l in open(perf):
    f = l.strip().split(",")
    if len(f) > 3 and f[1].replace(".", "").isdigit(): v.setdefault(f[0], {})[f[3].split(":")[0]] = float(f[1])
steps, done = {}, set()
for l in open(logs):
    tag = l.split(".log:")[0]
    m = re.search(r"direct_steps=(\d+)", l)
    if m: steps[tag] = int(m.group(1))
    if "G5_DDSIM_DONE rc=0" in l: done.add(tag)
r = {"pairs": n, "events_per_run": ne, "problems": []}
d = {"cycles": [], "instructions": []}; per = {"cycles": [], "instructions": []}; lean = []; nst = []
for p in range(n):
    a, b = "lean_%d" % p, "direct_%d" % p
    if not (a in done and b in done and a in v and b in v and steps.get(b)): r["problems"].append("pair %d incomplete" % p); continue
    lean.append(v[a]["cycles"]); nst.append(steps[b])
    for k in d:
        x = v[a][k] - v[b][k]; d[k].append(x); per[k].append(x / steps[b])
start = [v[t]["cycles"] for t in v if t.startswith("start_") and t in done]
def ms(x): return (st.mean(x), 2 * st.stdev(x) / len(x) ** 0.5) if len(x) > 1 else (float("nan"), float("nan"))
for k in d:
    r["saved_%s_per_eligible_step" % k] = ms(per[k])
    r["saved_%s_per_run" % k] = ms(d[k])
r["eligible_e-_steps_per_event"] = st.mean(nst) / ne if nst else None
r["start_cycles"] = st.mean(start) if start else None
if lean and start:
    loop = [x - r["start_cycles"] for x in lean]
    frac = [x / y for x, y in zip(d["cycles"], loop)]
    m, e = ms(frac)
    r["saved_share_of_event_loop"] = (m, e)
    r["projected_node_ms_at_83.6"] = (83.6 * m, 83.6 * e)
json.dump(r, open(out, "w"), indent=1)
print(json.dumps(r, indent=1))
P
rc=$?; stamp "step cost rc=$rc"; rm -rf "$scr"; exit $rc
