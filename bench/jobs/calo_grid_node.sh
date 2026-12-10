#!/usr/bin/env bash
# One node of a staged gate grid (docs/benchmarks/calo_steps.md): several configurations, each on the same
# few reference runs, Geant4 for all of them at once and then the chain and the summaries.
#   calo_grid_node.sh <result dir> <threads per run> <configuration>...
# A configuration is a name of bench/jobs/calo_configs.sh. "chain=<name>" skips Geant4 and takes the outputs
# of an earlier job in $G5_SCRATCH/wp4_<name>/g4. Runs: G5_GRID_RUNS (run ids, space separated; a node of
# a full-size confirmation gets its own share of the runs from bench/jobs/calo_grid_job.sh), generator
# files in G5_REF_INPUT. Outputs in $G5_SCRATCH/wp4g_<name>/, summaries in <result dir>/summaries_<name>/.
res="${1:?result dir}"; threads="${2:?threads}"; shift 2
here="$(dirname "${BASH_SOURCE[0]}")"
source "$here/node_setup.sh"
source "$here/calo_configs.sh"
: "${G5_GRID_RUNS:?}" "${G5_REF_INPUT:?}"
P=/tmp/g5install/wp4
bash "$here/calo_stack.sh" "$res/stack" || exit 1
ev="${G5_REF_EVENTS:-1280}"
names=(); g4dirs=(); pids=(); bad=0
for c in "$@"; do
    if [[ "$c" == chain=* ]]; then
        names+=("${c#chain=}"); g4dirs+=("$G5_SCRATCH/wp4_${c#chain=}/g4")
        continue
    fi
    names+=("$c"); g4dirs+=("$G5_SCRATCH/wp4g_$c/g4")
    ( calo_config "$c" || exit 2
      export G5_PLUGIN_PATH="$P/benchplugin:$P/plugin:$P/g4hepem/lib" G5_STEERING_ARGS="$CALO_STEERING"
      if [ "$CALO_BUILD" = combined ]; then export G5_G4_PREFIX="$P/geant4" G5_DD4HEP_PREFIX="$P/dd4hep"; fi
      bash "$G5_REPO_DIR/bench/gate/reference_g4.sh" "$G5_REF_INPUT" "$G5_SCRATCH/wp4g_$c/g4" "$threads" "$ev" $G5_GRID_RUNS
    ) > "$res/g4_${c}_$(hostname).log" 2>&1 &
    pids+=($!)
done
for p in "${pids[@]}"; do wait "$p" || bad=$((bad + 1)); done
[ "$bad" = 0 ] || { stamp "Geant4 failed for $bad configurations, no chain"; exit 1; }
# An output left by an earlier job has no marker if a later attempt at the same run failed.
for d in "${g4dirs[@]}"; do for r in $G5_GRID_RUNS; do
    [ -s "$d/run_$r/.done" ] || { stamp "no success marker for $d/run_$r"; exit 1; }
done; done
stamp "Geant4 stage done: $(grep -h "reference Geant4 done" "$res"/g4_*_"$(hostname)".log 2>/dev/null | wc -l) configurations reported"
pids=()
for i in "${!names[@]}"; do
    c="${names[$i]}"
    ( export G5_REF_GROUP="${c}_$(hostname)"   # a configuration can be spread over several nodes
      bash "$G5_REPO_DIR/bench/gate/reference_chain.sh" "${g4dirs[$i]}" "$G5_SCRATCH/wp4g_$c/chain" "$res/chain_$c" \
          "$res/summaries_$c" "$G5_REF_INPUT" $G5_GRID_RUNS ) > "$res/chain_${c}_$(hostname).log" 2>&1 &
    pids+=($!)
done
for p in "${pids[@]}"; do wait "$p" || bad=$((bad + 1)); done
for c in "${names[@]}"; do
    n=0   # only this node's runs: the nodes of a full-size confirmation share the summaries directory
    for r in $G5_GRID_RUNS; do [ -s "$res/summaries_$c/run_$r.parquet" ] && n=$((n + 1)); done
    stamp "configuration $c: $n summaries"
    [ "$n" -eq "$(echo $G5_GRID_RUNS | wc -w)" ] || bad=$((bad + 1))
done
exit "$bad"
