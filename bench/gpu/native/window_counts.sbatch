#!/bin/bash
#SBATCH -J g5-p3-window
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:17:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-window-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-window-$SLURM_JOB_ID
R=$A/p3-cpureplay-63112873
wp9=$(realpath "$A/../../wp9")
tool=$wp9/cache/window_2b97dd9/bin/readout_window
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$A:$wp9/cache" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
sha256sum "$tool" > "$O/filter.sha256"
pids=()
for run in 1032 1034 1036 1038; do
  cp "$A/p3-window-63114235/$run.json" "$O/$run.json"
  cmp "$A/p3-window-63114235/filter.sha256" "$O/filter.sha256"
  inimage "$tool" "$R/generator/g4/run_$run/edm4hep.root" none --no-window --event-order --stats "$O/inline-$run.json" > "$O/$run.log" 2>&1 &
  pids+=($!)
done
cp "$A/p3-window-63114235/large.sha256" "$O/large.sha256"
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
((rc==0)) || exit 1
sha256sum "$O"/*.sha256
/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python   bench/gpu/native/window_counts.py "$O" "$R" "$wp9" |tee "$O/report.csv"
