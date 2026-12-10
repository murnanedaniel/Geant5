#!/usr/bin/env bash
# Physics gate test sample for a configuration of the calorimeter stepping study
# (docs/benchmarks/calo_steps.md): the stack of bench/jobs/calo_stack.sh on every node, Geant4 for the
# reference runs with the same generator files and seeds (bench/jobs/reference_g4_job.sh), then the chain
# and the summaries (bench/jobs/reference_chain_job.sh).
#   source bench/jobs/env_perlmutter.sh   (plus G5_SOURCES, G5_HEPEM_SRC and the chain settings G5_CML_*)
#   G5_REF_INPUT=<dir with <id>.hepmc> G5_REF_RUNS=<file of run ids> G5_REF_TAG=<sample name> \
#   G5_STEERING_ARGS="--hepem --woodcock ECalBarrelRegion --woodcock ECalEndcapRegion" \
#   salloc -A $G5_ACCOUNT -C cpu -q interactive -N 4 -t 04:00:00 --exclusive -J g5-calo-gate bash bench/jobs/calo_gate_job.sh
# G5_GATE_STOCK_BUILD=1 keeps the image Geant4 with the DD4hep of G5_DD4HEP_PREFIX (the reference build).
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}" "${G5_REF_INPUT:?}" "${G5_REF_RUNS:?}" "${G5_REF_TAG:?}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
res="$G5_WORK/runs/${G5_REF_TAG}_stack/$SLURM_JOB_ID"
mkdir -p "$res"
P=/tmp/g5install/wp4
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
pids=()
for n in "${nodes[@]}"; do
    srun -N1 -n1 -c 256 --cpu-bind=none -w "$n" --overlap bash "$repo/bench/jobs/calo_stack.sh" "$res" > "$res/stack_$n.log" 2>&1 &
    pids+=($!)
done
for p in "${pids[@]}"; do wait "$p" || { echo "stack build failed, see $res"; exit 1; }; done
t0=$(date +%s)
(
    if [ "${G5_GATE_STOCK_BUILD:-0}" != 1 ]; then export G5_G4_PREFIX="$P/geant4" G5_DD4HEP_PREFIX="$P/dd4hep"; fi
    export G5_PLUGIN_PATH="$P/benchplugin:$P/plugin:$P/g4hepem/lib"
    bash "$repo/bench/jobs/reference_g4_job.sh"
) || { echo "Geant4 stage incomplete"; exit 1; }
echo "Geant4 stage wall_s=$(( $(date +%s) - t0 ))"
t0=$(date +%s)
bash "$repo/bench/jobs/reference_chain_job.sh" || { echo "chain stage incomplete"; exit 1; }
echo "chain stage wall_s=$(( $(date +%s) - t0 ))"
