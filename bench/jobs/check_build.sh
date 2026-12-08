#!/usr/bin/env bash
# Bit-identity check of a build against a reference fingerprint.
#   bench/jobs/check_build.sh <tag> <result dir> [reference fingerprint]
# Runs the first 16 golden events with ONE thread and seed 1001 on whatever build the
# environment selects (G5_G4_PREFIX, G5_DD4HEP_PREFIX), writes fingerprint_<tag>.json, and
# compares it with the reference if one is given. One thread on purpose: the stock
# multithreaded run is not bit-reproducible, so it cannot carry this check.
tag="${1:?tag}"
res="${2:?result dir}"
ref="${3:-}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/check_$tag"
mkdir -p "$res" "$scr"
cd "$scr"
core="${G5_CHECK_CORE:-120}"
taskset -c "$core" "$G5_REPO_DIR/stack/run_in_image.sh" python3 "$G5_REPO_DIR/stack/ddsim_golden.py" \
    --input "$G5_INPUT" --output "$scr/edm4hep.root" --events 16 --threads 1 --seed 1001 \
    --bench-json "$scr/bench.json" > "$scr/run.log" 2>&1
grep -E "G5_DDSIM_DONE|G5_LIBS" "$scr/run.log" | tee "$res/libs_$tag.txt"
inimage python3 "$G5_REPO_DIR/bench/gate/bitwise.py" fingerprint "$scr/edm4hep.root" -o "$res/fingerprint_$tag.json"
cp "$scr/bench.json" "$res/plugin_check_$tag.json"
rm -f "$scr/edm4hep.root"
if [ -n "$ref" ]; then
    inimage python3 "$G5_REPO_DIR/bench/gate/bitwise.py" compare "$ref" "$res/fingerprint_$tag.json" \
        --json "$res/bitwise_reference_vs_$tag.json" | tail -1
fi
