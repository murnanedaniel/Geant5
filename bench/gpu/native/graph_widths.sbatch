#!/bin/bash
#SBATCH -J g5-p3-widths
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:28:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-widths-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
test "$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | awk '$1>78000 {n++} END{print n+0}')" = 4
build=63124799-multiservice
grep -E "^[0-9a-f]{64}  $A/link-$build/lib/.*[.]so$" "$A/services-$build.log" | sha256sum -c -
for width in 2 4 3; do
  export G5_SETUP_LABEL=g$width
  order=first
  if [[ $width == 4 ]]; then order=second; fi
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/whole.sh "$order" 32 128 "$build" normal shared early pools
  base=$A/p3-whole-$SLURM_JOB_ID
  trial=$base-$G5_SETUP_LABEL
  test -s "$trial/external/times.json"
  cmp "$trial/device.sha256" "$base-g2/device.sha256"
  python3 -B bench/gpu/native/graph_widths.py "$A/p3-whole-63119977" "$trial" > "$trial/pools.json"
done
