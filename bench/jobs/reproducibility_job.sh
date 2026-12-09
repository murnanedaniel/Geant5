#!/usr/bin/env bash
# Issue #10: thread-layout reproducibility and throughput of the stock and the patched DD4hep.
# One role per node, run inside an allocation:
#
#   source bench/jobs/env_perlmutter.sh
#   export G5_PATCHED_DD4HEP=/path/to/install   # stack/build_dd4hep.sh output (patches applied)
#   salloc -A $G5_ACCOUNT -C cpu -q interactive -N 2 -t 02:00:00 -J g5-repro \
#       bash bench/jobs/reproducibility_job.sh
#
# G5_ROLES lists role:build pairs, one node each (default "layouts:patched longrun:patched").
# build is "stock" (the image's DD4hep) or "patched" (G5_PATCHED_DD4HEP).
# Results: $G5_WORK/runs/repro/<job id>/
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
res="${G5_RESULTS:-$G5_WORK/runs/repro/$SLURM_JOB_ID}"
mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
echo "job $SLURM_JOB_ID on $SLURM_NODELIST, commit $G5_GIT_COMMIT, results $res"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
i=0
for rb in ${G5_ROLES:-layouts:patched longrun:patched}; do
    role="${rb%%:*}"
    build="${rb##*:}"
    if [ "$build" = patched ]; then
        env_build=(env "G5_DD4HEP_PREFIX=${G5_PATCHED_DD4HEP:?set G5_PATCHED_DD4HEP}")
    else
        env_build=(env -u G5_DD4HEP_PREFIX)
    fi
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap "${env_build[@]}" \
        bash "$repo/bench/jobs/reproducibility_role.sh" "$role" "$build" "$res" > "$res/role_${role}_$build.log" 2>&1 &
    i=$((i + 1))
done
wait
echo "done"
