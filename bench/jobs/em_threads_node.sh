#!/usr/bin/env bash
# One node: do the plate regions and the drop limit act the same on worker threads (docs/benchmarks/em_settings.md)?
#   em_threads_node.sh <result dir> <run id> <events>
# The same events and seed with 1 and with 16 threads, on the gate build whose random numbers belong to the event. Equal fingerprints say that
# every worker does what the one-thread run does. split against ref: the plate regions alone change nothing with threads either.
# *_lean has the lean electron loop and the zero-field driver, the others the options of the 80-run gate.
res="${1:?result dir}"; r="${2:?run id}"; ev="${3:?events}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
source "$here/bench/jobs/node_setup.sh"; [ -z "${G5_SCREEN_G4DATA:-}" ] || export G5_G4DATA="$G5_SCREEN_G4DATA"
source "$here/bench/jobs/em_screen_arms.sh"; source "$here/bench/jobs/em_screen_build.sh" "$res/build"
gate="--late-limit 25.5 --slab-walk both"; lean="--electron-manager lean --zero-field on"; many="${G5_THREADS_MANY:-16}"
pids=()
run() {  # run <name> <threads> <em settings> <options>
    mkdir -p "$G5_SCRATCH/$1"
    G5_PRELOAD="$preload" inimage bash -c 'pre="$LD_PRELOAD"; d="$1"; shift; LD_PRELOAD="$pre" python3 "$@" > "$d/log.txt" 2>&1' x "$G5_SCRATCH/$1" "$here/stack/ddsim_golden.py" \
        --input "${G5_REF_INPUT:?}/$r.hepmc" --events "$ev" --threads "$2" --seed "$r" --output "$G5_SCRATCH/$1/edm4hep.root" --bench-json "$G5_SCRATCH/$1/bench.json" --em-settings "$3" $4 \
        && inimage python3 "$here/bench/gate/bitwise.py" fingerprint "$G5_SCRATCH/$1/edm4hep.root" -o "$res/$1.json" > "$res/$1.txt" 2>&1
    echo "$1 rc=$?"
}
for x in "ref_1 1 ref" "ref_n $many ref" "split_n $many split" "born2_1 1 born2" "born2_n $many born2"; do set -- $x; run $1 $2 "${arm[$3]}" "$gate" & pids+=($!); done
for x in "ref_n_lean $many ref" "born2_n_lean $many born2" "msc2_n_lean $many msc2"; do set -- $x; run $1 $2 "${arm[$3]}" "$gate $lean" & pids+=($!); done
for p in "${pids[@]}"; do wait "$p"; done
for x in ref_1 ref_n split_n born2_1 born2_n ref_n_lean born2_n_lean msc2_n_lean; do grep -E "G5_EM_|G4Exception :|G5_SLAB_WALK [gn].*tracks|G5_ELECTRON_MANAGER" "$G5_SCRATCH/$x/log.txt" > "$res/$x.log"; done
inimage python3 "$here/bench/em_threads.py" "$res" "$many" | tee "$res/verdict.txt"
