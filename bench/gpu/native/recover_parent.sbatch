#!/bin/bash
#SBATCH -J g5-p3-recheck
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:40:00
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
mapfile -t records < "$root/population"
control=${records[0]%%:*}
# Preserve launcher failures. Recover only these known complete workers.
case "$1/$control" in
  63113473/parent)
    test "$(cat "$root/$control/exit_code")" = 2
    grep -Fq 'unexpected EOF' "$root.out"
    grep -Fq 'StepId=63113473.0' "$root.out" ;;
  63113601/single|63113775/stream)
    test "$(cat "$root/$control/exit_code")" = 127
    grep -Fq 'golden_pair.sh: line 86: vents: command not found' "$root.out"
    grep -Fq 'task 0: Exited with exit code 127' "$root.out" ;;
  *) exit 2 ;;
esac
test ! -e "$root/$control/times.json"
for f in "$root/$control"/{native,external}/w?.log; do
  test "$(grep -c 'G5_DDSIM_DONE rc=0 ' "$f")" = 1
  grep -Fq 'G5_LIBS geant4=/tmp/g5install/bo-pgo3-g4/lib dd4hep=/tmp/g5install/bo-pgo3-dd4hepmt/lib' "$f"
done
for f in "$root/$control"/native/w?.log; do
  if [[ $control == parent ]]; then
    test "$(grep -c 'G5_LIVE_GENES bits=0 ' "$f")" = 2
    grep -Fq 'G5_ASYNC_SERVICE enabled=0' "$f"
  elif [[ $control == single ]]; then
    test "$(grep -c 'G5_PASSIVE_MODE enabled=0' "$f")" = 2
  fi
  test "$(grep -c 'G5_RESUME_TRUTH recovered=' "$f")" = 32
  if grep -E 'G5_RESUME_TRUTH .*pending=[1-9]' "$f"; then exit 2; fi
done
python3 -B bench/gpu/native/golden_times.py "$root/$control" 16 external native > "$O/recovered.json"
cat "$O/recovered.json"
sha256sum "$root/$control"/external/w00*/edm4hep.root > "$O/external.sha256"
rc=0
for record in "${records[@]:1}"; do
  name=${record%%:*}
  if [[ ! -f "$root/$name/exit_code" || "$(cat "$root/$name/exit_code")" != 0 ]]; then
    echo 1 > "$O/$name.rejected"; rc=1; continue
  fi
  ok=0
  python3 -B bench/gpu/native/search_check.py "$root/$control" "$root/$name" > "$O/$name.json" || ok=1
  G5_VERIFY_LABEL=$name bash bench/gpu/native/identical.sbatch "$1/$name" "$1/$control" || ok=1
  echo "$ok" > "$O/$name.rejected"
  if ((ok)); then rc=1; fi
done
exit "$rc"
