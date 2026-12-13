#!/bin/bash
#SBATCH -J g5-p3-correct
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:30:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-edm-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-edm-$SLURM_JOB_ID
mkdir "$O"
input=$A/p3-paired-${1:?match job}
for label in serial original shared many; do
  for i in 0 1 2 3; do
    grep -qF 'G5_DDSIM_DONE rc=0 ' "$input/$label/native/w$i.log"
  done
  cmp "$input/original/stack.sha256" "$input/$label/stack.sha256"
done
rc=0
G5_VERIFY_LABEL=seeds bash bench/gpu/native/identical.sbatch "$1/original" "$1/serial" parallel || rc=1
G5_VERIFY_LABEL=worker bash bench/gpu/native/identical.sbatch "$1/shared" "$1/original" both || rc=1
G5_VERIFY_LABEL=host bash bench/gpu/native/identical.sbatch "$1/many" "$1/shared" many || rc=1
if [[ -s "$input/celer/times.json" ]]; then
  cmp "$input/original/stack.sha256" "$input/celer/stack.sha256"
  sha256sum "$input/celer"/external/w00*/edm4hep.root >"$O/external.sha256"
fi
if [[ -s "$input/celer16/times.json" ]]; then
  cmp "$input/original/stack.sha256" "$input/celer16/stack.sha256"
  sha256sum "$input/celer16"/external/w00*/edm4hep.root >"$O/external16.sha256"
fi
exit "$rc"
