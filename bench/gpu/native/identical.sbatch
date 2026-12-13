#!/bin/bash
#SBATCH -J g5-p3-edm
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:12:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-edm-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-edm-$SLURM_JOB_ID${G5_VERIFY_LABEL:+/$G5_VERIFY_LABEL}
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS=$A
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
ref=$A/p3-paired-${2:-63104378}/native
test=$A/p3-paired-${1:?gpu job}/native
pids=()
for k in 0 1 2 3; do
  (
    w=w00$k
    rc=0
    inimage python3 bench/gate/bitwise.py compare "$ref/$w/edm4hep.root" "$test/$w/edm4hep.root" --json "$O/edm-$k.json" > "$O/compare-$k.log" 2>&1 || rc=1
    for ((j=0; j<${G5_BANK_SIZE:-24}; ++j)); do
      name=contributions-$j.bin
      cmp "$ref/$w/$name" "$test/$w/$name" || rc=1
    done
    exit "$rc"
  ) &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
if [[ ${G5_BANK_SIZE:-24} == 24 ]]; then
  python3 bench/gpu/native/drain.py "$ref" "$test" "${@:3}" > "$O/drain.json" || rc=1
  cat "$O/drain.json"
fi
cd "$A"
printf '%s\0' "$ref"/w00*/{contributions-*.bin,edm4hep.root} "$test"/w00*/{contributions-*.bin,edm4hep.root} | xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/large.sha256"
sha256sum "$O/large.sha256"
exit "$rc"
