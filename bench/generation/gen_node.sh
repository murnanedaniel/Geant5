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
# One copy of the PDF set of the shower for all runs of the pack, from local storage and checked. Without it every run
# would let MadGraph download it into the container, and two downloads at once can leave a damaged set
# (docs/benchmarks/generation_profile.md).
# One process (fuse-overlayfs) serves all files of the container. It keeps about 22 open per channel job, and it closes files late when
# many short programs start at once: 24 runs of 16 cores reached 493,565 open files in job 62988746, at a limit of 600,000, and job 62971776
# ended with "Too many open files". Programs then no longer start, and MadGraph waits for ever. So the system files come from a copy on
# the node (below), the limit is raised to the highest value this shell may have, and one that is too low is refused.
ulimit -n "$(ulimit -Hn)"; need=$(( 128 * $3 * $4 ))   # a coarse check: 24 runs of 16 cores reached 34,162 with the copy
echo "open files: limit $(ulimit -n), wanted at least $need" | tee "$out/limits.txt"
[ "$(ulimit -n)" -ge "$need" ] || { echo "limit of open files too low for $3 runs of $4 cores" >&2; rm -rf "$local"; exit 2; }
source "$here/pdfset.env"
pdf="${G5_PDFSET_DIR:?directory with $G5_PDFSET_NAME.tar.gz, see bench/generation/fetch_pdfset.sh}/$G5_PDFSET_NAME.tar.gz"
cp "$pdf" "$local/pdfset.tar.gz" && echo "$G5_PDFSET_SHA256  $local/pdfset.tar.gz" | sha256sum -c --quiet - \
    || { echo "PDF set $pdf is missing or has another checksum" >&2; rm -rf "$local"; exit 2; }
export G5_G4DATA="${G5_G4DATA:-$local}"   # generation needs no Geant4 data; the mount must exist
export G5_MOUNTS="$(dirname "$tarball"):$out:$local"
export G5_GIT_COMMIT="${G5_GIT_COMMIT:-$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')}"

# Every 5 s: time, the cpu line of /proc/stat, the summed RSS (kB) of this user's processes,
# the open files of the container file system, the memory in use on the node (kB, MemTotal - MemAvailable, includes /tmp), and the size of
# the node-local work area (kB).
( while true; do
    rss=$(ps -u "$USER" -o rss= | awk '{s += $1} END {print s + 0}')
    used=$(awk '/^MemTotal/ {t = $2} /^MemAvailable/ {a = $2} END {print t - a}' /proc/meminfo)
    tmpkb=$(du -sk "$local" 2>/dev/null | cut -f1)
    fd=0; for p in $(pgrep -u "$USER" -x fuse-overlayfs); do n=$(ls "/proc/$p/fd" 2>/dev/null | wc -l); [ "$n" -gt "$fd" ] && fd=$n; done
    echo "$(date +%s.%N) $(head -1 /proc/stat) RSS $rss USED $used TMP ${tmpkb:-0} FDS $fd"
    sleep 5
  done ) > "$out/node_samples.txt" &
sampler=$!

t0=$(date +%s.%N)
sys="$local/sys"
"$repo/stack/run_in_image.sh" bash "$here/copy_sysfiles.sh" "$sys" > "$out/copy_sysfiles.log" 2>&1 \
    || { echo "copy of the system files failed, see $out/copy_sysfiles.log" >&2; kill "$sampler"; rm -rf "$local"; exit 2; }
export G5_RUN_ARGS="${G5_RUN_ARGS:-} -v $sys/bin:/usr/bin:ro -v $sys/lib:/usr/lib/x86_64-linux-gnu:ro -v $sys/locale:/usr/lib/locale:ro -v $sys/zoneinfo:/usr/share/zoneinfo:ro -v $sys/ld.so.cache:/etc/ld.so.cache:ro"
echo "system files copied in $(echo "$t0 $(date +%s.%N)" | awk '{printf "%.1f", $2 - $1}') s" >> "$out/limits.txt"
"$repo/stack/run_in_image.sh" bash "$repo/bench/generation/gen_pack.sh" "$1" "$local" "$2" "${@:3}" > "$out/pack.log" 2>&1
rc=$?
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
