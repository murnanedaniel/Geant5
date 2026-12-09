#!/usr/bin/env bash
# The chain after Geant4 on one node of the physics gate reference: tracking, Pandora, tables, then the
# per-event summary of every run (docs/benchmarks/physics_gate.md). Packed as in docs/benchmarks/chain.md:
# all runs of the node at once, everything on scratch, Pandora slices not merged.
#   reference_chain.sh <g4 dir> <chain dir> <result dir> <summary dir> <run id>...
# <g4 dir>/run_<id>/edm4hep.root is linked into <chain dir>/runs/<unit>/ with unit = id - G5_REF_UNIT_OFFSET (1000):
# the v23 digitisation config names its seeds for runs 0 to 999 only. A stage whose result file exists is
# skipped, so the script can be started again. The script stops at the first stage that fails.
g4="${1:?g4 dir}"; chain="${2:?chain dir}"; res="${3:?result dir}"; sums="${4:?summary dir}"
shift 4
mkdir -p "/tmp/g5_g4data_$USER" && touch "/tmp/g5_g4data_$USER/.complete"
source "$(dirname "${BASH_SOURCE[0]}")/../jobs/node_setup.sh"
here="$G5_REPO_DIR/bench/chain"
host="g${G5_REF_GROUP:-$(hostname)}"   # names the result files of this node; the group index makes a restart resume
d="$chain/runs"
n=$#
ev="${G5_REF_EVENTS:-1280}"
threads="${G5_REF_DIGI_THREADS:-12}"
off="${G5_REF_UNIT_OFFSET:-1000}"
us=(); for r in "$@"; do us+=($((r - off))); done
units="$(IFS=,; echo "${us[*]}")"
mkdir -p "$res" "$sums" "$d"
export PYTHONWARNINGS=ignore
stamp "reference chain on $(hostname) as $host: $n runs ($units), commit $G5_GIT_COMMIT"
for r in "$@"; do
    mkdir -p "$d/$((r - off))"
    ln -sfn "$g4/run_$r/edm4hep.root" "$d/$((r - off))/edm4hep.root"
done
stage() {  # stage <stage> [make_config options]
    local s="$1"; shift
    [ -f "$res/${s}_$host.json" ] && { stamp "stage $s: result exists, skipped"; return; }
    python3 "$here/make_config.py" "$s" --runs-dir "$d" --events-per-run "$ev" --runs "$n" \
        --out "$res/cfg_${s}_$host.yaml" "$@" > /dev/null
    stamp "stage $s: $n runs at once"
    python3 "$here/stage.py" "$s" --runs-dir "$d" --config "$res/cfg_${s}_$host.yaml" --units "$units" \
        --concurrency "$n" --events-per-unit "$ev" --work "$res/work_${s}_$host" --result "$res/${s}_$host.json" \
        --label "reference $s $host" | tail -1
    local rc=${PIPESTATUS[0]}
    stamp "stage $s rc=$rc"
    [ "$rc" -eq 0 ] || { mv "$res/${s}_$host.json" "$res/${s}_$host.failed.json"; exit "$rc"; }
}
stage digi --set threads="$threads"
stage pandora --set work_root="$G5_SCRATCH/ref/pwork/$host" --set merge_slices=false --set processes=8
stage tables
stamp "summaries"
for r in "$@"; do
    ${G5_ANALYSIS_PYTHON:-python3} "$G5_REPO_DIR/bench/gate/event_summary.py" "$d/$((r - off))" --run "$r" -o "$sums/run_$r.parquet" &
done
wait
stamp "reference chain done: $(ls "$sums"/run_*.parquet 2>/dev/null | wc -l) summaries in $sums"
