#!/bin/bash
#SBATCH -J g5-p3-activity
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:06:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-activity-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
cd "$A/native"
O=$A/p3-activity-$SLURM_JOB_ID
mkdir "$O"
root=$A/p3-scale-$1
(cd "$root" && sha256sum -c activity.sha256 && sha256sum -c output.sha256)
python3 -B bench/gpu/native/activity_report.py "$root" "$O"
