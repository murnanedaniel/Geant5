#!/bin/bash
#SBATCH -J g5-p3-files
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q regular
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 02:05:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-scale-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
python3 -B bench/gpu/native/require_angle.py "$A" 63107284
O=$A/p3-scale-$SLURM_JOB_ID
mkdir "$O"
[[ $1 =~ ^[0-9]+$ && $2 == 63123871 ]]
B=$A/p3-golden-$2
manifest=$B/hashes.sha256
if [[ -n ${3:-} ]]; then
  [[ $3 =~ ^[0-9]+$ && $1 == 63123856 ]]
  manifest=$A/p3-verify-$3/hashes.sha256
  test "$(wc -l < "$manifest")" = 5
  test -s "$A/p3-verify-$3/large.sha256"
  # Recheck the two actual GPU inputs at use. The CPU recovery already
  # compared all fields in both banks and independently hashed all files.
  (cd "$B" && grep -E '  (mapping.csv|extended.bin)$' "$manifest" > "$O/selected.sha256"
   test "$(wc -l < "$O/selected.sha256")" = 2 && sha256sum -c "$O/selected.sha256")
else
  (cd "$B" && sha256sum -c hashes.sha256)
fi
(cd "$A/geo-63109035" && sha256sum -c range.sha256)
cp "$A/build-$1/replay" "$O/measure"
cp "$B"/mapping.csv "$manifest" "$O/"
tool=$PWD/bench/gpu/native/fresh_report.py
cd "$O"
sha256sum measure
export CUDA_CACHE_PATH=$O/cache
export G5_BRANCH_MODE=2 G5_TILED=1 G5_ENCODE=1 G5_READ_EARLY=1 G5_PERSIST_NODES=1 G5_QUERY_MODE=3 G5_PHOTON_WARP=2
G5_EXPECT_ROOTS=$(awk -F, 'NR>1 {if ($1!=NR-2 || $4<=0) exit 1; s+=$4} END{if(NR!=5121) exit 1; print s}' mapping.csv)
export G5_EXPECT_ROOTS
test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -gt 210000000
nvidia-smi -L
rc=0
srun -N1 -n1 -c128 --cpu-bind=none --gpus=4 "$O/measure" "$A" "$B/extended.bin" "$A/geo-63102599/geometry.bin.active" > log 2>&1 || rc=$?
echo "$rc" > exit_code
tail -12 log
if ((rc)); then exit "$rc"; fi
test "$(grep -c 'fresh_verified rank=.* groups=50' log)" = 4
test "$(grep -c 'columns_verified rank=' log)" = 200
test "$(grep -c 'photon_kernel mode=2 ' log)" = 8
test "$(grep 'photon_verified rank=.* mode=2 ' log |cut -d' ' -f2,3 |sort -u|wc -l)" = 200
test "$(grep -c 'launch_shape program=64 kind=2 .*threads=96 ' log)" = 4
test "$(wc -l < rates.csv)" = 7
test "$(wc -l < stream.csv)" = 1201
python3 -B "$tool" "$O"
sha256sum *.csv log > output.sha256
