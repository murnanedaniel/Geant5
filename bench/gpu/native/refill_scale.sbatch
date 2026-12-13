#!/bin/bash
#SBATCH -J g5-p3-scalecheck
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q regular
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 00:55:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-scale-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
python3 -B bench/gpu/native/require_angle.py "$A" 63107284
tool=$PWD/bench/gpu/native/refill_scale_report.py
O=$A/p3-scale-$SLURM_JOB_ID
B=$A/p3-golden-63119700
mkdir "$O"
(cd "$B" && sha256sum -c hashes.sha256)
(cd "$A/geo-63109035" && sha256sum -c range.sha256)
(cd "$A/p3-scale-63122970" && sha256sum -c output.sha256)
cp "$A/build-$1/replay" "$O/measure"
cp "$B"/{mapping.csv,hashes.sha256} "$O/"
cd "$O"
sha256sum measure
export CUDA_CACHE_PATH=$O/cache
export G5_BRANCH_MODE=2 G5_TILED=1 G5_ENCODE=1 G5_READ_EARLY=1 G5_PERSIST_NODES=1 G5_QUERY_MODE=3 G5_PHOTON_WARP=2
export G5_EXPECT_ROOTS=43517772
test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -gt 210000000
nvidia-smi -L
echo 'gpu,utilization,memory' > devices.csv
nvidia-smi --query-gpu=index,utilization.gpu,memory.used --format=csv,noheader,nounits --loop-ms=1000 >> devices.csv &
monitor=$!
rc=0
srun -N1 -n1 -c128 --cpu-bind=none --gpus=4 "$O/measure" "$A" "$B/extended.bin" "$A/geo-63102599/geometry.bin.active" > log 2>&1 || rc=$?
kill "$monitor" || exit 1
wait "$monitor" || true
echo "$rc" > exit_code
tail -10 log
if ((rc)); then exit "$rc"; fi
test "$(grep -c 'fresh_verified rank=' log)" = 4
test "$(grep -c 'photon_verified rank=.* mode=2 ' log)" = 80
test "$(wc -l < rates.csv)" = 37
test "$(wc -l < scaling.csv)" = 1441
python3 -B "$tool" "$O" "$A/p3-scale-63122970"
sha256sum *.csv log verified.json > output.sha256
