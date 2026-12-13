#!/bin/bash
#SBATCH -J g5-p3-gangdata
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:15:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-gangdata-%j.out
set -euo pipefail
umask 027
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
W=$(realpath "$A/../..")
O=$A/p3-gangdata-$SLURM_JOB_ID
mkdir "$O"
stage=$(mktemp -d /tmp/g5-gang-reference.XXXXXXXX)
python3 -B bench/gpu/native/gang_data.py pack "$O" "$W/wp0/cache/g4data" "$stage"
