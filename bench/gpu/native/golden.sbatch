#!/bin/bash
#SBATCH -J g5-p3-golden
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:15:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-golden-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
O=$A/p3-golden-$SLURM_JOB_ID
mkdir "$O"
cd "$O"
export TMPDIR=$O
git -C "$A/native" rev-parse HEAD > version
D=$A/native/bench/gpu/native
python3 - "$A" <<'PY'
import sys,json
from pathlib import Path
runs=[json.load((Path(sys.argv[1])/f'cpu-{j}/observed.json').open()) for j in (63085096,63087865)]
assert runs[0]['input']['sha256']==runs[1]['input']['sha256']
for run,first,count in zip(runs,(0,16),(16,112)):
    x=run['layout']
    assert x['first_event']==first and x['events_per_proc']==count and x['seed']==3001
    assert x['same_events'] and run['pool']['all_ok']
print('source',runs[0]['input']['sha256'])
PY
g++ -O3 -std=c++17 -ffp-contract=off -pthread "$D/golden.cpp" -o golden
./golden "$A" |tee counts
sha256sum initial.bin roots.bin events.csv >hashes.sha256
