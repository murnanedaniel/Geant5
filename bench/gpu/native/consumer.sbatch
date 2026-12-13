#!/bin/bash
#SBATCH -J g5-p3-consumer
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 00:30:00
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
(cd "$A/p3-golden-$2" && sha256sum -c hashes.sha256)
cp "$A/build-$1/replay" ./smoke
sha256sum smoke
export CUDA_CACHE_PATH=$O/cache
export G5_BALANCE=1
nvidia-smi -L
rc=0
for variant in serial early flight full; do
  mkdir "$O/$variant"
  cd "$O/$variant"
  unset G5_BRANCH_MODE
  unset G5_READ_EARLY
  if [[ $variant != serial ]]; then export G5_READ_EARLY=1; fi
  if [[ $variant == flight ]]; then export G5_BRANCH_MODE=1; fi
  if [[ $variant == full ]]; then export G5_BRANCH_MODE=2; fi
  nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv,noheader,nounits -l 1 > gpu.csv &
  monitor=$!
  trap 'kill "$monitor" 2>/dev/null || true' EXIT
  status=0
  srun -N1 -n1 -c64 --gpus=4 "$O/smoke" "$A" "$A/p3-golden-$2/roots.bin" "$A/geo-$3/geometry.bin.active" > log 2>&1 || status=$?
  echo "$status" > exit_code
  echo variant "$variant" status "$status"
  tail -6 log
  kill "$monitor" 2>/dev/null || true
  wait "$monitor" || true
  trap - EXIT
  if ((status)); then rc=1; fi
done
exit "$rc"
