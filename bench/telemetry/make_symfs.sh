#!/usr/bin/env bash
# Copy the shared objects a run had mapped (stack/ddsim_golden.py --dump-maps) into a
# directory that perf can use as --symfs. Run it inside the image, where the paths exist:
#   stack/run_in_image.sh bench/telemetry/make_symfs.sh <maps.txt> <symfs dir> [extra .so ...]
set -uo pipefail
maps="${1:?maps file}"
dest="${2:?symfs dir}"
shift 2
mkdir -p "$dest"
n=0
for f in $(cat "$maps") "$@"; do
    if [ -f "$f" ] && [ ! -f "$dest$f" ]; then cp --parents -L "$f" "$dest/" 2>/dev/null && n=$((n + 1)); fi
done
echo "copied $n shared objects into $dest"
