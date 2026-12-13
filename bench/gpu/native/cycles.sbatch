#!/bin/bash
#SBATCH -J g5-p3-profiler
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -A m4958_g
#SBATCH -t 00:17:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-paired-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
python3 bench/gpu/native/require_angle.py "$A" 63107284
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
mkdir "$A/p3-paired-$SLURM_JOB_ID"
(cd "$A/geo-63109035" && sha256sum -c range.sha256)
export G5_RETAIN_REASON=1
root=$A/p3-paired-$SLURM_JOB_ID
export G5_BANK_CASE=profile G5_PERF_LIVE=1 G5_PERF_PAGES=0
for pages in 128 64 32 16; do
  if perf record -q -e cycles:u -F 199 --call-graph dwarf,4096 -m "$pages" -o "$root/check-$pages.data" -- true; then
    export G5_PERF_PAGES=$pages
    break
  fi
done
((G5_PERF_PAGES>0))
srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/golden_pair.sh 63107126 "$1" both 16 73001 43101
D="$root/profile"
cat "$D"/*/w00?/maps.txt |LC_ALL=C sort -u > "$root/objects.txt"
export G5_SCRATCH=$root G5_NO_G4DATA=1
set +u
source bench/jobs/env_perlmutter.sh
export G5_EXTRA_MOUNTS=/opt/nvidia/hpc_sdk
source bench/jobs/node_setup.sh
export G5_G4DATA=$(realpath "$A/../../wp0/cache/g4data")
inimage bash bench/telemetry/make_symfs.sh "$root/objects.txt" "$root/symbols"
