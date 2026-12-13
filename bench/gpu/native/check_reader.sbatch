#!/bin/bash
#SBATCH -J g5-p3-filecheck
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:05:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-filecheck-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-filecheck-$SLURM_JOB_ID
mkdir "$O"
g++ -O2 -std=c++17 -I "$G5_FROZEN/profile/src" bench/gpu/native/check_reader.cpp -o "$O/check"
echo 'build,guard,executable_bytes,disassembled_fma' > "$O/report.csv"
for build in 63122546-forestcheck 63120977-closedshadow "$@"; do
  [[ $build =~ ^[0-9]+-[a-z0-9]+$ ]]
  file=$A/link-$build/lib/libGeant5Bench.so
  sha256sum "$file" >> "$O/inputs.sha256"
  read -r matches bytes < <("$O/check" "$file")
  instructions=$(objdump -d "$file" | awk '/[[:space:]]v(fn?madd|fn?msub)[a-z0-9]*[[:space:]]/ {count++} END {print count+0}')
  echo "$build,$matches,$bytes,$instructions" |tee -a "$O/report.csv"
done
sha256sum -c --quiet "$O/inputs.sha256"
