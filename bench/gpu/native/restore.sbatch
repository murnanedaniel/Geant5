#!/bin/bash
#SBATCH -J g5-p3-restore
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:15:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-input-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
O=$A/p3-input-$SLURM_JOB_ID
mkdir "$O"
cd "$O"
export TMPDIR=$O
git -C "$A/native" rev-parse HEAD > version
D=$A/native/bench/gpu/native
g++ -O3 -std=c++17 -ffp-contract=off -pthread "$D/restore.cpp" -o restore
g++ -O3 -std=c++17 -ffp-contract=off -pthread -DRESTORED "$D/depth.cpp" -o integrate
./restore "$A" | tee counts
./integrate "$A"
python3 "$D/statistics_cpu.py" depth.csv | tee summary.csv
sha256sum *.ray *.ref roots.bin depth.csv > hashes.sha256
