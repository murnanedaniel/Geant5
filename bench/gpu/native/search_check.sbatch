#!/bin/bash
#SBATCH -J g5-p3-popcheck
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
test "$(cat "$root/$control/exit_code")" = 0
sha256sum "$root/$control"/external/w00*/edm4hep.root > "$O/external.sha256"
rc=0
checked_closed=""
checked_route=""
index_checked=""
if [[ ${records[0]} == *-courier:async || ${records[0]} == *-hitroute:async || ${records[0]} == *-marked:async ]]; then
  test "$(cat "$root/threads")" = 16
  prior=63114921/path
  python3 -B bench/gpu/native/search_check.py "$A/p3-paired-$prior" "$root/$control" > "$O/original.json"
  G5_VERIFY_LABEL=original bash bench/gpu/native/identical.sbatch "$1/$control" "$prior"
fi
for record in "${records[@]:1}"; do
  name=${record%%:*}
  if [[ ! -f "$root/$name/exit_code" || "$(cat "$root/$name/exit_code")" != 0 ]]; then
    echo 1 > "$O/$name.rejected"; rc=1; continue
  fi
  ok=0
  python3 -B bench/gpu/native/search_check.py "$root/$control" "$root/$name" > "$O/$name.json" || ok=1
  G5_VERIFY_LABEL=$name bash bench/gpu/native/identical.sbatch "$1/$name" "$1/$control" || ok=1
  policy=${record##*:}
  if [[ $policy == indexcheckasync ]]; then
    python3 -B bench/gpu/native/stack_check.py "$root/$control" "$root/$name" > "$O/$name/children.json" || ok=1
    if ((ok==0)); then index_checked=$name; fi
  elif [[ $policy == indexasync ]]; then
    if [[ -z $index_checked ]]; then
      ok=1
    else
      python3 -B bench/gpu/native/stack_check.py "$root/$control" "$root/$name" "$root/$index_checked" > "$O/$name/children.json" || ok=1
    fi
  fi
  if [[ $policy == cellcheckasync ]]; then
    python3 -B bench/gpu/native/route_check.py "$root/$control" "$root/$name" > "$O/$name/route.json" || ok=1
    if ((ok==0)); then checked_route="$root/$name"; fi
  elif [[ $policy == cellasync ]]; then
    if [[ -z $checked_route ]]; then
      ok=1
    else
      python3 -B bench/gpu/native/route_check.py "$root/$control" "$root/$name" "$checked_route" > "$O/$name/route.json" || ok=1
    fi
  fi
  if [[ $record == *-closedshadow:async || $record == *-gpumarkcheck:markcheckasync ]]; then
    python3 -B bench/gpu/native/closed_check.py "$root/$control" "$root/$name" > "$O/$name/closed.json" || ok=1
    if ((ok==0)); then checked_closed=$name; fi
  elif [[ $record == *-closed:async || $record == *-gpumark:markasync || $record == *-linear:markasync ]]; then
    if [[ -z ${checked_closed:-} ]]; then
      ok=1
    else
      python3 -B bench/gpu/native/closed_check.py "$root/$control" "$root/$name" "$root/$checked_closed" > "$O/$name/closed.json" || ok=1
    fi
  fi
  if [[ $policy == stage* ]]; then
    python3 -B bench/gpu/native/stageout_check.py "$root/$control" "$root/$name" "${policy#stage}" > "$O/$name/split.json" || ok=1
  fi
  echo "$ok" > "$O/$name.rejected"
  if ((ok)); then rc=1; fi
done
exit "$rc"
