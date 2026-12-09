#!/usr/bin/env bash
# Geant4 for the physics gate reference: the run ids of a list, spread evenly over the nodes of the job.
#   source bench/jobs/env_perlmutter.sh   (G5_WORK, G5_SCRATCH, G5_DD4HEP_PREFIX with the seeding patch)
#   G5_REF_INPUT=<dir with <id>.hepmc> G5_REF_RUNS=<file, one run id per line> \
#   salloc -A $G5_ACCOUNT -C cpu -q interactive -N 4 -t 03:00:00 --exclusive -J g5-gate-g4 bash bench/jobs/reference_g4_job.sh
# G5_REF_THREADS (12) threads per run, G5_REF_EVENTS (1280) events per run.
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}" "${G5_REF_INPUT:?}" "${G5_REF_RUNS:?}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
res="$G5_WORK/runs/reference/$SLURM_JOB_ID"
out="$G5_SCRATCH/ref/g4"
mkdir -p "$res" "$out"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
runs=($(cat "$G5_REF_RUNS"))
echo "job $SLURM_JOB_ID on ${nodes[*]}, ${#runs[@]} runs, commit $G5_GIT_COMMIT, results $res, outputs $out"
n=${#nodes[@]}
for i in "${!nodes[@]}"; do
    mine=()
    for k in "${!runs[@]}"; do [ $((k % n)) -eq "$i" ] && mine+=("${runs[$k]}"); done
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap \
        bash "$repo/bench/gate/reference_g4.sh" "$G5_REF_INPUT" "$out" "${G5_REF_THREADS:-12}" "${G5_REF_EVENTS:-1280}" \
        "${mine[@]}" > "$res/node_$i.log" 2>&1 &
done
wait
d=$(ls "$out"/run_*/.done 2>/dev/null | wc -l)
echo "$d of ${#runs[@]} runs done"
