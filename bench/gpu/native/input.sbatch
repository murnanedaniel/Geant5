#!/bin/bash
#SBATCH -J g5-p3-input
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
g++ -O3 -std=c++17 -ffp-contract=off -pthread "$A/native/bench/gpu/native/extract.cpp" -o extract
./extract "$A/cpu-63085096/record" "$A/geo-63090933/geometry.bin" | tee counts
sha256sum *.ray *.ref roots.bin > hashes.sha256
