#!/usr/bin/env bash
# The tracking and truth quantities of a window gate again from stored Geant4 output, with another truth rule.
#   window_truth_node.sh <result dir> <cand g4 dir> <ref g4 dir> <events per run> <run id>...
# The window and the digitisation stage run for both samples at once in node-local /tmp (memory), and only the
# summaries, the counters (window.json) and the results of the checks are kept. Pandora does not run: the cells and
# the particle-flow objects do not depend on the truth rule. At most 5 runs per node: 10 ran out of memory. Environment as bench/jobs/window_gate_node.sh.
# G5_OBSERVE_EVENTS=<n>: also run stock Geant4 with --late-observe on the first n events of the first run id.
res="${1:?result dir}"; g4c="${2:?cand g4}"; g4r="${3:?ref g4}"; ev="${4:?events}"; shift 4
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_WINDOW:?}" "${G5_WINDOW_BIN:?}" "${G5_REF_INPUT:?}"
t=/tmp/g5window; h="$(hostname)"; mkdir -p "$res" "$t"; n=0
export G5_REF_STAGES=digi G5_REF_EVENTS="$ev" G5_CML_MOUNTS="$G5_CML_MOUNTS:$t" G5_WINDOW_TRUTH="${G5_WINDOW_TRUTH:-birth}"
if [ -n "${G5_OBSERVE_EVENTS:-}" ]; then
    inimage python3 "$G5_REPO_DIR/stack/ddsim_golden.py" --input "$G5_REF_INPUT/$1.hepmc" --output "$t/observe/edm4hep.root" --seed "$1" \
        --events "$G5_OBSERVE_EVENTS" --threads "${G5_OBSERVE_THREADS:-64}" --late-observe 25.5 > "$res/observe_$h.log" 2>&1 &
fi
pids=()
for arm in cand ref; do
    g4="$g4c"; [ "$arm" = cand ] || g4="$g4r"
    G5_REF_GROUP="${arm}_$h" bash "$G5_REPO_DIR/bench/gate/reference_chain.sh" "$g4" "$t/$arm" "$res/chain_$arm" "$res/summaries_$arm" \
        "$G5_REF_INPUT" "$@" > "$res/chain_${arm}_$h.log" 2>&1 & pids+=($!)
done
for p in "${pids[@]}"; do wait "$p" || n=$((n + 1)); done
for arm in cand ref; do mkdir -p "$res/window_$arm"; for r in "$@"; do cp "$t/$arm/runs/$((r - 1000))/window.json" "$res/window_$arm/run_$r.json"; done; done
[ "$n" = 0 ] || { stamp "a chain failed"; tail -n 3 "$res"/chain_{cand,ref}_"$h".log; exit 1; }
${G5_ANALYSIS_PYTHON:-python3} "$G5_REPO_DIR/bench/gate/check_outputs.py" --runs "$@" --events "$ev" --tables tracker_simhits tracker_hits tracks truth_tracks particles \
    --arm "ref:$g4r:$t/ref/runs:$res/summaries_ref" --arm "cand:$g4c:$t/cand/runs:$res/summaries_cand" > "$res/output_check_$h.txt" 2>&1 || n=1
python3 "$G5_REPO_DIR/bench/window/limit_check.py" --limit "${G5_WINDOW_LIMIT:-25.5}" --window "$G5_WINDOW" --truth "$G5_WINDOW_TRUTH" --cand-g4 "$g4c" --ref-g4 "$g4r" \
    --cand-chain "$t/cand/runs" --ref-chain "$t/ref/runs" --runs "$@" > "$res/limit_check_$h.txt" 2>&1 || n=1
tail -qn 1 "$res/output_check_$h.txt" "$res/limit_check_$h.txt"; df -h /tmp | tail -n 1
wait
stamp "done: $*, problems $n"; exit "$n"
