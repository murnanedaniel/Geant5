#!/bin/bash
#SBATCH -J g5-p3-widthcheck
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:20:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-edm-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-edm-$SLURM_JOB_ID
export G5_BANK_SIZE=32
mkdir "$O"
root=$A/p3-paired-$1
test "$(cat "$root/w16/exit_code")" = 0
rc=0
for t in 8 32; do
  test -f "$root/w$t/exit_code" && test "$(cat "$root/w$t/exit_code")" = 0 || continue
  G5_VERIFY_LABEL=w$t bash bench/gpu/native/identical.sbatch "$1/w$t" "$1/w16" || rc=1
done
sha256sum "$root"/w*/external/w00*/edm4hep.root > "$O/external.sha256"
exit "$rc"
