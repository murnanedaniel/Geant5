#!/bin/bash
#SBATCH -J g5-p3-concurrent
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:29:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-concurrent-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
test "$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | awk '$1>78000 {n++} END{print n+0}')" = 4
export G5_LOCAL_ONLY=1
for count in 32 40 48; do
  export G5_SETUP_LABEL=t$count
  order=first
  if [[ $count == 40 ]]; then order=second; fi
  echo "workers $count order $order"
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/whole.sh "$order" "$count" 128 63121466 overlap shared early pgo
  test -s "$A/p3-whole-$SLURM_JOB_ID-t$count/external/times.json"
done
