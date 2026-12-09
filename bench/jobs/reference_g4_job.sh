#!/usr/bin/env bash
# Geant4 for the physics gate reference: the run ids of a list, spread evenly over the nodes of the job.
#   source bench/jobs/env_perlmutter.sh   (G5_WORK, G5_SCRATCH, G5_DD4HEP_PREFIX with the seeding patch)
#   G5_REF_INPUT=<dir with <id>.hepmc> G5_REF_RUNS=<file, one run id per line> \
#   salloc -A $G5_ACCOUNT -C cpu -q interactive -N 4 -t 03:00:00 --exclusive -J g5-gate-g4 bash bench/jobs/reference_g4_job.sh
# G5_REF_THREADS (12) threads per run, G5_REF_EVENTS (1280) events per run, G5_REF_TAG (ref) names the sample.
# The job succeeds only if every node step ends with code 0 and every requested run has a record made in this
# commit with code 0 and the requested number of events, counted in the output file.
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}" "${G5_REF_INPUT:?}" "${G5_REF_RUNS:?}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
tag="${G5_REF_TAG:-ref}"
res="$G5_WORK/runs/${tag}_g4/$SLURM_JOB_ID"
out="$G5_SCRATCH/$tag/g4"
ev="${G5_REF_EVENTS:-1280}"
mkdir -p "$res" "$out"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
runs=($(cat "$G5_REF_RUNS"))
echo "job $SLURM_JOB_ID on ${nodes[*]}, ${#runs[@]} runs, commit $G5_GIT_COMMIT, results $res, outputs $out"
n=${#nodes[@]}
pids=()
for i in "${!nodes[@]}"; do
    mine=()
    for k in "${!runs[@]}"; do [ $((k % n)) -eq "$i" ] && mine+=("${runs[$k]}"); done
    [ ${#mine[@]} -eq 0 ] && continue
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap \
        bash "$repo/bench/gate/reference_g4.sh" "$G5_REF_INPUT" "$out" "${G5_REF_THREADS:-12}" "$ev" \
        "${mine[@]}" > "$res/node_$i.log" 2>&1 &
    pids+=($!)
done
bad=0
for p in "${pids[@]}"; do wait "$p" || bad=$((bad + 1)); done
ok=0
for r in "${runs[@]}"; do
    j="$out/run_$r/run.json"
    if [ -f "$out/run_$r/.done" ] && grep -q "\"rc\": 0," "$j" 2>/dev/null && grep -q "\"events_in_file\": \"$ev\"" "$j" \
        && grep -q "\"commit\": \"$G5_GIT_COMMIT\"" "$j"; then ok=$((ok + 1)); else echo "run $r is not done"; fi
done
echo "$ok of ${#runs[@]} requested runs done, $bad node steps failed"
[ "$ok" -eq "${#runs[@]}" ] && [ "$bad" -eq 0 ]
