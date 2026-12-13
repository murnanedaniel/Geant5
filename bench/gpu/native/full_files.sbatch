#!/bin/bash
#SBATCH -J g5-p3-fields
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q regular
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 00:40:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-whole-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
src=/pscratch/sd/d/danieltm/geant5_gate/ref/input
export G5_FULL_FILES=1 G5_LOCAL_ONLY=1
unset G5_SETUP_LABEL G5_GANG
order=${1:-first}
[[ $order == first || $order == second ]]
python3 -B bench/gpu/native/scope.py "$A" "$src" > "$A/p3-capacity-$SLURM_JOB_ID.json"
cat "$A/p3-capacity-$SLURM_JOB_ID.json"
srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/whole.sh "$order" 32 1280 63121466 normal shared early pgo
