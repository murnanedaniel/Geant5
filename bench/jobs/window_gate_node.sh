#!/usr/bin/env bash
# One node of the gate for the readout window (decision 0010, docs/benchmarks/readout_window.md).
#   window_gate_node.sh <result dir> <variant of buildopt_variants.sh> <run id>...
# 1. Geant4 for the runs with the variant, on its DD4hep with the per-event seeding patch, so that every event has
#    the random stream and the primary vertex of the same event of the reference. The build comes from G5_BUILD_CACHE.
# 2. The window (G5_WINDOW, G5_WINDOW_BIN) and the chain after Geant4 for the candidate and for the reference, whose
#    Geant4 output is taken from G5_WINDOW_REF_G4.
# 3. bench/gate/options_active.py: the options of the variant were active in every run. If this or the limit check fails, the batch is marked
#    (options_not_confirmed, limit_check_failed), the script goes on and ends with code 7. A failed check must not cost the Geant4 files before the later steps ran.
# Outputs: $G5_SCRATCH/window_gate/{cand_g4,cand_chain,ref_chain}; summaries in <result dir>/summaries_{cand,ref}.
res="${1:?result dir}"; v="${2:?variant}"; shift 2
here="$(dirname "${BASH_SOURCE[0]}")"
source "$here/node_setup.sh"
source "$here/buildopt_variants.sh"
export G5_GIT_COMMIT="$(git -C "$G5_REPO_DIR" rev-parse HEAD)$(git -C "$G5_REPO_DIR" status --porcelain | head -1 | sed 's/.*/-dirty/')"
: "${G5_WINDOW:?}" "${G5_WINDOW_BIN:?}" "${G5_WINDOW_REF_G4:?}" "${G5_REF_INPUT:?}" "${G5_BUILD_CACHE:?}"
variant "$v" || exit 2
b="${V_BUILD_OF:-$v}"; key="${G5_WINDOW_BUILD_KEY:?key of the build in G5_BUILD_CACHE}"
out="$G5_SCRATCH/window_gate"; ev="${G5_REF_EVENTS:-1280}"; h="$(hostname)"
mkdir -p "$res" "$out" /tmp/g5install
for t in "$G5_BUILD_CACHE/$b-$key.tar" "$G5_BUILD_CACHE/$b-$key-mt.tar"; do
    tar -xf "$t" -C /tmp/g5install || { stamp "cannot unpack $t"; exit 1; }
done
stamp "runs $*: Geant4 with $v"
( export G5_G4_PREFIX="/tmp/g5install/bo-$b-g4" G5_DD4HEP_PREFIX="/tmp/g5install/bo-$b-dd4hepmt"
  [ -z "$V_PRELOAD_G4" ] || V_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:)${V_PRELOAD:+:$V_PRELOAD}"
  export G5_PRELOAD="$V_PRELOAD" G5_RUN_ENV="$V_RUN_ENV" G5_STEERING_ARGS="${V_LATE:+--late-limit $V_LATE}${V_WALK:+ --slab-walk $V_WALK}${V_NULL:+ --null-field $V_NULL}${V_UNIFORM:+ --uniform-field $V_UNIFORM}${V_DROP:+ --em-settings emin=$V_DROP,born=1}${V_OFFICIAL:+ --late-finish hit --electron-manager lean --zero-field on}"
  [ "${V_EM:-none}" = none ] || G5_STEERING_ARGS+=" --em-settings $V_EM"
  bash "$G5_REPO_DIR/bench/gate/reference_g4.sh" "$G5_REF_INPUT" "$out/cand_g4" "${G5_WINDOW_THREADS:-$((256 / $#))}" "$ev" "$@"
) > "$res/g4_$h.log" 2>&1 || { stamp "Geant4 failed"; tail -5 "$res/g4_$h.log"; exit 1; }
# With G5_WINDOW_REF_SUMMARIES and G5_WINDOW_REF_CHAIN, the windowed reference of an earlier gate is used again. It must have
# the same window and truth rule.
arms="cand ref" refsums="$res/summaries_ref" refchain="$out/ref_chain"
if [ -n "${G5_WINDOW_REF_SUMMARIES:-}" ]; then
    arms=cand refsums="$G5_WINDOW_REF_SUMMARIES" refchain="${G5_WINDOW_REF_CHAIN:?chain directory of the reused reference}"
    for r in "$@"; do [ -s "$refsums/run_$r.parquet" ] || { stamp "no reference summary of run $r"; exit 1; }; done
    # The summaries must be those of the tables that limit_check.py reads: by their hashes, or made again if they have none.
    "$G5_ANALYSIS_PYTHON" "$G5_REPO_DIR/bench/gate/check_outputs.py" --runs "$@" --events "$ev" --recompute \
        --arm "ref:$G5_WINDOW_REF_G4:$refchain/runs:$refsums" > "$res/check_reused_ref_$h-$1.txt" 2>&1 \
        || { stamp "the reused reference is not consistent"; tail -5 "$res/check_reused_ref_$h-$1.txt"; exit 1; }
    stamp "reference summaries reused from $refsums"
fi
for arm in $arms; do
    g4="$out/cand_g4"; [ "$arm" = cand ] || g4="$G5_WINDOW_REF_G4"
    stamp "window and chain: $arm"
    G5_REF_GROUP="${arm}_$h" bash "$G5_REPO_DIR/bench/gate/reference_chain.sh" "$g4" "$out/${arm}_chain" "$res/chain_$arm" \
        "$res/summaries_$arm" "$G5_REF_INPUT" "$@" > "$res/chain_${arm}_$h.log" 2>&1 || { stamp "chain $arm failed"; tail -5 "$res/chain_${arm}_$h.log"; exit 1; }
done
python3 "$G5_REPO_DIR/bench/window/limit_check.py" --limit "${V_LATE:-0}" --window "$G5_WINDOW" --truth "${G5_WINDOW_TRUTH:-birth}" --cand-g4 "$out/cand_g4" --ref-g4 "$G5_WINDOW_REF_G4" \
    --cand-chain "$out/cand_chain/runs" --ref-chain "$refchain/runs" --runs "$@" > "$res/limit_check_$h-$1.txt" \
    || { stamp "limit check failed, the batch is marked and the next steps still run"; cat "$res/limit_check_$h-$1.txt"; date > "$res/limit_check_failed"; }
# A candidate whose options never reached Geant4 is stock and would pass: look in its logs, files and summaries.
G5_G4DATA="${G5_G4DATA:-/tmp}" G5_MOUNTS="$G5_MOUNTS:$(dirname "$G5_WINDOW_REF_G4"):$refsums" inimage python3 "$G5_REPO_DIR/bench/gate/options_active.py" \
    --g4 "$out/cand_g4" --ref-g4 "$G5_WINDOW_REF_G4" --runs "$@" --walk "${V_WALK:-none}" ${V_NULL:+--null-field "$V_NULL"} ${V_UNIFORM:+--uniform-field} ${V_DROP:+--dropped-below "$V_DROP"} ${V_EM:+--drop-settings "$V_EM"} ${V_OFFICIAL:+--official} --run-events "${G5_REF_EVENTS:-1280}" --threads "${G5_WINDOW_THREADS:-$((256 / $#))}" --limit "${V_LATE:?}" \
    --ref-summaries "$refsums" --test-summaries "$res/summaries_cand" --json "$res/options_active_$h-$1.json" \
    > "$res/options_active_$h-$1.txt" 2>&1 || { stamp "options of the candidate not confirmed, the batch is marked and the next steps still run"; tail -5 "$res/options_active_$h-$1.txt"; date > "$res/options_not_confirmed"; }
if [ -e "$res/options_not_confirmed" ] || [ -e "$res/limit_check_failed" ]; then stamp "done, but a check on the options failed: $*"; exit 7; fi
stamp "done: $*"
