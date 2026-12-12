#!/bin/bash
#SBATCH -J g5-astra-compare
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 01:00:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/compare-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
D=$A/wt/bench/gpu/exact
O=$A/compare-$SLURM_JOB_ID
mkdir "$O"
cd "$O"
git -C "$A/wt" rev-parse HEAD > version
export TMPDIR=$O OPENBLAS_NUM_THREADS=8 OMP_NUM_THREADS=8 PYTHONDONTWRITEBYTECODE=1
python3 - "$A/cpu-$1/observed.json" "$A/cpu-$2/observed.json" <<'CHECK'
import json, sys
cal, val = [json.load(open(name)) for name in sys.argv[1:]]
assert cal["input"]["sha256"] == val["input"]["sha256"]
a,b = cal["layout"],val["layout"]
assert a["seed"] + a["procs"] <= b["seed"] or b["seed"] + b["procs"] <= a["seed"]
assert a["first_event"] + a["events_per_proc"] <= b["first_event"]
with open("samples.json","w") as output:
    json.dump([a,b],output,indent=2)
CHECK
srun -N1 -n1 -c16 g++ -std=c++17 -Wall -Wextra -pthread -O3 "$D/compare.cpp" -o compare
srun -N1 -n1 -c64 ./compare "$A/cpu-$1/record" "$A/cpu-$2/record" "$A/gate-$3" | tee join.txt
srun -N1 -n1 -c16 python3 "$D/gate.py" | tee summary.txt
python3 "$D/check_gate.py" gate.csv > audit.txt
for name in sums.txt gate.csv draws.txt deciles.txt; do gzip -n -c "$name" > "$name.gz"; done
sha256sum *.gz > hashes.txt
