#!/bin/bash
#SBATCH -J g5-balance-check
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:35:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-balance-check-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
gpu=${1:?GPU job}
policy=${2:-energy}
original=$A/p3-whole-${3:-63117887}
control=$A/p3-whole-$gpu-identity
trial=$A/p3-whole-$gpu-$policy
N=$PWD/bench/gpu/native
O=$A/p3-balance-check-$SLURM_JOB_ID
mkdir "$O"
for item in common.sha256 device.sha256; do
  cmp "$original/$item" "$control/$item"
  cmp "$original/$item" "$trial/$item"
done
cmp "$control/balance.sha256" "$trial/balance.sha256"
sha256sum -c "$trial/balance.sha256"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX G5_RUN_ARGS
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$A" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
pids=()
for rank in 0 1 2 3; do
  inimage python3 -B "$N/balance_check.py" rank "$original" "$control" "$trial" "$A/p3-cpureplay-63112873" "$O" "$rank" \
    > "$O/rank-$rank.log" 2>&1 &
  pids+=($!)
done
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
if ((failed)); then exit 1; fi
python3 -B "$N/capacity.py" "$A" "$O/capacity.csv" "$gpu-identity" "$gpu-$policy"
sha256sum "$O"/rank-?.json "$O/capacity.csv" > "$O/verified.sha256"
cat "$O/capacity.csv"
