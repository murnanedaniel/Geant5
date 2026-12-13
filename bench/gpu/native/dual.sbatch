#!/bin/bash
#SBATCH -J g5-p3-dual
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -A m4958_g
#SBATCH -t 00:30:00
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
for layout in single joined; do
  export G5_BANK_CASE=$layout
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/golden_pair.sh 63107126 "$1" native 16 73001 43101
done
cd "$A/p3-paired-$SLURM_JOB_ID"
cmp single/inputs joined/inputs
cmp single/stack.sha256 joined/stack.sha256
for i in 0 1 2 3; do
  if grep -q 'G5_JOIN events=2' single/native/w$i.log; then exit 1; fi
  grep -c 'G5_JOIN events=2' joined/native/w$i.log
done
