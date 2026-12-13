#!/bin/bash
#SBATCH -J g5-p3-connect
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:30:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-connect-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
root=$A/p3-whole-$1
O=$A/p3-connect-$SLURM_JOB_ID
mkdir "$O"
test "$(cat "$root/first_run")" = 1040
test "$(cat "$root/order")" = native
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$A" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
pids=()
for rank in 0 1 2 3; do
  dir="$O/w00$rank"
  mkdir "$dir"
  ln -s "$root/native/w00$rank/edm4hep.root" "$dir/edm4hep.root"
  ln -s "$root/native/w$rank.log" "$dir/log.txt"
  (
    inimage python3 -B bench/window/production_check.py "$dir" --json "$dir/window.json" &&
      inimage python3 -B bench/gpu/native/connection.py "$root" "$dir" "$rank"
  ) > "$dir/check.log" 2>&1 &
  pids+=($!)
done
(cd "$A" && printf '%s\0' "p3-whole-$1"/native/{w00*/edm4hep.root,w00*/contributions-*.bin,w?.log} |
  xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/large.sha256") &
pids+=($!)
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
sha256sum "$O/large.sha256"
((rc==0)) || exit 1
cat "$O"/w00*/report.json
