#!/bin/bash
#SBATCH -J g5-p3-dualcheck
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:14:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-edm-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-edm-$SLURM_JOB_ID
export G5_BANK_SIZE=32
python3 bench/gpu/native/dual_summary.py "$A/p3-paired-${1:?comparison job}" > "$O-join.json"
bash bench/gpu/native/identical.sbatch "$1/joined" "$1/single"
