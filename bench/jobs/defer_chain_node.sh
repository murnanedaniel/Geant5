#!/usr/bin/env bash
# One node: does stopping late tracks change anything in the published tables, against the same tracks tracked last?
#   defer_chain_node.sh <result dir> <hepmc file> <events> [processes] [threads]
#
# Reference: --late-defer, which tracks every track past 25.5 ns after all others. Candidate: --late-limit, which stops
# it. The tracks before the limit get the same random numbers in both. On the DD4hep with a seed per event, without the slab walk.
# Both outputs go through the 25 ns readout window, every event is written once and in the order of its number, so that
# both arms give every event the same entry and the same seeds, and then through tracking, Pandora, tables and packaging
# (bench/jobs/order_chain.sh). Twice:
#   birth   the truth rule of decision 0010. The reference also holds particles recorded only for a late hit.
#   keep    readout_window --keep-rule, which removes these particles from both arms.
# G5_DEFER_TRUTH="birth" runs the first one only. bench/gate/bitwise.py compares the collections of the Geant4 files inside
# the window, bench/window/table_diff.py every published column of every event, with a reason for each difference.
# Everything but the summaries stays in /tmp of the node. G5_DEFER_KEEP=<dir> keeps a copy of the published tables.
set -uo pipefail
res="${1:?result dir}"; in="${2:?hepmc file}"; nev="${3:?events}"; procs="${4:-16}"; thr="${5:-16}"
[ -z "$(ls -A "$res" 2>/dev/null | grep -v "log$")" ] || { echo "$res already holds results: take a new directory"; exit 2; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${G5_WINDOW_BIN:?}" "${G5_BUILD_CACHE:?}" "${G5_DEFER_BUILD_KEY:?key of pgo-tls-name in G5_BUILD_CACHE}"
[ $((nev % procs)) = 0 ] || { echo "events is not a multiple of processes"; exit 2; }
export G5_SCRATCH=/tmp/g5defer; mkdir -p "$G5_SCRATCH" /tmp/g5install "$res"
source "$here/node_setup.sh"; source "$here/buildopt_variants.sh"
export G5_CML_MOUNTS="${G5_CML_MOUNTS:?}:/tmp"
w="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}"; mkdir "$w" || { echo "$w exists: a second run in the same job would read old files"; exit 2; }; per=$((nev / procs)); last=$((procs - 1))
v=pgo-tlsp-name-tbbmalloc-w25; variant "$v"; b="$V_BUILD_OF"
for t in "$G5_BUILD_CACHE/$b-$G5_DEFER_BUILD_KEY.tar" "$G5_BUILD_CACHE/$b-$G5_DEFER_BUILD_KEY-mt.tar"; do
    tar -xf "$t" -C /tmp/g5install || { stamp "cannot unpack $t"; exit 1; }
done
k="$(basename "$in")"; ln -sfn "$in" "$w/${k%%.*}.hepmc3"
for arm in defer limit; do
    stamp "Geant4, $arm: $procs x $thr, $nev events"
    ( export G5_G4_PREFIX="/tmp/g5install/bo-$b-g4" G5_DD4HEP_PREFIX="/tmp/g5install/bo-$b-dd4hepmt" G5_RUN_ENV="$V_RUN_ENV"
      export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$V_PRELOAD"
      more=(); [ "$arm" = limit ] || more=(--steering-arg=--late-defer)
      bench throughput --input "$w/${k%%.*}.hepmc3" --result "$res/pool_$arm.json" --out-dir "$w/g4_$arm" --procs "$procs" --threads "$thr" \
          --events-per-proc "$per" --seed "${G5_DEFER_SEED:-1001}" --keep-output --late-limit "$V_LATE" "${more[@]}" > "$res/pool_$arm.log" 2>&1 ) || { stamp "Geant4 failed: $arm"; exit 1; }
    grep -H "^G5_WINDOW \|^G5_DDSIM_DONE" "$w/g4_$arm"/*/log.txt | sed "s#$w/##" > "$res/counts_$arm.txt"
    [ "$(grep -c "G5_DDSIM_DONE rc=0 .* events=$per " "$res/counts_$arm.txt")" = "$procs" ] && [ "$(grep -c "limit_ns=25.5 .* stopped=[1-9]" "$res/counts_$arm.txt")" = "$procs" ] || { stamp "Geant4 failed: $arm"; exit 1; }
done
bad=0
for truth in ${G5_DEFER_TRUTH:-birth keep}; do
    opt=""; [ "$truth" = birth ] || opt=--keep-rule
    for arm in defer limit; do
        inimage bash -c 'ls "$0" | grep "^w0" | xargs -P 32 -I{} sh -c "mkdir -p $1/{} && $2 $0/{}/edm4hep.root $1/{}/edm4hep.root --window 25 $3 --stats $1/{}/window.json > /dev/null || { echo window failed {}; exit 1; }"' \
            "$w/g4_$arm" "$w/${arm}_$truth" "$G5_WINDOW_BIN" "$opt" || { stamp "window failed: $arm, $truth"; bad=1; }
    done
    r="$res/$truth"; mkdir -p "$r"
    stamp "Geant4 files inside the window, $truth"
    inimage bash -c 'for a in defer limit; do
            ls "$1/${a}_$2"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $0/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" || exit 3
            python3 $0/bitwise.py merge "$1/${a}_$2"/*/edm4hep.root.fp.json -o "$1/fp_${a}_$2.json" || exit 3
        done; python3 $0/bitwise.py compare "$1/fp_defer_$2.json" "$1/fp_limit_$2.json" --json "$3/geant4_window.json"' \
        "$G5_REPO_DIR/bench/gate" "$w" "$truth" "$r" > "$r/geant4_window.txt" 2>&1
    rc=$?; [ $rc = 0 ] || [ $rc = 1 ] || { stamp "Geant4 files: the comparison did not run (rc=$rc)"; bad=1; }  # 0 identical, 1 different
    tail -n 1 "$r/geant4_window.txt"
    # The particles differ by construction, so the comparison has to exist (the directory was empty) and to hold all events and all 37 collections; its verdict is read by hand.
    python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); sys.exit(not (d["events_compared"] == int(sys.argv[2]) and not d["events_only_in_reference"] and not d["events_only_in_candidate"] and d["collections_compared"] == 37))' \
        "$r/geant4_window.json" "$nev" || { stamp "Geant4 files: no complete comparison"; bad=1; }
    ( export G5_ORDER_CHAIN_EVENTS="$per" G5_ORDER_CHAIN_RUNS="$procs"; source "$here/order_chain.sh" "$w/defer_$truth" "$w/limit_$truth" "$r" ) > "$r/chain.log" 2>&1
    # The chain's own verdict is byte identity and fails by construction. A stage that failed leaves no table, and then table_diff.py ends with 2.
    # Only the two verdicts on content may fail: every input, stage and file has to be there.
    python3 -c 'import json, sys; f = json.load(open(sys.argv[1]))["failures"]; bad = [x for x in f if not (x.startswith("published tables byte-identical") or "differing items outside the allow list" in x)]; print("\n".join(bad)); sys.exit(bool(bad))' \
        "$r/order_chain/verdict.json" || { stamp "chain $truth: a stage failed or a file is missing"; bad=1; }
    stamp "chain $truth: $(grep -h "verdict" "$r/chain.log" | tail -1)"
    c="$w/order_chain_defer_${truth}_limit_$truth"
    inimage python3 "$G5_REPO_DIR/bench/window/table_diff.py" "$c/ref/parquet" "$c/cand/parquet" --events "$nev" --tables 10 --workers 64 --json "$r/table_diff.json" > "$r/table_diff.txt" 2>&1
    rc=$?; [ -z "${G5_DEFER_KEEP:-}" ] || { mkdir -p "$G5_DEFER_KEEP/$truth/defer" "$G5_DEFER_KEEP/$truth/limit"
        cp -r "$c/ref/parquet" "$G5_DEFER_KEEP/$truth/defer/"; cp -r "$c/cand/parquet" "$G5_DEFER_KEEP/$truth/limit/"; }
    stamp "published tables $truth: rc=$rc $(tail -1 "$r/table_diff.txt")"; [ $rc = 0 ] || bad=1
done
stamp "node done"; exit $bad
