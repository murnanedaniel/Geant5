#!/bin/bash
#SBATCH -J g5-p3-audit
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -q regular
#SBATCH -A m4958
#SBATCH -t 00:12:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-work-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-work-$SLURM_JOB_ID
pool=$A/pool-${1:?screen job}
N=$PWD/bench/gpu/native
S=$PWD/bench/gpu/shower
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS=$A PYTHONDONTWRITEBYTECODE=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
python3 "$S/reduce.py" "$pool" --profile "$A/pool-63091925" --output "$O"
python3 "$S/workload_errors.py" "$O" "$O/errors.csv"
python3 "$N/check_work.py" "$pool" "$O"
pids=()
for k in 0 1 2 3; do
  (
    w=$pool/screen/w00$k
    inimage python3 "$S/readback.py" "$w" "$O/hits-$k.json"
    inimage python3 bench/window/production_check.py "$w" --json "$O/window-$k.json"
  ) > "$O/read-$k.log" 2>&1 &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
cd "$A"
printf '%s\0' "pool-$1"/screen/w00*/{contributions-*.bin,edm4hep.root,log.txt} |xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/large.sha256"
sha256sum "$O/large.sha256"
exit "$rc"
