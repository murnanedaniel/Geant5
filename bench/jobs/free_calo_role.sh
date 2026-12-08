#!/usr/bin/env bash
# One node of the free-calorimeter kill test (issue 1). Usage: free_calo_role.sh <role> <result dir>
#   longrun    16 x 8 threads, 1,024 events per worker, calorimeters killed: the ledger row
#   repeat     the same long run with another seed, then one thread on an idle node
#   costmap    stepping profile with the calorimeters killed: what is left, by volume and particle
#   samples    1,024 golden events (16 x 8 x 64, disjoint), stock and killed, outputs kept for
#              digitisation and tracking, gate samples of both for the tracker comparison
#   longkeep   16 x 8 x 1,024 killed events with the outputs kept: input of the long tracking run
role="${1:?role}"
res="${2:?result dir}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/$role"
mkdir -p "$res" "$scr"
cd "$scr"
stamp "role $role, results in $res, scratch $scr, commit $G5_GIT_COMMIT"
gate="$G5_REPO_DIR/bench/gate"
keep_plugins() { mkdir -p "$res/plugin_$2" && for d in "$1"/*/; do cp "$d/bench.json" "$res/plugin_$2/$(basename "$d").json"; done; }

case "$role" in
longrun)
    bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_longrun_killcalo.json" --out-dir "$scr/longrun" \
        --procs 16 --threads 8 --events-per-proc 1024 --same-events --seed 3001 --kill-calo \
        --label "calorimeters killed, 16x8 long run"
    keep_plugins "$scr/longrun" longrun
    ;;
repeat)
    bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_longrun_killcalo_seed4001.json" --out-dir "$scr/rep" \
        --procs 16 --threads 8 --events-per-proc 1024 --same-events --seed 4001 --kill-calo \
        --label "calorimeters killed, 16x8 long run, second seed"
    keep_plugins "$scr/rep" repeat
    bench single-thread --input "$G5_INPUT" --result "$res/single_thread_killcalo.json" --out-dir "$scr/t1" \
        --events 32 --kill-calo --label "calorimeters killed, one thread"
    ;;
costmap)
    bench costmap --input "$G5_INPUT" --result "$res/costmap_killcalo.json" --out-dir "$scr/costmap" \
        --procs 16 --events-per-proc 16 --kill-calo
    keep_plugins "$scr/costmap" costmap
    ;;
samples)
    for mode in stock killcalo; do
        flag=""; [ "$mode" = killcalo ] && flag="--kill-calo"
        bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_samples_$mode.json" --out-dir "$scr/$mode" \
            --procs 16 --threads 8 --events-per-proc 64 --seed 1001 --keep-output $flag --label "$mode, 1024 events kept"
        keep_plugins "$scr/$mode" "samples_$mode"
        inimage python3 "$G5_REPO_DIR/bench/output_size.py" "$scr/$mode"/*/edm4hep.root --result "$res/output_size_$mode.json" | tail -5
        inimage python3 "$gate/equivalence.py" extract $(ls "$scr/$mode"/*/edm4hep.root | sort) -o "$res/gate_sample_$mode.json"
    done
    inimage python3 "$gate/equivalence.py" report --reference "$res/gate_sample_stock.json" \
        --candidate "$res/gate_sample_killcalo.json" --paired --json "$res/equivalence_stock_vs_killcalo.json" \
        --md "$res/equivalence_stock_vs_killcalo.md" --title "Stock against calorimeters killed, same events" | tail -3
    ;;
longkeep)
    bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_longkeep_killcalo.json" --out-dir "$scr/longkeep" \
        --procs 16 --threads 8 --events-per-proc 1024 --same-events --seed 5001 --kill-calo --keep-output \
        --label "calorimeters killed, 16x8 long run, outputs kept for tracking"
    keep_plugins "$scr/longkeep" longkeep
    ;;
esac
stamp "role $role done"
