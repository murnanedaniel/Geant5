#!/bin/bash
#SBATCH -J g5-p2-zero-build
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:12:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/zero-build-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/deliver"
O=$A/zero-$SLURM_JOB_ID
mkdir "$O"
D=bench/gpu/shower
L=$A/link-63092680-protected/lib
export TMPDIR="$O" PYTHONDONTWRITEBYTECODE=1
g++ -std=c++17 -O2 "$D/check_zeros.cpp" -L"$L" -lG5Transport -Wl,-rpath,"$L" -o "$O/check"
python=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
"$python" "$D/select_zeros.py" "$A" "$O" > "$O/manifest.sha256"
cd "$A"
sha256sum "zero-$SLURM_JOB_ID/check" link-63092680-protected/lib/libG5Transport.so >> "$O/manifest.sha256"
