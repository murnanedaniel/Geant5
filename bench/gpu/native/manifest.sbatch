#!/bin/bash
#SBATCH -J g5-p3-files
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:06:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-files-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A"
O=p3-files-$SLURM_JOB_ID
mkdir "$O"
srun -N1 -n1 -c16 python3 native/bench/gpu/native/manifest.py "$O"
sha256sum "$O/retained.sha256"
