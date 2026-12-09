#!/usr/bin/env bash
# Telemetry of the golden unit (D1.1 groundwork), three nodes side by side:
#   callgraph  Geant4 and DD4hep with frame pointers, their bit-identity and speed checks,
#              call-graph profiles with and without the step context
#   counters   hardware counters and allocation counting on the image build
#   scaling    single particles without and with the step profiler, then hardware counters
#              of the production layout on a full node
# The golden-unit runs use the first 16 events, one thread unless stated, one run per CCX.
#
#   source bench/jobs/env_perlmutter.sh
#   export G5_WORK=/path/to/work      # results go to $G5_WORK/runs/telemetry/<job id>
#   salloc -A $G5_ACCOUNT -C cpu -q interactive -N 3 -t 01:30:00 --exclusive -J g5-telemetry \
#       bash bench/jobs/telemetry_job.sh
#
# Docs: docs/benchmarks/telemetry.md. bench/telemetry/assemble.py turns the results into
# telemetry.json.
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
res="$G5_WORK/runs/telemetry/$SLURM_JOB_ID"
mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
if ! srun -N1 -n1 env G5_G4DATA=/tmp "$repo/stack/run_in_image.sh" true > "$res/image_check.log" 2>&1; then
    echo "image check failed on the compute node:"; cat "$res/image_check.log"
    exit 2
fi
echo "job $SLURM_JOB_ID on $SLURM_NODELIST, commit $G5_GIT_COMMIT, results $res"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
i=0
declare -A pids
for role in ${G5_ROLES:-callgraph counters scaling}; do
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap \
        bash "$repo/bench/jobs/telemetry_role.sh" "$role" "$res" > "$res/role_$role.log" 2>&1 &
    pids[$role]=$!
    i=$((i + 1))
done
# Every role's exit status goes into the result directory, and the job fails if any role failed.
status=0
for role in "${!pids[@]}"; do
    wait "${pids[$role]}"
    rc=$?
    echo "$role rc=$rc" | tee -a "$res/roles.status"
    [ "$rc" = 0 ] || status=1
done
echo "done, status $status"
exit $status
