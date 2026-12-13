#!/bin/bash
#SBATCH -J g5-p3-delivery
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 00:29:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-scale-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
python3 -B bench/gpu/native/require_angle.py "$A" 63107284
O=$A/p3-scale-$SLURM_JOB_ID${G5_BATCH_TAG:+-$G5_BATCH_TAG}
mkdir "$O"
B=$A/p3-golden-$2
(cd "$B" && sha256sum -c hashes.sha256)
(cd "$A/geo-63109035" && sha256sum -c range.sha256)
cp "$A/build-$1/replay" "$O/measure"
cp "$B"/{mapping.csv,hashes.sha256} "$O/"
tool=$PWD/bench/gpu/native/fresh_report.py
cd "$O"
sha256sum measure
export CUDA_CACHE_PATH=$O/cache
export G5_BRANCH_MODE=2 G5_TILED=1 G5_ENCODE=1 G5_READ_EARLY=1 G5_PERSIST_NODES=1 G5_QUERY_MODE=3 G5_PHOTON_WARP=2
G5_EXPECT_ROOTS=$(awk -F, 'NR>1 {if ($1!=NR-2 || $4<=0) exit 1; s+=$4} END{if(NR!=1025) exit 1; print s}' mapping.csv)
export G5_EXPECT_ROOTS
nvidia-smi -L
groups=40
if [[ ${4:-default} == wide ]]; then
  test "$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | awk '$1>78000 {n++} END{print n+0}')" = 4
  test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -gt 210000000
  groups=32
fi
rc=0
srun -N1 -n1 -c128 --cpu-bind=none --gpus=4 "$O/measure" "$A" "$B/extended.bin" "$A/geo-63102599/geometry.bin.active" > log 2>&1 || rc=$?
echo "$rc" > exit_code
tail -10 log
if ((rc)); then exit "$rc"; fi
test "$(grep -c 'fresh_verified rank=' log)" = 4
test "$(grep -c 'columns_verified rank=' log)" = "$groups"
test "$(grep -c 'photon_kernel mode=2 ' log)" = 8
test "$(grep 'photon_verified rank=.* mode=2 ' log |cut -d' ' -f2,3 |sort -u|wc -l)" = "$groups"
test "$(wc -l < rates.csv)" = 13
if [[ ${4:-default} == wide ]]; then
  test "$(grep -c '^wide_groups parts=8 ' log)" = 1
fi
if [[ ${4:-default} == brem_replay ]]; then
  test "$(grep -c '^brems_replay rank=' log)" = 8
  test "$(grep '^brems_verified rank=' log |cut -d' ' -f2,3 |sort -u|wc -l)" = "$groups"
fi
if [[ ${4:-default} == brem ]]; then
  test "$(grep -c '^brems_graph rank=' log)" = 8
  test "$(grep '^brems_verified rank=' log |cut -d' ' -f2,3 |sort -u|wc -l)" = "$groups"
fi
if [[ ${4:-default} == shapes ]]; then
  test "$(grep -c 'charge_solids rank=' log)" = 4
  test "$(grep 'face_verified rank=' log |cut -d' ' -f2,3 |sort -u|wc -l)" = "$groups"
fi
if [[ ${4:-default} == fine ]]; then
  test "$(grep -c '^fine_queue checked=8 depth=1' log)" = 8
fi
if [[ ${4:-default} == packed ]]; then
  test "$(grep -c 'charge_pack rank=.* bytes=224 original=288' log)" = 40
fi
if [[ ${4:-default} == sparse ]]; then
  test "$(grep -c 'sparse_photons checked=10 grids=5' log)" = 8
fi
if [[ ${4:-default} == order ]]; then
  test "$(grep -c 'key_order rank=.* compared=1024 passes=2' log)" = 4
fi
if [[ ${4:-default} == head ]]; then
  test "$(grep -c 'mailbox_verified rank=' log)" = 4
fi
if [[ ${4:-default} == grid ]]; then
  test "$(grep -c "grid_config descriptor=" log)" = 8
fi
if [[ ${4:-default} == signed ]]; then
  for sign in 11 -11; do
    test "$(grep -c "signed_step pdg=$sign " log)" = 8
  done
fi
if [[ ${4:-default} == words ]]; then
  test "$(grep -c 'paired_words rank=.* groups=10 differences=0' log)" = 4
fi
if [[ ${4:-default} == photonqueue ]]; then
  test "$(grep -c 'photon_queue rank=.* bytes=176 control=280' log)" = 4
fi
if [[ ${3:-base} == refill ]]; then
  test "$(wc -l < stream.csv)" = "$((1+30*groups))"
else
  test "$(wc -l < stream.csv)" = 481
fi
if [[ ${3:-base} == merge ]]; then
  test -s prefix.csv
fi
if [[ ${3:-base} == fit || ${3:-base} == refill || ${3:-base} == merge ]]; then
  test "$(grep -c 'launch_shape program=64 kind=2 .*threads=96 ' log)" = 4
fi
python3 -B "$tool" "$O"
sha256sum *.csv log > output.sha256
