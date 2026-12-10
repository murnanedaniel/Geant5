#!/usr/bin/env bash
# Function-level profile of the golden unit with Linux perf.
#
#   source bench/jobs/env_perlmutter.sh
#   bench/perf_profile.sh <result dir> [events] [threads]
#
# perf runs on the host and samples user-space cycles of the ddsim process in the
# container. The shared objects live inside the image, so the script copies the ones the
# process had mapped into a "symfs" directory and resolves symbols against that. The
# report is cut to the event loop with the time stamps the benchmark plugin writes.
# Results: <result dir>/perf_flat.txt and perf.json (bench/perf_classify.py).
set -uo pipefail
res="${1:?result dir}"
events="${2:-8}"
threads="${3:-2}"
source "$(dirname "${BASH_SOURCE[0]}")/jobs/node_setup.sh"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/${G5_PERF_DIR:-perf}"
mkdir -p "$res" "$scr"
cd "$scr"
core0="${G5_PERF_CORE:-100}"
cpus="$core0-$((core0 + threads - 1))"
stamp "perf record: $events events, $threads threads, cpus $cpus"
taskset -c "$cpus" perf record -e cycles:u -F "${G5_PERF_FREQ:-499}" -k CLOCK_MONOTONIC -o "$scr/perf.data" -- \
    "$G5_REPO_DIR/stack/run_in_image.sh" python3 "$G5_REPO_DIR/stack/ddsim_golden.py" \
    --input "$G5_INPUT" --output "$scr/out/edm4hep.root" --events "$events" --threads "$threads" --seed 1001 \
    --bench-json "$scr/bench.json" --dump-maps "$scr/maps.txt" > "$scr/run.log" 2>&1
tail -n 2 "$scr/run.log"
rm -f "$scr/out/edm4hep.root"
stamp "copy shared objects out of the image"
rm -rf "$scr/symfs" && mkdir -p "$scr/symfs"
inimage bash -c 'while read -r f; do [ -f "$f" ] && cp --parents -L "$f" "$1/" 2>/dev/null; done < "$0"; du -sh "$1"' \
    "$scr/maps.txt" "$scr/symfs"
[ -n "${G5_PLUGIN_PATH:-}" ] && mkdir -p "$scr/symfs$G5_PLUGIN_PATH" && cp "$G5_PLUGIN_PATH"/*.so "$scr/symfs$G5_PLUGIN_PATH/"
t0="$(python3 -c "import json;d=json.load(open('$scr/bench.json'));print('%.3f,%.3f'%(d['first_begin_monotonic_s'],d['last_end_monotonic_s']))")"
stamp "perf report for the event loop, time window $t0"
perf report -i "$scr/perf.data" --symfs "$scr/symfs" --time "$t0" --stdio --no-children --sort dso,symbol \
    -F overhead,dso,symbol --percent-limit 0.005 > "$res/perf_flat.txt" 2> "$res/perf_report.err"
python3 "$G5_REPO_DIR/bench/perf_classify.py" "$res/perf_flat.txt" --g4-source "${G5_G4_SOURCE:?set G5_G4_SOURCE to the Geant4 source tree}" \
    --result "$res/perf.json"
cp "$scr/bench.json" "$res/perf_run_plugin.json"
stamp "perf done"
