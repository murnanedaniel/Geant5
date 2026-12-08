#!/usr/bin/env bash
# Input of the WP3 chain measurements: stock Geant4 on the golden events, outputs kept.
#   chain_golden.sh <quarter 0-3> <result dir>
# One node per quarter of the golden file. Each node runs the production layout (16 x 8 threads) and every
# worker simulates the same 256 inputs of its quarter (256 q to 256 q + 255) with its own seed
# (3001 + 100 q + worker). bench/chain/merge_golden.sh then joins worker w of the four quarters into run w,
# so each of the 16 runs holds all 1,024 golden events once, as a production run would.
q="${1:?quarter}"; res="${2:?result dir}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
scr="$G5_SCRATCH/golden/q$q"
mkdir -p "$res" "$scr"
cd "$scr"
stamp "golden unit quarter $q, results in $res, scratch $scr, commit $G5_GIT_COMMIT"
bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_golden_q$q.json" --out-dir "$scr/g4" \
    --procs 16 --threads 8 --events-per-proc 256 --same-events --first-event $((256 * q)) \
    --seed $((3001 + 100 * q)) --keep-output --label "stock 16x8, golden quarter $q, outputs kept (chain input)"
stamp "golden unit quarter $q done"
