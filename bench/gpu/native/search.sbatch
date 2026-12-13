#!/bin/bash
#SBATCH -J g5-p3-search
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -A m4958_g
#SBATCH -t 00:28:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-paired-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
python3 bench/gpu/native/require_angle.py "$A" 63107284
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
mkdir "$A/p3-paired-$SLURM_JOB_ID"
(cd "$A/geo-63109035" && sha256sum -c range.sha256)
export G5_RETAIN_REASON=1
root=$A/p3-paired-$SLURM_JOB_ID
cp bench/gpu/native/golden_pair.sh "$root/driver.sh"
sha256sum "$root/driver.sh" > "$root/driver.sha256"
rc=0
# One allocation per population. The first entry is the comparison
# parent. Its transport binary must match every child in the population.
threads=$1
shift
[[ "$threads" =~ ^(8|16|32)$ ]] && (( $#>=2 && $#<=7 ))
printf '%s\n' "$@" > "$root/population"
echo "$threads" > "$root/threads"
parent=""
for record in "$@"; do
  IFS=: read -r name build option <<< "$record"
  [[ "$name" =~ ^[a-z0-9_]+$ && "$build" =~ ^[0-9]+(-[a-z0-9_]+)?$ ]]
  if [[ -z $parent ]]; then parent="$build"; fi
  cmp "$A/link-$parent/lib/libG5Transport.so" "$A/link-$build/lib/libG5Transport.so"
done
n=0
journal_control=""
journal_checked=""
route_checked=""
branch_checked=""
index_checked=""
for record in "$@"; do
  IFS=: read -r name build option <<< "$record"
  export G5_BANK_CASE="$name"
  unset G5_LIVE_TUNING
  case "$option" in
    default) ;;
    packed) export G5_LIVE_TUNING="G5_PACK_PAIRS=1" ;;
    packcheck) export G5_LIVE_TUNING="G5_PACK_PAIRS=2" ;;
    e[0-9]*) G5_LIVE_TUNING=$(python3 -B bench/gpu/native/schedule_search.py env "${option#e}"); export G5_LIVE_TUNING ;;
    volumecheck) export G5_LIVE_TUNING="G5_VERIFY_RELOCATE=1" ;;
    volumeasync) export G5_LIVE_TUNING="G5_VERIFY_RELOCATE=1 G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1" ;;
    pathcheck) export G5_LIVE_TUNING="G5_VERIFY_PATHS=1" ;;
    verify) export G5_LIVE_TUNING="G5_VERIFY_BIRTH=1" ;;
    handler[12]async)
      [[ "$parent" == *-courier && "$build" == "$parent" && -n $journal_control ]] || exit 2
      export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_COURIER_MODE=${option:7:1}" ;;
    joinasync) export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_JOIN_LIVE=1" ;;
    stage*)
      threshold=${option#stage}
      [[ $threshold =~ ^-?[0-9]+$ ]] || exit 1
      export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_STAGEOUT_ROOTS=$threshold" ;;
    indexcheckasync|indexasync)
      [[ $parent == 63113742-pathasync && -n $journal_control ]] || exit 2
      if [[ $option == indexcheckasync ]]; then
        [[ $build == *-stackindexcheck ]] || exit 2
      else
        [[ ($build == *-stackindex || $build == *-stackindexplus) && -n $index_checked ]] || exit 2
      fi
      export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1" ;;
    markcheckasync|markasync)
      [[ $parent == *-marked && -n $journal_control ]] || exit 2
      if [[ $option == markcheckasync ]]; then
        [[ $build == *-gpumarkcheck ]] || exit 2
      else
        [[ ($build == *-gpumark || $build == *-linear) && -n $branch_checked ]] || exit 2
      fi
      export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_MARK_BRANCHES=1" ;;
    cellcheckasync|cellasync)
      [[ $build == "$parent" && $build == *-hitroute && -n $journal_control ]] || exit 2
      mode=check
      if [[ $option == cellasync ]]; then
        [[ -n $route_checked ]] || exit 2
        mode=use
      fi
      export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_HIT_ROUTE_MODE=$mode" ;;
    shadowasync) export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_JOURNAL=2" ;;
    deltaasync)
      [[ $journal_checked == "$build" ]] || exit 2
      export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_JOURNAL=1" ;;
    packasync) export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_PACK_PAIRS=1" ;;
    verifyasync) export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_PACK_PAIRS=2" ;;
    pair) export G5_LIVE_TUNING="G5_JOIN_LIVE=1" ;;
    async) export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1" ;;
    *) exit 2 ;;
  esac
  action=native
  if (( n==0 )); then action=both; fi
  n=$((n+1))
  label=$root/$name
  code=0
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash "$root/driver.sh" 63107126 "$build" "$action" "$threads" 73001 43101 || code=$?
  echo "$code" > "$label/exit_code"
  if (( code )); then
    if [[ $option == shadowasync || $option == cellcheckasync || $option == markcheckasync || $option == indexcheckasync ]]; then exit 1; fi
    rc=1; continue
  fi
  for file in "$label"/native/w?.log; do
    test "$(grep -c 'G5_RESUME_TRUTH recovered=' "$file")" = 32
    if grep -E 'G5_RESUME_TRUTH .*pending=[1-9]' "$file"; then exit 2; fi
    if [[ $option == e* ]]; then grep -q "G5_LIVE_GENES bits=$(( ${option#e} % 128 )) " "$file"; fi
    if [[ $option == pair || $option == joinasync ]]; then grep -q 'G5_JOIN events=2' "$file"; fi
    if [[ $option == stage* && $option != stage0 ]]; then grep -q 'G5_STAGEOUT key=' "$file"; fi
    if [[ $option == shadowasync ]]; then grep -q 'G5_JOURNAL mode=2 ' "$file"; fi
    if [[ $option == deltaasync ]]; then grep -q 'G5_JOURNAL mode=1 ' "$file"; fi
    if [[ $parent == *-courier ]]; then
      mode=0
      if [[ $option == handler* ]]; then mode=${option:7:1}; fi
      grep -q "G5_COURIER mode=$mode " "$file"
      if ((mode)); then grep -Eq "G5_COURIER mode=$mode handlers=[34]" "$file"; fi
    fi
    if [[ $parent == *-marked ]]; then
      mark=1
      if [[ $option == async ]]; then mark=0; fi
      test "$(grep -c "G5_BRANCH_TAGS active=$mark bytes=192" "$file")" = 2
    fi
    if [[ $option == *async || $option == stage* ]]; then grep -q 'G5_ASYNC_SERVICE enabled=1' "$file"; fi
  done
  if [[ $option == async && $n == 1 ]]; then journal_control=$label; fi
  if [[ $option == indexcheckasync ]]; then
    python3 -B bench/gpu/native/stack_check.py "$journal_control" "$label" > "$label/children.json"
    index_checked=$label
  elif [[ $option == indexasync ]]; then
    python3 -B bench/gpu/native/stack_check.py "$journal_control" "$label" "$index_checked" > "$label/children.json"
  fi
  if [[ $option == markcheckasync ]]; then
    python3 -B bench/gpu/native/closed_check.py "$journal_control" "$label" > "$label/branches.json"
    branch_checked=$label
  elif [[ $option == markasync ]]; then
    python3 -B bench/gpu/native/closed_check.py "$journal_control" "$label" "$branch_checked" > "$label/branches.json"
  fi
  if [[ $option == cellcheckasync || $option == cellasync ]]; then
    if [[ $option == cellcheckasync ]]; then
      python3 -B bench/gpu/native/route_check.py "$journal_control" "$label" > "$label/route.json"
      route_checked="$label"
    else
      python3 -B bench/gpu/native/route_check.py "$journal_control" "$label" "$route_checked" > "$label/route.json"
    fi
  fi
  if [[ $option == shadowasync || $option == deltaasync ]]; then
    [[ -n $journal_control && $parent == "$build" ]] || exit 2
    mode=1
    if [[ $option == shadowasync ]]; then mode=2; fi
    python3 -B bench/gpu/native/delta_check.py "$journal_control" "$label" "$mode" > "$label/journal.json"
    if [[ $mode == 2 ]]; then journal_checked=$build; fi
  fi
done
exit "$rc"
