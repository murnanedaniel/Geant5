#!/bin/bash
#SBATCH -J g5-p3-verify
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -t 00:35:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-verify-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-verify-$SLURM_JOB_ID
mkdir "$O"
tool=$PWD/bench/gpu/native/verify_bank.py
cd "$O"
srun -N1 -n1 -c256 --cpu-bind=none python3 -B "$tool" "$A"
cat hashes.sha256
