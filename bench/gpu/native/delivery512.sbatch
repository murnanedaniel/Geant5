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
(cd "$A/p3-golden-63113690" && sha256sum -c hashes.sha256)
(cd "$A/geo-63109035" && sha256sum -c range.sha256)
cp "$A/build-$1/replay" "$O/measure"
cd "$O"
sha256sum measure
export CUDA_CACHE_PATH=$O/cache
export G5_BRANCH_MODE=2 G5_TILED=1 G5_ENCODE=1 G5_READ_EARLY=1 G5_PERSIST_NODES=1 G5_QUERY_MODE=3
unset G5_LEAN_RECORDS G5_RESIDENT_QUEUE G5_DIRECT_FINAL G5_PHOTON_WARP G5_BAND_SPLIT G5_LAUNCHES
case "${2:-base}" in
  evolve)
    shift 2
    (( $#>=2 && $#<=9 )) || exit 1
    for program in "$@"; do [[ $program =~ ^[1-9][0-9]*$ ]] || exit 1; done
    count=$#
    export G5_LAUNCHES=$(IFS=,; echo "$*")
    echo "$G5_LAUNCHES" > programs
    set -- run evolve ;;
  occupancy) set -- "$1" tune; export G5_REQUIRE_OCCUPANCY=1 ;;
  indexed)
    export G5_PHOTON_WARP=2
    cp "$A/geo-63090933/geometry.bin.loss" loss.bin ;;
  bands) export G5_BAND_SPLIT=1 ;;
  faces) export G5_PHOTON_WARP=2 ;;
  photon[012]) export G5_PHOTON_WARP=${2#photon} ;;
  mapped|burst) export G5_DIRECT_FINAL=1 ;;
  grid0|grid1|grid2) export G5_RESIDENT_QUEUE="${2#grid}" ;;
  base|columns|tune|activity) ;;
  *) exit 1 ;;
esac
nvidia-smi -L
rc=0
srun -N1 -n1 -c128 --cpu-bind=none --gpus=4 "$O/measure" "$A" "$A/p3-golden-63113690/roots.bin" \
  "$A/geo-63102599/geometry.bin.active" > log 2>&1 || rc=$?
echo "$rc" > exit_code
tail -12 log
if ((rc)); then exit "$rc"; fi
if [[ ${G5_REQUIRE_OCCUPANCY:-0} == 1 ]]; then test "$(grep -c 'charge_occupancy program=' log)" = 24; fi
test "$(grep -c '^fresh_verified rank=' log)" = 4
if [[ ${2:-base} == evolve ]]; then
  test "$(grep -c 'compact_verified rank=' log)" = "$((count*20))"
  test "$(wc -l < rates.csv)" = "$((1+6*(count+1)))"
  test "$(wc -l < stream.csv)" = "$((1+120*(count+1)))"
elif [[ ${2:-base} == activity ]]; then
  grep -q 'complete activity capture' log
  test "$(wc -l < rates.csv)" = 3
  test "$(wc -l < stream.csv)" = 41
  grep -q 'charges' activity.tsv
  sha256sum activity.tsv > activity.sha256
elif [[ ${2:-base} == tune ]]; then
  test "$(grep -c '^compact_verified rank=' log)" = 60
  test "$(wc -l < rates.csv)" = 25
  test "$(wc -l < stream.csv)" = 481
else
  test "$(wc -l < rates.csv)" = 13
  test "$(wc -l < stream.csv)" = 601
fi
test "$(wc -l < assignment.csv)" = 513
test "$(grep -c 'roundtrip rank=' log)" -ge 40
if [[ ${2:-base} == burst ]]; then test "$(grep -c 'burst_ready rank=' log)" = 4; fi
if [[ ${2:-base} == burst || ${2:-base} == mapped ]]; then test "$(grep -c 'direct_ready rank=' log)" = 4; fi
if [[ ${2:-base} == indexed ]]; then
  test "$(grep -c 'loss_verified rank=' log)" = 4
fi
if [[ ${2:-base} == faces ]]; then
  test "$(grep 'face_verified rank=' log |cut -d' ' -f2,3 |sort -u |wc -l)" = 20
fi
if [[ ${2:-base} == photon[12] || ${2:-base} == faces || ${2:-base} == indexed ]]; then
  test "$(grep -c "photon_map rank=.* mode=$G5_PHOTON_WARP " log)" = 4
  test "$(grep -c "photon_kernel mode=$G5_PHOTON_WARP " log)" = 8
  test "$(grep "photon_verified rank=.* mode=$G5_PHOTON_WARP " log | cut -d' ' -f2,3 |sort -u |wc -l)" = 20
fi
if [[ ${2:-base} == bands ]]; then test "$(grep -c 'band_graph rank=.* enabled=1' log)" = 8; fi
if [[ ${2:-base} == columns || ${2:-base} == faces || ${2:-base} == indexed || ${2:-base} == burst || ${2:-base} == bands || ${2:-base} == photon* || ${2:-base} == mapped ]]; then test "$(grep -c "columns_verified rank=" log)" = 20; fi
if [[ ${2:-base} == grid[12] ]]; then
  test "$(grep -c "resident_grid rank=.* mode=$G5_RESIDENT_QUEUE " log)" = 8
  test "$(grep -c "resident_ready rank=.* mode=$G5_RESIDENT_QUEUE " log)" = 4
  test "$(grep "resident_verified rank=.* mode=$G5_RESIDENT_QUEUE " log | cut -d' ' -f2,3 | sort -u |wc -l)" = 20
fi
sha256sum *.csv log > output.sha256
