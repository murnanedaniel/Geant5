#!/bin/bash
#SBATCH -J g5-p3-services
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -t 00:10:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/link-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
export G5_RETAIN_REASON=1 G5_STACK_TRACE=1
pids=()
for kind in "$@"; do
  (
    export G5_LINK_LABEL=$kind G5_SERVICE_SOURCE=$PWD/bench/gpu/native/${kind}.cu
    export G5_HOST_FLAGS="-DG5_GRAPH -DG5_INDEX -DG5_EMPTY -DG5_STREAM -DG5_FAST_HOST -DG5_STREAM_PLAY -DG5_STACK_TRACE"
    case "$kind" in
      multiservice|courier) G5_HOST_FLAGS+=" -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS" ;;
      marked) G5_HOST_FLAGS+=" -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS -DG5_BRANCH_TAGS" ;;
      hitroute) G5_HOST_FLAGS+=" -DG5_HIT_ROUTE -DG5_SCORE_ONCE -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS" ;;
      delta_async) G5_HOST_FLAGS+=" -DG5_DELTA -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS -DG5_SCORE_ONCE" ;;
      dual_async) G5_HOST_FLAGS+=" -DG5_DUAL" ;;
      passive_async) G5_HOST_FLAGS+=" -DG5_PASSIVE" ;;
      *) exit 2 ;;
    esac
    srun --exclusive -N1 -n1 -c96 bash bench/gpu/shower/live_build.sh "$A"
  ) > "$A/services-$SLURM_JOB_ID-$kind.log" 2>&1 &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
exit "$rc"
