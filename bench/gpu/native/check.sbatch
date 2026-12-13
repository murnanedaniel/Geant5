#!/bin/bash
#SBATCH -J g5-p3-check
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:08:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-check-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A"
N=native/bench/gpu/native
O=p3-check-$SLURM_JOB_ID
mkdir "$O"
export TMPDIR=$PWD/$O PYTHONDONTWRITEBYTECODE=1
python3 "$N/power.py" p3-gate-63104136/gate.json "$O/projection.csv"
g++ -std=c++17 -O2 -ffp-contract=off "$N/check_partial.cpp" -o "$O/check"
rc=0
"$O/check" geo-63090933/geometry.bin > "$O/partial.txt" || rc=1
cat "$O/partial.txt"
shopt -s nullglob
files=(p3-input-6310{1747,3922}/{*.ray,*.ref,roots.bin} p3-charge-63102215/*.particles
       p3-celer-6310{2241,2862,4018}/w?/edm4hep.root geo-63102599/geometry.bin*
       link-6310*/lib/*.so build-6310*/replay p3-loop-6310*/smoke
       pool-63104048/smoke/w*/{edm4hep.root,contributions-*.bin}
       p3-gate-63104136/g4/run_*/edm4hep.root)
printf '%s\0' "${files[@]}" |sort -zu |xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/large.sha256"
sha256sum "$O/large.sha256"
wc -l "$O/large.sha256"
exit "$rc"
