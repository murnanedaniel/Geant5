#!/usr/bin/env bash
# The chain after Geant4 for the physics gate reference, the runs spread evenly over the nodes of the job.
#   source bench/jobs/env_perlmutter.sh   (and G5_CML_REPO, G5_CML_SETUP, G5_CML_MOUNTS of the chain benchmarks)
#   G5_REF_INPUT=<dir with <id>.hepmc> G5_REF_RUNS=<file, one run id per line> \
#   G5_ANALYSIS_PYTHON=<python with pyarrow and pandas> \
#   salloc -A $G5_ACCOUNT -C cpu -q debug -N 8 -t 00:30:00 --exclusive -J g5-gate-chain bash bench/jobs/reference_chain_job.sh
# The job succeeds only if every node step ends with code 0 and every requested run has a summary written by
# this job. Summaries go to a directory of the job and never mix with those of an earlier one.
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}" "${G5_REF_RUNS:?}" "${G5_REF_INPUT:?}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
tag="${G5_REF_TAG:-ref}"
res="${G5_REF_RES:-$G5_WORK/runs/${tag}_chain/$SLURM_JOB_ID}"   # G5_REF_RES and G5_REUSE=1 resume an earlier job
sums="$res/summaries"
mkdir -p "$res" "$sums"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
runs=($(cat "$G5_REF_RUNS"))
echo "job $SLURM_JOB_ID on ${nodes[*]}, ${#runs[@]} runs, commit $G5_GIT_COMMIT, results $res, summaries $sums"
n=${#nodes[@]}
start=$(date +%s)
pids=()
for i in "${!nodes[@]}"; do
    mine=()
    for k in "${!runs[@]}"; do [ $((k % n)) -eq "$i" ] && mine+=("${runs[$k]}"); done
    [ ${#mine[@]} -eq 0 ] && continue
    G5_REF_GROUP=$i srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap \
        bash "$repo/bench/gate/reference_chain.sh" "$G5_SCRATCH/$tag/g4" "$G5_SCRATCH/$tag/chain" "$res" "$sums" \
        "$G5_REF_INPUT" "${mine[@]}" > "$res/node_$i.log" 2>&1 &
    pids+=($!)
done
bad=0
for p in "${pids[@]}"; do wait "$p" || bad=$((bad + 1)); done
ok=0
for r in "${runs[@]}"; do
    f="$sums/run_$r.parquet"
    if [ -s "$f" ] && [ "$(stat -c %Y "$f")" -ge "$start" ]; then ok=$((ok + 1)); else echo "run $r has no summary from this job"; fi
done
echo "$ok of ${#runs[@]} requested summaries, $bad node steps failed"
[ "$ok" -eq "${#runs[@]}" ] && [ "$bad" -eq 0 ]
