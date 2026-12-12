#!/bin/bash
#SBATCH -J g5-p2-evaluate
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:45:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/evaluate-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/phase2a"
D=bench/gpu/shower
screen=${1:?GPU job}
chain=${2:?reference chain job}
cpu=${3:?workload reference job}
O=$A/analysis-$SLURM_JOB_ID
mkdir "$O"
srun -N1 -n1 -c160 --exclusive --cpu-bind=none bash "$D/downstream.sh" "$screen" screen "$chain" &
reco=$!
srun -N1 -n1 -c64 --exclusive --cpu-bind=none bash "$D/check_output.sh" "$screen" screen > "$O/audit.log" 2>&1 &
audit=$!
rc=0
srun -N1 -n1 -c8 --exclusive python3 "$D/reduce.py" "$A/pool-$screen" --profile "$A/pool-$cpu" --output "$O" > "$O/reduce.log" 2>&1 || rc=1
wait "$audit" || rc=1
wait "$reco" || rc=1
exit "$rc"
