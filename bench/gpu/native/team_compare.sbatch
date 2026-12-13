#!/bin/bash
#SBATCH -J g5-p3-compare
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:15:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-team-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-team-$SLURM_JOB_ID
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS=$A PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
ref=$A/pool-63107348/screen
test=$A/pool-$1/screen
python3 bench/gpu/native/team_keys.py "$test"
pids=()
for k in 0 1 2 3; do
  (
    w=w00$k
    rc=0
    inimage python3 bench/gate/bitwise.py compare "$ref/$w/edm4hep.root" "$test/$w/edm4hep.root" --json "$O/edm-$k.json" >"$O/compare-$k.log" 2>&1 || rc=1
    for j in {0..31}; do
      file=contributions-$j.bin
      cmp "$ref/$w/$file" "$test/$w/$file" || rc=1
    done
    inimage python3 bench/window/production_check.py "$test/$w" --json "$O/window-$k.json" >"$O/window-$k.log" 2>&1 || rc=1
    exit "$rc"
  ) &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
cd "$A"
printf '%s\0' "pool-$1"/screen/w00*/{contributions-*.bin,edm4hep.root,log.txt} |xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/large.sha256"
sha256sum "$O/large.sha256"
exit "$rc"
