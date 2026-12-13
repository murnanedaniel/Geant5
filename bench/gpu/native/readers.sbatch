#!/bin/bash
#SBATCH -J g5-p3-readers
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -t 00:09:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/link-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
export G5_RETAIN_REASON=1 G5_STACK_TRACE=1
if [[ " $* " == *" stackindex"* ]]; then
  g++ -std=c++17 -O2 -DG5_STACK_INDEX "$PWD/bench/gpu/native/table_test.cpp" -o "$A/table-test-$SLURM_JOB_ID-stack"
  "$A/table-test-$SLURM_JOB_ID-stack"
fi
if [[ " $* " == *" flat"* ]]; then
  g++ -std=c++17 -O2 "$PWD/bench/gpu/native/table_test.cpp" -o "$A/table-test-$SLURM_JOB_ID"
  "$A/table-test-$SLURM_JOB_ID"
fi
pids=()
for kind in "$@"; do
  (
    export G5_LINK_LABEL=$kind G5_DEVICE_JOB=63109495-range_wide_service
    export G5_HOST_FLAGS="-DG5_GRAPH -DG5_INDEX -DG5_EMPTY -DG5_STREAM -DG5_FAST_HOST -DG5_STACK_TRACE"
    case "$kind" in
      stackindex|stackindexcheck|stackindexplus)
        G5_DEVICE_JOB=63112636
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS -DG5_STACK_INDEX -mno-fma -mno-fma4"
        if [[ $kind == stackindexcheck ]]; then G5_HOST_FLAGS+=" -DG5_STACK_INDEX_SHADOW"; fi
        if [[ $kind == stackindexplus ]]; then G5_HOST_FLAGS+=" -DG5_REUSE_STEP -DG5_SCORE_ONCE"; fi ;;
      gpumark|gpumarkcheck|linear)
        G5_DEVICE_JOB=63122368-marked
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS -DG5_CLOSED -DG5_BRANCH_TAGS"
        if [[ $kind == linear ]]; then G5_HOST_FLAGS+=" -DG5_LINEAR"; fi
        if [[ $kind == gpumarkcheck ]]; then G5_HOST_FLAGS+=" -DG5_CLOSED_SHADOW"; fi ;;
      forest|forestcheck)
        export G5_READER_BUILD=local
        G5_HOST_FLAGS+=" -mno-fma -mno-fma4"
        G5_DEVICE_JOB=63112636
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS -DG5_CLOSED -DG5_SHARED_SETUP"
        if [[ $kind == forestcheck ]]; then G5_HOST_FLAGS+=" -DG5_CLOSED_SHADOW"; fi ;;
      closed|closedshadow)
        G5_DEVICE_JOB=63112636
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS -DG5_CLOSED"
        if [[ $kind == closedshadow ]]; then G5_HOST_FLAGS+=" -DG5_CLOSED_SHADOW"; fi ;;
      midpoint)
        G5_DEVICE_JOB=63112636
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS -DG5_PACKET_SCORE" ;;
      coupled|addressed|hosts|photonlink)
        G5_DEVICE_JOB=63112636
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS"
        if [[ $kind == addressed ]]; then G5_HOST_FLAGS+=" -DG5_BIRTH_SLOTS"; fi
        if [[ $kind == hosts ]]; then G5_HOST_FLAGS+=" -DG5_HOST_TURNS -DG5_TURN_COUNT"; fi
        if [[ $kind == photonlink ]]; then
          G5_HOST_FLAGS+=" -DG5_HOST_TURNS -DG5_TURN_COUNT -DG5_ALL_TURNS -DG5_LONG_PROBE -DG5_PHOTON_LINK"
        fi
        export G5_COUPLED_READER=1 ;;
      receipts)
        G5_DEVICE_JOB=63112636
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS -DG5_SHARED_SETUP -DG5_RAW_RECEIPTS" ;;
      sharedsetup|delta_strict)
        G5_DEVICE_JOB=63112636
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS"
        if [[ $kind == sharedsetup ]]; then
          G5_HOST_FLAGS+=" -DG5_SHARED_SETUP"
        else
          G5_DEVICE_JOB=63118932-delta_async
          G5_HOST_FLAGS+=" -DG5_DELTA -DG5_SCORE_ONCE -mno-fma -mno-fma4"
          export G5_READER_BUILD=local
        fi ;;
      recover|stageout)
        G5_DEVICE_JOB=63112636
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS"
        if [[ $kind == recover ]]; then G5_HOST_FLAGS+=" -DG5_RECOVER"; else G5_HOST_FLAGS+=" -DG5_STAGEOUT"; fi ;;
      scoreonce|stored|localcode|linktime|merged)
        G5_DEVICE_JOB=63112636
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS"
        if [[ $kind == scoreonce || $kind == merged ]]; then G5_HOST_FLAGS+=" -DG5_SCORE_ONCE"; fi
        if [[ $kind == stored || $kind == merged ]]; then G5_HOST_FLAGS+=" -DG5_REUSE_STEP"; fi
        if [[ $kind == localcode || $kind == merged ]]; then export G5_READER_BUILD=local; fi
        if [[ $kind == linktime ]]; then export G5_READER_BUILD=lto; fi ;;
      relocate|relocateasync|combined|scheduled)
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS -DG5_RELOCATE"
        if [[ $kind != relocate ]]; then G5_DEVICE_JOB=63112636; fi
        if [[ $kind == combined || $kind == scheduled ]]; then
          G5_HOST_FLAGS+=" -DG5_INTERIOR -DG5_DENSE_IDS -DG5_FAST_LEAVES -DG5_REUSE_STEP -DG5_TOUCH_FAST -DG5_STACK_RECEIPT"
        fi
        if [[ $kind == scheduled ]]; then G5_DEVICE_JOB=63113288; fi ;;
      receipt|receiptasync|receipthot|receiptschedule)
        G5_HOST_FLAGS+=" -DG5_STACK_RECEIPT -DG5_STREAM_PLAY"
        if [[ $kind == receipthot || $kind == receiptschedule ]]; then
          G5_HOST_FLAGS+=" -DG5_INTERIOR -DG5_DENSE_IDS -DG5_FAST_LEAVES -DG5_PATHS -DG5_REUSE_STEP -DG5_TOUCH_FAST"
        fi
        if [[ $kind == receiptasync || $kind == receipthot ]]; then G5_DEVICE_JOB=63112636; fi
        if [[ $kind == receiptschedule ]]; then G5_DEVICE_JOB=63113288; fi ;;
      recycle|touch|replay|hot|hotasync|hotschedule)
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY"
        if [[ $kind != touch ]]; then G5_HOST_FLAGS+=" -DG5_REUSE_STEP"; fi
        if [[ $kind != recycle ]]; then G5_HOST_FLAGS+=" -DG5_TOUCH_FAST"; fi
        if [[ $kind == hot* ]]; then G5_HOST_FLAGS+=" -DG5_INTERIOR -DG5_DENSE_IDS -DG5_FAST_LEAVES -DG5_PATHS"; fi
        if [[ $kind == hotasync ]]; then G5_DEVICE_JOB=63112636; fi
        if [[ $kind == hotschedule ]]; then G5_DEVICE_JOB=63113288; fi ;;
      paths|pathsid|fastpath|pathasync)
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_PATHS"
        if [[ $kind != paths ]]; then G5_HOST_FLAGS+=" -DG5_DENSE_IDS -DG5_FAST_LEAVES"; fi
        if [[ $kind == fastpath || $kind == pathasync ]]; then G5_HOST_FLAGS+=" -DG5_INTERIOR"; fi
        if [[ $kind == pathasync ]]; then G5_DEVICE_JOB=63112636; fi ;;
      interior|interiorall|interiorasync)
        G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_INTERIOR"
        if [[ $kind != interior ]]; then G5_HOST_FLAGS+=" -DG5_DENSE_IDS -DG5_FAST_LEAVES"; fi
        if [[ $kind == interiorasync ]]; then G5_DEVICE_JOB=63112636; fi ;;
      ids|checkids|idsalone|idsasync)
        G5_HOST_FLAGS+=" -DG5_DENSE_IDS"
        if [[ $kind != idsalone ]]; then G5_HOST_FLAGS+=" -DG5_STREAM_PLAY -DG5_FAST_LEAVES"; fi
        if [[ $kind == checkids ]]; then G5_HOST_FLAGS+=" -DG5_ROOT_CHECK"; fi
        if [[ $kind == idsasync ]]; then G5_DEVICE_JOB=63112636; fi ;;
      flat) G5_HOST_FLAGS+=" -DG5_FAST_LEAVES" ;;
      flatstream|flatasync)
        G5_HOST_FLAGS+=" -DG5_FAST_LEAVES -DG5_STREAM_PLAY"
        if [[ $kind == flatasync ]]; then G5_DEVICE_JOB=63112636; fi ;;
      stream) G5_HOST_FLAGS+=" -DG5_STREAM_PLAY" ;;
      dual|dualstream)
        G5_DEVICE_JOB=63109495-dual
        G5_HOST_FLAGS+=" -DG5_DUAL"
        if [[ $kind == dualstream ]]; then G5_HOST_FLAGS+=" -DG5_STREAM_PLAY"; fi ;;
      auditstream)
        G5_DEVICE_JOB=63109475
        G5_HOST_FLAGS+=" -DG5_AUDIT -DG5_READBACK -DG5_TEAM -DG5_STREAM_PLAY" ;;
      *) exit 2 ;;
    esac
    srun --exclusive -N1 -n1 -c40 bash bench/gpu/shower/live_build.sh "$A"
    if [[ $kind == hosts || $kind == photonlink ]]; then
      local_dir=$A/link-$SLURM_JOB_ID-$kind
      g++ -std=c++17 -fPIC -shared -O2 bench/telemetry/count_engine.cpp -o "$local_dir/lib/count.so" -ldl
      (cd bench/gpu/native && sha256sum common_turns.hh primary_draws.cpp) > "$local_dir/source.sha256"
      if [[ $kind == photonlink ]]; then
        (cd bench/gpu/native && sha256sum photonlink.cpp ../shower/bridge.cpp receive.inc) > "$local_dir/link.sha256"
      fi
    fi
    cmp "$A/link-$G5_DEVICE_JOB/lib/libG5Transport.so" "$A/link-$SLURM_JOB_ID-$kind/lib/libG5Transport.so"
  ) > "$A/readers-$SLURM_JOB_ID-$kind.log" 2>&1 &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
exit "$rc"
