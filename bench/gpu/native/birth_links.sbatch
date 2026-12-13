#!/bin/bash
#SBATCH -J g5-p3-birth
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:07:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-birth-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-birth-$SLURM_JOB_ID
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS=$A PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
pids=()
for k in 0 1 2 3; do
  inimage python3 bench/gpu/native/birth_links.py "$A" "$k" "$O/worker-$k.csv" > "$O/read-$k.log" 2>&1 &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
((rc==0)) || exit 1
python3 bench/gpu/native/birth_report.py "$O" > "$O/summary.csv"
head -20 "$O/summary.csv"
