#!/bin/bash
#SBATCH -J g5-p3-reasonchk
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:09:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-reason-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-reason-$SLURM_JOB_ID
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS=$A PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
id=${1:?development job}
pids=()
for k in 0 1 2 3; do
  (
    w="$A/pool-$id/screen/w00$k"
    inimage python3 bench/gpu/native/birth_links.py "$A" "$k" "$O/worker-$k.csv" "$id"
    inimage python3 bench/window/production_check.py "$w" --json "$O/window-$k.json"
    inimage python3 bench/gpu/shower/readback.py "$w" "$O/hits-$k.json"
  ) > "$O/read-$k.log" 2>&1 &
  pids+=($!)
done
(
 cd "$A"
 printf '%s\0' "pool-$id"/screen/w00*/{edm4hep.root,contributions-*.bin,log.txt} |
   xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/large.sha256"
 sed "s|pool-$id/|pool-63109488/|" "$O/large.sha256" |grep 'contributions-' |sha256sum -c - > "$O/verified"
 test "$(grep -c ': OK$' "$O/verified")" = 128
) &
pids+=($!)
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
((rc==0)) || exit 1
python3 bench/gpu/native/reason_check.py "$A" "$O" "$id" > "$O/summary.json"
cat "$O/summary.json"
