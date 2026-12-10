#!/usr/bin/env bash
# WP8 (stages after Geant4) jobs, one task per node.  source <site env>; export G5_WP8_ROLE=<role script>
#   sbatch -A m4958 -C cpu -q debug -N 1 -t 00:30:00 --exclusive -J g5-wp8 bench/jobs/wp8_job.sh
set -uo pipefail
: "${G5_WORK:?source the site env first}"
repo="${G5_WP8_REPO:?export G5_WP8_REPO=<this checkout>}"
res="$G5_WORK/runs/$SLURM_JOB_ID"; mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
snap="$res/snapshot"; mkdir -p "$snap"; cp -r "$repo/bench" "$repo/stack" "$snap/"
srun --kill-on-bad-exit=0 -N "$SLURM_NNODES" --ntasks-per-node=1 -c 256 --cpu-bind=none --output="$res/role_%t.log" \
    bash "$snap/bench/jobs/${G5_WP8_ROLE:-wp8_profile_role.sh}" "$res"
