#!/bin/bash
#SBATCH -J g5-p3-seed
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:20:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-edm-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-edm-$SLURM_JOB_ID
mkdir "$O"
input=$A/p3-paired-${1:?match job}
for label in serial parallel reuse; do
  for i in 0 1 2 3; do
    grep -qF 'G5_DDSIM_DONE rc=0 ' "$input/$label/native/w$i.log"
  done
  cmp "$input/serial/stack.sha256" "$input/$label/stack.sha256"
done
rc=0
G5_VERIFY_LABEL=worker bash bench/gpu/native/identical.sbatch "$1/parallel" "$1/serial" parallel || rc=1
G5_VERIFY_LABEL=host bash bench/gpu/native/identical.sbatch "$1/reuse" "$1/parallel" both || rc=1
if [[ -s "$input/celer/times.json" ]]; then
  cmp "$input/serial/stack.sha256" "$input/celer/stack.sha256"
  sha256sum "$input/celer"/external/w00*/edm4hep.root >"$O/external.sha256"
fi
exit "$rc"
