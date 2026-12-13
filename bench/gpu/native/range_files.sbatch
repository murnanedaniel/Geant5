#!/bin/bash
#SBATCH -J g5-p3-rangeread
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:15:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-bankread-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-bankread-$SLURM_JOB_ID
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS=$A PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
pids=()
for k in 0 1 2 3; do
  inimage python3 bench/gpu/native/bank_files.py "$A/p3-paired-$1/range" "$k" >"$O/worker-$k.json" 2>"$O/worker-$k.log" &
  pids+=($!)
done
cd "$A"
printf '%s\0' "p3-paired-$1"/range/*/w00*/edm4hep.root "p3-paired-$1"/range/native/w00*/contributions-*.bin |
  xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/large.sha256"
sha256sum "$O/large.sha256"
for pid in "${pids[@]}"; do wait "$pid"; done
cat "$O"/worker-?.json
# Keep the failed release and its diagnostic prefixes identifiable,
# with no interpretation of the partial files as physics results.
set -u
cmp p3-paired-63108548/regular/stack.sha256 "p3-paired-$1/range/stack.sha256"
diff -u <(head -3 p3-paired-63108548/regular/inputs) <(head -3 "p3-paired-$1/range/inputs")
if [[ ${2:-} == rest ]]; then
  printf '%s\0' pool-{63109120,63109476}/run_*/production/w000/{contributions-*.bin,edm4hep.root,log.txt} \
    link-{63109475,63109495-range_wide_service,63109495-dual}/lib/*.so \
    build-63109495-{strong,consumer}/replay |
    xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/development.sha256"
else
printf '%s\0' pool-{63108307,63108925,63109079}/run_*/production/w000/{contributions-*.bin,edm4hep.root,log.txt} \
  link-{63108923,63109077,63109118-range_wide_service}/lib/*.so \
  build-63109091-range_{raw,resident,wire}/replay build-63109197-tile/replay build-63108935-dense/replay |
  xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/development.sha256"
fi
sha256sum "$O/development.sha256"
