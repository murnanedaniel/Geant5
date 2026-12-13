#!/bin/bash
#SBATCH -J g5-p3-diff
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:09:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-diff-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
T=$(mktemp -d /tmp/g5diff.XXXXXXXX)
pids=()
for i in 0 1 2 3; do
  d=$T/$i
  mkdir "$d"
  rev=80c834f0
  src=resume
  if ((i%2)); then rev=7d648af5; src=regroup; fi
  git archive "$rev" bench/gpu | tar xf - -C "$d"
  # Only add host output after the original hash calculation.
  sed -i '/if (rep<0) hash=current;/a\    if (rep<0) { std::cout<<"dump_hash "<<current<<std::endl; std::ofstream file("hits.bin",std::ios::binary); file.write(reinterpret_cast<char*>(scored.ptr),c.hit*sizeof(Contribution)); file.close(); require(bool(file),"dump"); return; }' "$d/bench/gpu/native/loop.cu"
  if ((i>=2)); then sed -i 's/-arch=sm_80 -Xptxas/--fmad=false -arch=sm_80 -Xptxas/' "$d/bench/gpu/exact/build.sh"; fi
  G5_BUILD_LABEL=$i G5_CUDA_SOURCE=$d/bench/gpu/native/$src.cu srun --exclusive -N1 -n1 -c32 bash "$d/bench/gpu/exact/build.sh" "$A" &
  pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid"; done
