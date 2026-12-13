#!/bin/bash
#SBATCH -J g5-p3-hi-cmp
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:18:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-edm-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-edm-$SLURM_JOB_ID
mkdir "$O"
root=$A/p3-paired-$1
for pair in regular fast; do
  cmp "$A/p3-paired-63107968/distinct/stack.sha256" "$root/$pair/stack.sha256"
  if [[ $pair == regular ]]; then
    cmp "$A/p3-paired-63107968/distinct/inputs" "$root/regular/inputs"
  else
    # Only the host reader can change in the optimized test.
    diff -u <(cut -c1-64 "$root/regular/inputs"|head -4) <(cut -c1-64 "$root/fast/inputs"|head -4)
  fi
done
export G5_BANK_SIZE=32
rc=0
G5_VERIFY_LABEL=threads bash bench/gpu/native/identical.sbatch "$1/regular" 63107968/distinct || rc=1
G5_VERIFY_LABEL=reader bash bench/gpu/native/identical.sbatch "$1/fast" "$1/regular" || rc=1
sha256sum "$root/regular/external"/w00*/edm4hep.root > "$O/external.sha256"
exit "$rc"
