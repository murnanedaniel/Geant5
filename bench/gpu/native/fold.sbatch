#!/bin/bash
#SBATCH -J g5-p3-fold
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:24:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-fold-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-fold-$SLURM_JOB_ID
mkdir "$O"
root=$A/p3-paired-$1
if [[ ! -d $root/symbols ]]; then
  # Recover an already recorded profile with a fresh copy of the same
  # PGO libraries. The CPU node may lack the GPU driver. Keep unresolved
  # frames in the sample totals.
  T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
  mkdir -p /tmp/g5install
  for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
  set +u
  source bench/jobs/env_perlmutter.sh
  export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS=$A:$T:/opt/nvidia/hpc_sdk
  source bench/jobs/node_setup.sh
  export G5_G4DATA=$(realpath "$A/../../wp0/cache/g4data")
  inimage bash bench/telemetry/make_symfs.sh "$root/objects.txt" "$O/symbols"
  symfs=$O/symbols
else
  symfs=$root/symbols
fi
test -s "$symfs/tmp/g5install/bo-pgo3-g4/lib/libG4tracking.so"
pids=()
export PYTHONDONTWRITEBYTECODE=1
for engine in external native; do
  for rank in 0 1 2 3; do
    (
      worker="$root/profile/$engine/w00$rank"
      perf report --stats -i "$worker/record.data" > "$O/$engine-$rank.stats" 2>/dev/null
      perf script -i "$worker/record.data" --symfs "$symfs" --ns -F tid,time,ip,sym,dso --no-inline 2>"$O/$engine-$rank.err" |
        python3 bench/gpu/native/cycles.py "$worker/bench.json" > "$O/$engine-$rank.json"
    ) &
    pids+=($!)
  done
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
cd "$A"
printf '%s\0' "p3-paired-$1"/profile/*/w00?/{record.data,edm4hep.root} "p3-paired-$1"/profile/native/w00?/contributions-*.bin |
  xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/large.sha256"
exit "$rc"
