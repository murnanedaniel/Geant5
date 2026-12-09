#!/usr/bin/env bash
# One node of a generation measurement, from the host: node sampler, the pinned image, the
# packing driver, then the result file. The clock starts before the container starts and stops
# after it exits, so container start-up, staging of the process and the wait for the last run
# are all inside (ledger convention, docs/hill_climb.md).
#
#   gen_node.sh <label> <result json> <process tarball> <out dir> <slots> <cores per run>
#               <events per run> <first seed> <launch window s> [nevt_job] [shower_jobs] [max runs]
set -uo pipefail
label="${1:?label}"
result="${2:?result json}"
shift 2
tarball="$1"
out="$2"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
local="/tmp/g5gen_${USER}_${SLURM_JOB_ID:-nojob}_$$"
mkdir -p "$out" "$local" "$(dirname "$result")"
export G5_G4DATA="${G5_G4DATA:-$local}"   # generation needs no Geant4 data; the mount must exist
export G5_MOUNTS="$(dirname "$tarball"):$out:$local"
export G5_GIT_COMMIT="${G5_GIT_COMMIT:-$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')}"

# Every 5 s: time, the cpu line of /proc/stat, the summed RSS (kB) of this user's processes,
# the memory in use on the node (kB, MemTotal - MemAvailable, includes /tmp), and the size of
# the node-local work area (kB).
( while true; do
    rss=$(ps -u "$USER" -o rss= | awk '{s += $1} END {print s + 0}')
    used=$(awk '/^MemTotal/ {t = $2} /^MemAvailable/ {a = $2} END {print t - a}' /proc/meminfo)
    tmpkb=$(du -sk "$local" 2>/dev/null | cut -f1)
    echo "$(date +%s.%N) $(head -1 /proc/stat) RSS $rss USED $used TMP ${tmpkb:-0}"
    sleep 5
  done ) > "$out/node_samples.txt" &
sampler=$!

t0=$(date +%s.%N)
"$repo/stack/run_in_image.sh" bash "$repo/bench/generation/gen_pack.sh" "$1" "$local" "$2" "${@:3}" > "$out/pack.log" 2>&1
rc=$?
# The container runtime sometimes fails to start (job 62932659: "pasta failed with exit code 1", the network
# set-up). If no run directory was made, the start is tried once more; the time of the failed start stays in
# the measured window.
if [ "$rc" != 0 ] && ! ls -d "$out"/run_* > /dev/null 2>&1; then
    cp "$out/pack.log" "$out/pack.log.failed_start"; sleep 5
    "$repo/stack/run_in_image.sh" bash "$repo/bench/generation/gen_pack.sh" "$1" "$local" "$2" "${@:3}" > "$out/pack.log" 2>&1
    rc=$?
fi
t1=$(date +%s.%N)
kill "$sampler" 2>/dev/null; wait "$sampler" 2>/dev/null
rm -rf "$local"
echo "{\"t0\": $t0, \"t1\": $t1, \"rc\": $rc}" > "$out/node.json"
python3 "$here/gen_summary.py" --label "$label" --out-dir "$out" --result "$result" --tarball "$tarball" \
    --args "$*"
# Nonzero when the container failed or no run ended well, so that the job script records the step as failed.
python3 - "$result" "$rc" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
bad = sys.argv[2] != "0" or not d.get("runs_ok") or bool(d.get("runs_failed"))
sys.exit(1 if bad else 0)
PY
