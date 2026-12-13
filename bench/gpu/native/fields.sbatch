#!/bin/bash
#SBATCH -J g5-p3-fields
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q regular
#SBATCH -N 1
#SBATCH -t 00:07:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-fields-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A"
O=p3-fields-$SLURM_JOB_ID
mkdir "$O"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
srun -N1 -n1 -c16 /global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python native/bench/gpu/native/fields.py "p3-hit-$1" > "$O/fields.txt"
cat "$O/fields.txt"
printf '%s\0' "p3-hit-$1"/*/hits.bin p3-paired-63104378/*/w00*/edm4hep.root p3-paired-63104378/native/w00*/contributions-*.bin |xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/large.sha256"
sha256sum "$O/large.sha256"
