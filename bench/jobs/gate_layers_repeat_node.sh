#!/usr/bin/env bash
# One node: the calorimeter layers and HCal cells of gate runs whose Geant4 files are gone, from a repeat of Geant4 with the same seeds.
#   gate_layers_repeat_node.sh <kept batch dir> <variant of buildopt_variants.sh> <output dir> <run id>...
# The code, the build, the plugin, the threads per run and the environment have to be those of the gate (window_gate_node.sh). G5_REPO_DIR is the copy of the
# code that the gate used. Order: Geant4, the window, the layer files into <output dir>, and only then the checks, so that no check can cost the files.
# The checks (bench/gate/same_repeat.py) compare every run with what the gate kept. <output dir>/<run>.same exists only for runs that are the same events.
kept="${1:?kept batch}"; v="${2:?variant}"; res="${3:?output dir}"; shift 3; tool="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
: "${G5_REPO_DIR:?code of the gate}" "${G5_WINDOW:?}" "${G5_WINDOW_BIN:?}" "${G5_REF_INPUT:?}" "${G5_BUILD_CACHE:?}" "${G5_WINDOW_BUILD_KEY:?}" "${G5_REF_LAYERS:?directory with layers_<run>_ref.npz of the gate}"
code="$G5_REPO_DIR"; top="${G5_REPEAT_TMP:-/tmp/g5repeat_${SLURM_JOB_ID:-$$}}"; inst="${G5_INSTALL:-/tmp/g5install}"; mkdir -p "$res" "$top" "$inst"
for r in "$@"; do for f in "$res/$r.same" "$res/layers_${r}_cand.npz" "$res/cells_${r}_cand.npz"; do [ ! -e "$f" ] || { echo "$f exists"; exit 2; }; done; done
export G5_EXTRA_MOUNTS="${G5_EXTRA_MOUNTS:+$G5_EXTRA_MOUNTS:}$G5_SCRATCH:$res" G5_SCRATCH="$top"
source "$code/bench/jobs/node_setup.sh"; [ -z "${G5_REPEAT_G4DATA:-}" ] || export G5_G4DATA="$G5_REPEAT_G4DATA"
source "$code/bench/jobs/buildopt_variants.sh"; variant "$v" || exit 2
b="${V_BUILD_OF:-$v}"; ev="${G5_REF_EVENTS:-1280}"; thr="${G5_WINDOW_THREADS:-$((256 / $#))}"
for t in "$G5_BUILD_CACHE/$b-$G5_WINDOW_BUILD_KEY.tar" "$G5_BUILD_CACHE/$b-$G5_WINDOW_BUILD_KEY-mt.tar"; do tar -xf "$t" -C "$inst" || { stamp "cannot unpack $t"; exit 1; }; done
stamp "runs $*: Geant4 with $v, $thr threads each"
( export G5_G4_PREFIX="$inst/bo-$b-g4" G5_DD4HEP_PREFIX="$inst/bo-$b-dd4hepmt"
  [ -z "$V_PRELOAD_G4" ] || V_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:)${V_PRELOAD:+:$V_PRELOAD}"
  export G5_PRELOAD="$V_PRELOAD" G5_RUN_ENV="$V_RUN_ENV" G5_STEERING_ARGS="--late-limit $V_LATE --slab-walk $V_WALK --late-finish hit --electron-manager lean --zero-field on"
  [ "${V_EM:-none}" = none ] || G5_STEERING_ARGS+=" --em-settings $V_EM"
  bash "$code/bench/gate/reference_g4.sh" "$G5_REF_INPUT" "$top/g4" "$thr" "$ev" "$@" ) > "$res/g4_$1.log" 2>&1; rc=$?
stamp "Geant4 rc=$rc"; [ $rc = 0 ] || tail -3 "$res/g4_$1.log"
for r in "$@"; do mkdir -p "$res/runs/$r"; cp "$top/g4/run_$r/run.json" "$res/runs/$r/"; gzip -c "$top/g4/run_$r/ddsim.log" > "$res/runs/$r/ddsim.log.gz"; done
[ $rc = 0 ] || exit 1
pids=(); for r in "$@"; do inimage "$G5_WINDOW_BIN" "$top/g4/run_$r/edm4hep.root" "$top/$r.root" --window "$G5_WINDOW" --keep-rule --stats "$res/runs/$r/window.json" > "$res/window_$r.log" 2>&1 & pids+=($!); done
for p in "${pids[@]}"; do wait "$p" || { stamp "the window failed"; exit 1; }; done; stamp "windowed"
bad=0; pids=(); for r in "$@"; do   # all runs at once, 20 processes each
    inimage env G5_EXTRACT_PROCS=20 python3 "$code/bench/em_layers.py" extract "$top/$r.root" "$res/layers_${r}_cand.npz" > "$res/layers_$r.log" 2>&1 & pids+=($!)
    inimage env G5_EXTRACT_PROCS=20 python3 "$code/bench/pileup_overlay.py" extract "$top/$r.root" "$res/cells_${r}_cand.npz" > "$res/cells_$r.log" 2>&1 & pids+=($!)
done; for p in "${pids[@]}"; do wait "$p" || bad=1; done; stamp "layers and cells written, failures: $bad"
for r in "$@"; do "$G5_ANALYSIS_PYTHON" "$tool/bench/gate/same_repeat.py" "$kept/runs/$r" "$res/runs/$r" --layers "$res/layers_${r}_cand.npz" --cells "$res/cells_${r}_cand.npz" --code "$code" --json "$res/$r.check.json" --ref-layers "$G5_REF_LAYERS/layers_${r}_ref.npz" --summary "$kept/summaries_cand/run_$r.parquet" --events "$ev" > "$res/$r.check.txt" 2>&1 \
    && mv "$res/$r.check.txt" "$res/$r.same" || bad=1; tail -1 "$res/$r".{check.txt,same} 2>/dev/null | grep run; done
stamp "done, rc=$bad"; exit $bad
