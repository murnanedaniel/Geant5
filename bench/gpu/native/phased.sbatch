#!/bin/bash
#SBATCH -J g5-p3-phased
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 00:28:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-scale-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
O=$A/p3-scale-$SLURM_JOB_ID
mkdir "$O"
cd "$O"
python3 "$A/native/bench/gpu/native/require_angle.py" "$A" "${4:?angle check job}"
export CUDA_CACHE_PATH=$O/cache
nvidia-smi -L
for name in phased_pipeline phased_lineage phased_distinct; do
  mkdir "$O/$name"
  cd "$O/$name"
  cp "$A/build-$1-$name/replay" ./smoke
  sha256sum smoke
  nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv,noheader,nounits -l 1 > gpu.csv &
  monitor=$!
  trap 'kill "$monitor" 2>/dev/null || true' EXIT
  bank=$A/p3-input-$2/roots.bin
  if [[ $name == phased_distinct ]]; then bank=$A/p3-golden-63107126/roots.bin; fi
  srun -N1 -n1 -c64 --gpus=4 ./smoke "$A" "$bank" "$A/geo-$3/geometry.bin.active" |tee log
  kill "$monitor" 2>/dev/null || true
  wait "$monitor" || true
  trap - EXIT
done
