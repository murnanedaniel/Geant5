#!/usr/bin/env bash
# The chain after Geant4 on one node of the physics gate reference: tracking, Pandora, tables, then the
# per-event summary of every run (docs/benchmarks/physics_gate.md). Layout as in docs/benchmarks/chain.md:
# all runs of the node at once, everything on scratch, Pandora slices not merged.
#   reference_chain.sh <g4 dir> <chain dir> <result dir> <summary dir> <input dir> <run id>...
# <g4 dir>/run_<id>/edm4hep.root is linked into <chain dir>/runs/<unit>/ with unit = id - G5_REF_UNIT_OFFSET (1000):
# the v23 digitisation config names its seeds for runs 0 to 999 only. <input dir>/<id>.hepmc is the generator
# file, used to trace every event to its position in that file.
#
# By default every stage runs: a fresh production never skips work. With G5_REUSE=1 a stage is skipped if its
# record lists exactly the units of this call, all of them succeeded, and its key is unchanged. The key holds the
# Geant4 markers of the runs, size and time of each Geant4 output file, the commit of this repository, the commit
# and the tracked changes of the ColliderML repository, its setup script, the configuration file written for the
# stage, and the key of the stage before it. A stage that runs again therefore makes every later stage run
# again. The key does not see untracked files of the ColliderML repository (issue 40). Use
# G5_REUSE=1 only to resume the same production. The script stops at the first stage that fails. Every summary
# is written again and checked for the number of events. The exit code is 0 only if all of that holds.
#
# G5_WINDOW=<ns>: the readout window of decision 0010 (docs/benchmarks/readout_window.md). Every Geant4 output is
# passed through bench/window/readout_window (G5_WINDOW_BIN) into the chain directory, in place of the link, so
# that no later stage sees an item past the window. A gate needs the same value for both samples.
#
# G5_WINDOW_TRUTH=birth (default, the rule of decision 0010) or keep-rule (readout_window --keep-rule).
# G5_EVENT_ORDER=1: the events go into the chain in the order of their event numbers (readout_window --event-order;
# with G5_WINDOW unset, no item is cut). The tracking stage seeds an event by its position in the file, so with
# this option two attempts, or two samples, use the same random numbers for the same generator event whatever the
# order in which Geant4 stored the events.
# G5_REF_STAGES: the stages to run, default "digi pandora tables". "digi" is enough for the tracking and truth tables.
g4="${1:?g4 dir}"; chain="${2:?chain dir}"; res="${3:?result dir}"; sums="${4:?summary dir}"; input="${5:?input dir}"
shift 5
case "${G5_WINDOW_TRUTH:-birth}" in
    birth) truth=() ;;
    keep-rule) truth=(--keep-rule) ;;
    *) echo "G5_WINDOW_TRUTH is birth or keep-rule"; exit 2 ;;
esac
pass=(); [ -z "${G5_WINDOW:-}" ] || pass=(--window "$G5_WINDOW" "${truth[@]}")
case "${G5_EVENT_ORDER:-0}" in
    0) ;;
    1) pass+=(--event-order); [ -n "${G5_WINDOW:-}" ] || pass+=(--no-window) ;;
    *) echo "G5_EVENT_ORDER is 0 or 1"; exit 2 ;;
esac
stages="${G5_REF_STAGES:-digi pandora tables}"
case "$stages" in digi | "digi pandora tables") ;; *) echo "G5_REF_STAGES: 'digi' or 'digi pandora tables'"; exit 2 ;; esac
mkdir -p "/tmp/g5_g4data_$USER" && touch "/tmp/g5_g4data_$USER/.complete"
source "$(dirname "${BASH_SOURCE[0]}")/../jobs/node_setup.sh"
here="$G5_REPO_DIR/bench/chain"
host="g${G5_REF_GROUP:-$(hostname)}"   # names the result files of this node
d="$chain/runs"
n=$#
ev="${G5_REF_EVENTS:-1280}"
threads="${G5_REF_DIGI_THREADS:-12}"
off="${G5_REF_UNIT_OFFSET:-1000}"
us=(); for r in "$@"; do us+=($((r - off))); done
units="$(IFS=,; echo "${us[*]}")"
mkdir -p "$res" "$sums" "$d"
export PYTHONWARNINGS=ignore
stamp "reference chain on $(hostname) as $host: $n runs (units $units), commit $G5_GIT_COMMIT"
for r in "$@"; do
    [ -s "$g4/run_$r/edm4hep.root" ] || { stamp "no Geant4 output for run $r"; exit 3; }
    mkdir -p "$d/$((r - off))"
    [ ${#pass[@]} -gt 0 ] || ln -sfn "$g4/run_$r/edm4hep.root" "$d/$((r - off))/edm4hep.root"
done
if [ ${#pass[@]} -gt 0 ]; then
    : "${G5_WINDOW_BIN:?G5_WINDOW and G5_EVENT_ORDER need G5_WINDOW_BIN, the program built by bench/window/build.sh}"
    stamp "readout window program (${pass[*]}): $n runs at once"
    t0=$(date +%s.%N)
    pids=()
    for r in "$@"; do
        u="$d/$((r - off))"
        rm -f "$u/edm4hep.root" "$u/window.json"   # never write through a link of an earlier chain
        ( inimage "$G5_WINDOW_BIN" "$g4/run_$r/edm4hep.root" "$u/edm4hep.tmp.root" "${pass[@]}" --stats "$u/window.json" \
              > "$res/window_$r.log" 2>&1 && mv "$u/edm4hep.tmp.root" "$u/edm4hep.root" ) &
        pids+=($!)
    done
    for p in "${pids[@]}"; do wait "$p" || { stamp "readout window failed"; exit 3; }; done
    python3 - "$res/window_$host.json" "$ev" "$t0" $(for r in "$@"; do echo "$d/$((r - off))/window.json"; done) <<'PY' || { stamp "readout window: wrong event count"; exit 3; }
import json, sys, time
runs = [json.load(open(f)) for f in sys.argv[4:]]
json.dump({"wall_s": time.time() - float(sys.argv[3]), "runs": runs}, open(sys.argv[1], "w"), indent=1)
sys.exit(0 if all(r["events"] == int(sys.argv[2]) for r in runs) else 1)
PY
fi
up="$( { for r in "$@"; do
            cat "$g4/run_$r/.done" 2>/dev/null || echo "no marker for run $r"
            stat -L -c "%s %Y" "$g4/run_$r/edm4hep.root"
        done; echo "commit=$G5_GIT_COMMIT events=$ev threads=$threads offset=$off units=$units"
        [ "${G5_EVENT_ORDER:-0}" = 0 ] || echo "event order $(sha256sum < "$G5_WINDOW_BIN")"
        [ -z "${G5_WINDOW:-}" ] || echo "window=$G5_WINDOW truth=${G5_WINDOW_TRUTH:-birth} $(sha256sum < "$G5_WINDOW_BIN")"
        echo "cml=$(git -C "$G5_CML_REPO" rev-parse HEAD 2>/dev/null || echo unknown)"
        git -C "$G5_CML_REPO" status --porcelain 2>/dev/null | sha256sum
        git -C "$G5_CML_REPO" diff HEAD 2>/dev/null | sha256sum
        echo "setup=$G5_CML_SETUP"; sha256sum < "$G5_CML_SETUP"; } | sha256sum | cut -c1-32)"
same_units() {  # the record $1 is a complete success for exactly these units
    python3 - "$1" "$units" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except (OSError, ValueError):
    sys.exit(1)
want = sorted(int(u) for u in sys.argv[2].split(","))
per = d.get("per_unit") or []
have = sorted(int(u["unit"]) for u in per)
good = all(u.get("rc") == 0 and u.get("rc_container", 0) == 0 for u in per)
sys.exit(0 if have == want and good and d.get("units_ok") == len(want) else 1)
PY
}
stage() {  # stage <stage> [make_config options]
    local s="$1"; shift
    local rec="$res/${s}_$host.json"
    python3 "$here/make_config.py" "$s" --runs-dir "$d" --events-per-run "$ev" --runs "$n" \
        --out "$res/cfg_${s}_$host.yaml" "$@" > /dev/null || { stamp "stage $s: no configuration"; exit 4; }
    local key
    key="$(echo "$prev $up $(sha256sum < "$res/cfg_${s}_$host.yaml")" | sha256sum | cut -c1-32)"
    prev="$key"
    if [ "$reuse_ok" = 1 ] && [ -f "$rec" ] && same_units "$rec" && [ "$(cat "$rec.upstream" 2>/dev/null)" = "$key" ]; then
        stamp "stage $s: a record for exactly these units, this upstream and this configuration exists, skipped"; return
    fi
    reuse_ok=0   # this stage runs, so every later stage runs too
    rm -f "$rec" "$rec.upstream"
    stamp "stage $s: $n runs at once"
    python3 "$here/stage.py" "$s" --runs-dir "$d" --config "$res/cfg_${s}_$host.yaml" --units "$units" \
        --concurrency "$n" --events-per-unit "$ev" --work "$res/work_${s}_$host" --result "$rec" \
        --label "reference $s $host" | tail -1
    local rc=${PIPESTATUS[0]}
    stamp "stage $s rc=$rc"
    if [ "$rc" -ne 0 ] || ! same_units "$rec"; then
        [ -f "$rec" ] && mv "$rec" "$res/${s}_$host.failed.json"
        stamp "stage $s failed"
        exit 4
    fi
    echo "$key" > "$rec.upstream"
}
prev=start
reuse_ok="${G5_REUSE:-0}"
stage digi --set threads="$threads"
[ "$stages" = digi ] || stage pandora --set work_root="$G5_SCRATCH/ref/pwork/$host" --set merge_slices=false --set processes=8
[ "$stages" = digi ] || stage tables
stamp "summaries"
pids=(); ids=()
for r in "$@"; do
    rm -f "$sums/run_$r.parquet"
    ${G5_ANALYSIS_PYTHON:-python3} "$G5_REPO_DIR/bench/gate/event_summary.py" "$d/$((r - off))" --run "$r" \
        --hepmc "$input/$r.hepmc" --expect-events "$ev" -o "$sums/run_$r.parquet" &
    pids+=($!); ids+=("$r")
done
bad=0
for i in "${!pids[@]}"; do
    wait "${pids[$i]}" && [ -s "$sums/run_${ids[$i]}.parquet" ] || { stamp "summary of run ${ids[$i]} failed"; bad=$((bad + 1)); }
done
stamp "reference chain done: $((n - bad)) of $n summaries"
exit "$bad"
