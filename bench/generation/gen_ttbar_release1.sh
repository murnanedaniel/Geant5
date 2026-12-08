#!/usr/bin/env bash
# Event generation cost of the golden unit, as ColliderML Release 1 produced it:
# MadGraph5_aMC@NLO 3.5.8, p p > t t~ + 0,1,2 jets at NLO with FxFx merging, showered with
# Pythia 8 through the MadGraph interface, one run of 17,500 requested events on one node.
#
#   bench/generation/gen_ttbar_release1.sh <process tarball> <work dir> <result json> [events] [seed]
#
# The process tarball is the compiled process with its integration grids (ColliderML
# `madgraph_init` stage). The run is the production command, `bin/generate_events -oxf`.
# A sampler records node CPU time every 5 s, which gives CPU seconds and utilisation for
# the matrix-element phase and the shower phase separately. Run it on an otherwise idle
# node. G5_GEN_SETUP is the command that provides the generator environment.
set -uo pipefail
tarball="${1:?process tarball}"
work="${2:?work dir}"
result="${3:?result json}"
events="${4:-17500}"
seed="${5:-157952970}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
setup="${G5_GEN_SETUP:-source /cvmfs/sft.cern.ch/lcg/views/setupViews.sh LCG_107 x86_64-el8-gcc11-opt}"
commit="${G5_GIT_COMMIT:-$(git -C "$here" rev-parse HEAD 2>/dev/null)}"

mkdir -p "$work" && cd "$work"
rm -rf process && mkdir process
t_stage0=$(date +%s.%N)
tar --no-same-owner -xzf "$tarball" -C process
proc="$work/$(dirname "$(dirname "$(ls process/*/bin/generate_events | head -1)")")"
rm -f "$proc/RunWeb" "$proc/RunWeb.lock" "$proc/crashed"
t_stage1=$(date +%s.%N)

# Per-run card settings, as the production stage applies them.
sed -i -E "s/^\s*\S+\s*=\s*nevents\b/ $events = nevents/; s/^\s*\S+\s*=\s*iseed\b/ $seed = iseed/; s/^\s*\S+\s*=\s*event_norm\b/ sum = event_norm/; s/^\s*\S+\s*=\s*ptj\b/ 20.0 = ptj/" "$proc/Cards/run_card.dat"
sed -i -E "s/^nevents\s*=\s*\S+/nevents      = $events/; s/^rnd_seed\s*=\s*\S+/rnd_seed     = $seed/; s/^Qcut\s*=\s*\S+/Qcut       = 40.0/; s/^time_shower_me_corrections\s*=\s*\S+/time_shower_me_corrections  = F/" "$proc/Cards/shower_card.dat"
grep -E "= (nevents|iseed|event_norm|ptj|ickkw|parton_shower|ebeam1|req_acc)\b" "$proc/Cards/run_card.dat" > cards_used.txt
grep -E "^(nevents|rnd_seed|Qcut|njmax|nsplit_jobs)\b" "$proc/Cards/shower_card.dat" >> cards_used.txt

# Node CPU sampler: epoch seconds, then the first line of /proc/stat.
( while true; do echo "$(date +%s.%N) $(head -1 /proc/stat)"; sleep 5; done ) > cpu_samples.txt &
sampler=$!
t0=$(date +%s.%N)
( set +u; eval "$setup" > "$work/setup.log" 2>&1; cd "$proc" && /usr/bin/time -v -o "$work/time.txt" ./bin/generate_events -oxf --name run_build ) 2>&1 \
    | while IFS= read -r line; do echo "$(date +%s.%N) $line"; done > mg.log
t1=$(date +%s.%N)
kill $sampler 2>/dev/null

ev="$proc/Events/run_build"
n_lhe=$(zcat "$ev"/events.lhe.gz 2>/dev/null | grep -c "<event")
hepmc="$(ls "$ev"/events_PYTHIA8_0.hepmc* 2>/dev/null | head -1)"
n_hepmc=0
[ -n "$hepmc" ] && n_hepmc=$( (zcat -f "$hepmc") | grep -c "^E ")
hepmc_bytes=$(stat -c %s "$hepmc" 2>/dev/null || echo 0)

python3 - "$result" <<PY
import json, os, re, sys
t0, t1 = $t0, $t1
samples = []
for line in open("cpu_samples.txt"):
    p = line.split()
    if len(p) > 8:
        samples.append((float(p[0]), [int(x) for x in p[2:10]]))
hz = os.sysconf("SC_CLK_TCK")
ncpu = os.cpu_count()
def busy(v):  # user + nice + system + irq + softirq, in seconds
    return (v[0] + v[1] + v[2] + v[5] + v[6]) / hz
marks = {}
for line in open("mg.log", errors="replace"):
    m = re.match(r"(\d+\.\d+) (.*)", line)
    if not m:
        continue
    t, msg = float(m.group(1)), m.group(2)
    for key, pat in (("me_start", "Generating events"), ("me_end", "Collecting events"), ("shower_start", "Showering events"),
                     ("run_complete", "Run complete")):
        if pat in msg and key not in marks:
            marks[key] = t
def cpu_between(a, b):
    s = [x for x in samples if a <= x[0] <= b]
    return busy(s[-1][1]) - busy(s[0][1]) if len(s) > 1 else 0.0
def phase(a, b):
    w = b - a
    c = cpu_between(a, b)
    return {"wall_s": round(w, 1), "node_cpu_s": round(c, 1), "utilisation": round(c / (w * ncpu), 4) if w > 0 else None}
shower0 = marks.get("shower_start", marks.get("me_end", t1))
tt = {}
for line in open("time.txt"):
    if ":" in line:
        k, v = line.rsplit(":", 1) if "Elapsed" not in line else (line.split("):")[0], line.split("):")[-1])
        tt[k.strip()] = v.strip()
n = $n_hepmc
wall = t1 - t0
res = {
    "schema": "geant5-bench/1", "measurement": "generation",
    "slurm_job_id": os.environ.get("SLURM_JOB_ID"), "git_commit": "$commit",
    "image_digest": None, "environment": """$setup""", "host": os.uname().nodename,
    "generator": "MadGraph5_aMC@NLO 3.5.8, FxFx p p > t t~ + 0,1,2 j [QCD], Pythia 8 shower via the MadGraph interface",
    "process_tarball": "$tarball", "command": "bin/generate_events -oxf --name run_build",
    "cards": open("cards_used.txt").read().splitlines(),
    "logical_cpus": ncpu, "events_requested": $events, "events_lhe": $n_lhe, "events_out": n,
    "survival": round(n / $events, 4) if $events else None,
    "stage_tarball_wall_s": round($t_stage1 - $t_stage0, 1),
    "wall_s": round(wall, 1),
    "user_cpu_s": float(tt.get("User time (seconds)", 0)), "sys_cpu_s": float(tt.get("System time (seconds)", 0)),
    "max_rss_mb_largest_process": round(float(tt.get("Maximum resident set size (kbytes)", 0)) / 1024, 1),
    "phases": {"matrix_elements": phase(marks.get("me_start", t0), shower0), "shower": phase(shower0, t1),
               "whole_run": phase(t0, t1)},
    "hepmc_bytes_per_event_compressed": round($hepmc_bytes / n, 1) if n else None,
}
if n:
    res["node_ms_per_event"] = round(1000.0 * wall / n, 2)
    res["events_per_node_hour"] = round(n / wall * 3600.0, 1)
    res["cpu_s_per_event"] = round(res["phases"]["whole_run"]["node_cpu_s"] / n, 3)
    res["cpu_s_per_event_time_v"] = round((res["user_cpu_s"] + res["sys_cpu_s"]) / n, 3)
    # Ledger convention: tarball staging inside, HepMC splitting outside.
    staged = wall + res["stage_tarball_wall_s"]
    res["node_ms_per_event_with_staging"] = round(1000.0 * staged / n, 2)
    res["events_per_node_hour_with_staging"] = round(n / staged * 3600.0, 1)
json.dump(res, open(sys.argv[1], "w"), indent=1)
print(json.dumps({k: res[k] for k in res if k not in ("cards",)}, indent=1))
PY
