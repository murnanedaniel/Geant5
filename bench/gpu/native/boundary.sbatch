#!/bin/bash
#SBATCH -J g5-p3-bounds
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q regular
#SBATCH -N 1
#SBATCH -t 00:22:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-bounds-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
N=$A/native/bench/gpu/native
H=$A/../../wp4/src/g4hepem/G4HepEm
O=$A/p3-bounds-$SLURM_JOB_ID
mkdir -p "$O/tmp"
cd "$O"
export TMPDIR=$O/tmp
flags=(-std=c++17 -O3 -ffp-contract=off -fopenmp -DG4VERSION_NUM=1132 -I"$H/G4HepEmData/include"
       -I"$H/G4HepEmRun/include" -I"$H/G4HepEmDataJsonIO/include")
pids=()
for src in "$H"/{G4HepEmData,G4HepEmDataJsonIO}/src/*.cc "$N/boundary.cpp"; do
  g++ "${flags[@]}" -c "$src" > "$(basename "$src").log" 2>&1 &
  pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid"; done
g++ -fopenmp ./*.o -o check
export OMP_NUM_THREADS=120 OMP_PLACES=cores OMP_PROC_BIND=spread
srun -N1 -n1 -c256 --cpu-bind=none ./check "$A"
python3 "$N/boundary.py" | tee summary.txt
