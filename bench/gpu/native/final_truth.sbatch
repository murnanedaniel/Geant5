#!/bin/bash
#SBATCH -J g5-p3-fulltruth
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:13:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/pool-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
export G5_ATOMIC_JOB=63102599 G5_FIRST_RUN=1040 G5_NEV=128 G5_RETAIN_REASON=1
python3 -B bench/gpu/native/reason_release.py "$A/p3-reason-${1:?check job}"
sha256sum "$A/link-${2:?build job}"/lib/*.so | cmp "$A/pool-${3:?profile job}/libraries" -
(cd "$A/geo-63109035" && sha256sum -c range.sha256)
srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/team.sh production "$2"
for f in "$A/pool-$SLURM_JOB_ID"/run_*/production/w000/log.txt; do
  test "$(grep -c 'G5_RESUME_TRUTH recovered=' "$f")" = 128
  if grep -E 'G5_RESUME_TRUTH .*pending=[1-9]' "$f"; then exit 2; fi
done
