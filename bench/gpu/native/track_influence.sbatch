#!/bin/bash
#SBATCH -J g5-p3-trackparts
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -t 00:08:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-trackparts-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
tool=$PWD/bench/gpu/native/track_influence.py
O=$A/p3-trackparts-$SLURM_JOB_ID
mkdir "$O"
cd "$O"
ref=$A/p3-precision-63124265
echo "e620ea71680bb3ca1e37863d921a499019e7f828ec86b8001049c5373b3c761a  $ref/large.sha256" | sha256sum -c -
(cd "$ref" && sha256sum -c large.sha256)
sha256sum "$ref"/{precision.csv,large.sha256} > inputs
export OPENBLAS_NUM_THREADS=1
ana=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
srun -N1 -n1 -c32 "$ana" -B "$tool" "$ref"
sha256sum decomposition.csv
