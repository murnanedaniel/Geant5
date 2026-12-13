#!/bin/bash
#SBATCH -J g5-p3-procs
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:15:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-procs-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
O=$A/p3-procs-$SLURM_JOB_ID
mkdir "$O"
cd "$O"
export TMPDIR=$O
git -C "$A/native" rev-parse HEAD > version
g++ -O3 -std=c++17 -ffp-contract=off -pthread "$A/native/bench/gpu/native/processes.cpp" -o extract
./extract "$A" | tee counts
python3 "$A/native/bench/gpu/native/processes.py"
head -7 summary.csv
sha256sum choices.csv summary.csv > hashes.sha256
