#!/usr/bin/env bash
# Exact speedups (WP2): build, gate and long-run measurement of candidate patches, one role
# per node (bench/jobs/exact_role.sh).
#
#   source bench/jobs/env_perlmutter.sh     # plus G5_SOURCES, the stack/fetch_sources.sh directory
#   G5_ROLES="stock dd4hep:dd4hep/a.patch geant4:geant4/b.patch" \
#   salloc -A $G5_ACCOUNT -C cpu -q interactive -N 4 -t 02:45:00 --exclusive -J g5-exact bash bench/jobs/exact_job.sh
#
# Results: $G5_RESULTS (default $G5_WORK/runs/exact/<job id>/)
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
res="${G5_RESULTS:-$G5_WORK/runs/exact}/$SLURM_JOB_ID"
mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
if ! srun -N1 -n1 env G5_G4DATA=/tmp "$repo/stack/run_in_image.sh" true > "$res/image_check.log" 2>&1; then
    echo "image check failed on the compute node:"; cat "$res/image_check.log"
    exit 2
fi
echo "job $SLURM_JOB_ID on $SLURM_NODELIST, commit $G5_GIT_COMMIT, results $res"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
i=0
export G5_GATE="${G5_GATE:-1}" G5_LONGRUN="${G5_LONGRUN:-1}" G5_GATE_FROM="${G5_GATE_FROM:-}" G5_MALLOC_LIB="${G5_MALLOC_LIB:-}" G5_MT_GATE="${G5_MT_GATE:-0}" G5_DD4HEP_BASE="${G5_DD4HEP_BASE:-all}"
# A role can carry its own settings in front of a '|': "G5_MT_GATE=1;G5_RES_SUFFIX=mt|dd4hep:dd4hep/x.patch".
for spec in ${G5_ROLES:?set G5_ROLES}; do
    opts=""; role="$spec"
    if [[ "$spec" == *"|"* ]]; then opts="${spec%%|*}"; role="${spec#*|}"; fi
    log="$res/role_$(echo "${opts:+${opts//[;=]/_}_}$role" | tr ':/' '__').log"
    # Long settings (paths) would make the file name longer than the file system allows.
    [ "${#log}" -gt 200 ] && log="$res/role_n${i}_$(echo "$role" | tr ':/' '__').log"
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap \
        env ${opts//;/ } bash "$repo/bench/jobs/$(case "$role" in memcheck) echo memcheck_role.sh ;; boltbuild) echo boltbuild_role.sh ;; build:*) echo buildopt_role.sh ;; *) echo exact_role.sh ;; esac)" "$role" "$res" > "$log" 2>&1 &
    i=$((i + 1))
done
wait
echo "done"
