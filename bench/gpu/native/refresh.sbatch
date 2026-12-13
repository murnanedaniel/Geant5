#!/bin/bash
#SBATCH -J g5-p3-refresh
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q regular
#SBATCH -N 1
#SBATCH -t 00:12:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-refresh-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
N=$PWD/bench/gpu/native
pids=()
for name in "$@"; do
  log=$A/p3-refresh-$SLURM_JOB_ID-$name.log
  case "$name" in
    readout|parallel|leased|host|range_wide_service|dual|sleeping)
      (
        export G5_SERVICE_SOURCE=$N/$name.cu G5_LINK_LABEL=$name
        export G5_HOST_FLAGS="-DG5_GRAPH -DG5_INDEX -DG5_EMPTY -DG5_STREAM"
        if [[ $name == readout ]]; then export G5_HOST_FLAGS="$G5_HOST_FLAGS -DG5_AUDIT -DG5_READBACK"; fi
        if [[ $name == range_wide_service || $name == sleeping ]]; then export G5_STACK_TRACE=1 G5_HOST_FLAGS="$G5_HOST_FLAGS -DG5_FAST_HOST -DG5_STACK_TRACE"; fi
        if [[ $name == dual ]]; then export G5_STACK_TRACE=1 G5_HOST_FLAGS="$G5_HOST_FLAGS -DG5_FAST_HOST -DG5_STACK_TRACE -DG5_DUAL"; fi
        if [[ $name == host ]]; then
          # The host-only change must use the same transport binary.
          export G5_HOST_FLAGS="$G5_HOST_FLAGS -DG5_FAST_HOST"
          export G5_DEVICE_JOB=${G5_PARENT_LINK:?parallel job}
        fi
        srun --exclusive -N1 -n1 -c40 bash bench/gpu/shower/live_build.sh "$A"
      ) > "$log" 2>&1 & ;;
    offset|lineage|pipeline|distinct|sweep|append|early_pipeline|early_lineage|early_distinct|phased_pipeline|phased_lineage|phased_distinct|continuous|raw|resident|dense|wire|range_wire|range_raw|range_resident|tile|branch|queries|consumer|strong|bundle|persist|lean|combined|lookup|overlap)
      G5_BUILD_LABEL=$name G5_CUDA_SOURCE=$N/$name.cu srun --exclusive -N1 -n1 -c32 bash bench/gpu/exact/build.sh "$A" > "$log" 2>&1 & ;;
    *) exit 2 ;;
  esac
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
for name in "$@"; do tail -6 "$A/p3-refresh-$SLURM_JOB_ID-$name.log"; done
exit "$rc"
