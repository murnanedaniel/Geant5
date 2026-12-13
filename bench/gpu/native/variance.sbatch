#!/bin/bash
#SBATCH -J g5-p3-variance
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:15:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-variance-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
root=$A/p3-coupled-63118257
R=$A/p3-draws-63117932
O=$A/p3-variance-$SLURM_JOB_ID
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$A" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
cp "$A/p3-drawcheck-63118261/summary.json" "$O/"
(cd "$A" && grep 'edm4hep.root$' p3-drawcheck-63118261/large.sha256 > "$O/inputs"
 grep 'record/production/w000/edm4hep.root$' p3-draws-63117932/large.sha256 >> "$O/inputs"
 test "$(wc -l < "$O/inputs")" = 5
 sha256sum -c "$O/inputs")
inimage python3 -B bench/gpu/native/hit_sources.py "$R" "$root" "$O"
