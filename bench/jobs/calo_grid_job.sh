#!/usr/bin/env bash
# Staged gate grid: on each node a list of configurations (bench/jobs/calo_grid_node.sh), all on the same
# few reference runs. G5_GRID is one entry per node, "<threads per run>:<configuration>,<configuration>,...".
# A third field, "<threads>:<configurations>:<file>", gives that node its own run ids (one per line), for a
# full-size confirmation of a configuration that survived the first stage, spread over several nodes.
#   source bench/jobs/env_perlmutter.sh   (plus G5_SOURCES, G5_HEPEM_SRC, G5_REF_INPUT and the chain settings G5_CML_*)
#   G5_GRID_RUNS="1000 1002 1004 1006 1008 1010 1012 1014" \
#   G5_GRID="15:combined,hepem_nomsteps_wdt 10:hepem_e,hepem_g,hepem_nomsteps" \
#   salloc -A $G5_ACCOUNT -C cpu -q interactive -N 2 -t 03:00:00 --exclusive -J g5-calo-grid bash bench/jobs/calo_grid_job.sh
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}" "${G5_GRID:?}" "${G5_GRID_RUNS:?}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
res="${G5_RESULTS:-$G5_WORK/runs/calo_grid}/$SLURM_JOB_ID"
mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
echo "job $SLURM_JOB_ID on $SLURM_NODELIST, commit $G5_GIT_COMMIT, results $res, runs $G5_GRID_RUNS"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
i=0; pids=()
for entry in $G5_GRID; do
    IFS=: read -r threads list runsfile <<< "$entry"
    runs="$G5_GRID_RUNS"
    [ -n "${runsfile:-}" ] && runs="$(tr '\n' ' ' < "$runsfile")"
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap env G5_GRID_RUNS="$runs" \
        bash "$repo/bench/jobs/calo_grid_node.sh" "$res" "$threads" ${list//,/ } > "$res/node_$i.log" 2>&1 &
    pids+=($!); i=$((i + 1))
done
bad=0
for p in "${pids[@]}"; do wait "$p" || bad=$((bad + 1)); done
echo "grid done, $bad node steps incomplete"
[ "$bad" -eq 0 ]
