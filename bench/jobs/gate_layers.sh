#!/usr/bin/env bash
# Calorimeter layers (bench/em_layers.py) and HCal cells (bench/pileup_overlay.py) of some runs of a gate, for the candidate and the reference.
#   gate_layers.sh <result dir> <chain runs of the candidate> <output dir> <run id>...
# The candidate files have the readout window already. The reference is windowed here from G5_WINDOW_REF_G4, into G5_SCRATCH, all runs at once.
# Exit code 0 only if every run has all events on both sides, with the same event numbers.
res="${1:?result dir}"; cand="${2:?candidate}"; out="${3:?output dir}"; shift 3
: "${G5_WINDOW:?}" "${G5_WINDOW_BIN:?}" "${G5_WINDOW_REF_G4:?}" "${G5_SCRATCH:?}"; w="$G5_SCRATCH/ref_windowed"; mkdir -p "$res" "$out" "$w"
export G5_EXTRA_MOUNTS="${G5_EXTRA_MOUNTS:+$G5_EXTRA_MOUNTS:}$(dirname "$G5_WINDOW_REF_G4"):$out:$cand"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
pids=(); for r in "$@"; do
    inimage "$G5_WINDOW_BIN" "$G5_WINDOW_REF_G4/run_$r/edm4hep.root" "$w/$r.root" --window "$G5_WINDOW" --stats "$w/$r.json" > "$res/layers_$r.log" 2>&1 & pids+=($!)
done
bad=0; for p in "${pids[@]}"; do wait "$p" || bad=1; done; [ $bad = 0 ] || { stamp "the window of the reference failed"; exit 6; }
stamp "reference windowed, $# runs"
one() {
    for x in "ref:$w/$1.root" "cand:$cand/$(($1 - 1000))/edm4hep.root"; do
        inimage python3 "$G5_REPO_DIR/bench/em_layers.py" extract "${x#*:}" "$out/layers_$1_${x%%:*}.npz" || return 1
        inimage python3 "$G5_REPO_DIR/bench/pileup_overlay.py" extract "${x#*:}" "$out/cells_$1_${x%%:*}.npz" || return 1
    done
    inimage python3 -c 'import numpy as np, sys
a, b, c, d = (np.load(f) for f in sys.argv[2:]); n = int(sys.argv[1])
assert len(a["key"]) == len(b["key"]) == len(c["number"]) == len(d["number"]) == n, "events"
assert (a["key"] == b["key"]).all() and (c["number"] == d["number"]).all(), "pairs"
print("layers and cells of", n, "paired events, correlation of the calorimeter energy %.4f" % np.corrcoef(a["energy"].sum((1, 2)), b["energy"].sum((1, 2)))[0, 1])' \
        "${G5_REF_EVENTS:-1280}" "$out"/layers_$1_{ref,cand}.npz "$out"/cells_$1_{ref,cand}.npz || return 1
}
for r in "$@"; do
    one "$r" >> "$res/layers_$r.log" 2>&1 || { stamp "layers of run $r failed"; tail -5 "$res/layers_$r.log"; exit 6; }
    rm -f "$w/$r.root"; stamp "run $r: $(tail -1 "$res/layers_$r.log")"
done
