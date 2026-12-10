#!/usr/bin/env bash
# WP8: Pandora with 2 and with 3 processes per run, 64 runs at once (128 and 192 processes on 128 cores). One node.
# 384 events per run, so that the outputs fit in the node's /tmp. Inputs from an earlier chain on scratch, in the page cache
# or not as the chain leaves them (dropped before each arm). Order 2, 3, 2. Then the events of both layouts are compared.
#   pandora_processes_role.sh <result dir>     G5_RUNS, G5_EVENTS, G5_TMP, G5_PAN_ARMS: for a small test
res="${1:?result dir}"
export G5_NO_G4DATA=1
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_CML_NEW:?}" "${G5_SOURCE_RUNS:?}" "${G5_EVENT_IO:?}"
export G5_CML_REPO="$G5_CML_NEW" PYTHONWARNINGS=ignore
here="$G5_REPO_DIR/bench/chain"; mkdir -p "$res"; failed=0
runs="${G5_RUNS:-64}"; events="${G5_EVENTS:-384}"; T="$(mktemp -d "${G5_TMP:-/tmp}/g5_pan.XXXXXX")"; trap 'rm -rf "$T"' EXIT
cp -r "$G5_EVENT_IO" "$T/io"
pan() {  # pan <name> <processes per run>
    local a="$1" d="$T/$1/runs" i rc; stamp "arm $a, $2 processes per run"
    for i in $(seq 0 $((runs - 1))); do mkdir -p "$d/$i"
        for f in edm4hep.root acts_tracks.root; do ln -s "$(readlink -f "$G5_SOURCE_RUNS/$i/$f")" "$d/$i/$f"; done; done
    python3 "$here/make_config.py" pandora --runs-dir "$d" --events-per-run "$events" --out "$res/cfg_$a.yaml" --set "events=$events" \
        --set "processes=$2" --set merge_slices=false --set "work_root=$T/$a/work" --set input_name=edm4hep.root \
        --set event_tracks=true --set "event_io_dir=$T/io" > /dev/null || failed=1
    python3 "$here/page_cache.py" drop "$d" | tee -a "$res/page_cache.txt"
    python3 "$here/stage.py" pandora --runs-dir "$d" --config "$res/cfg_$a.yaml" --units "0-$((runs - 1))" --concurrency "$runs" \
        --events-per-unit "$events" --work "$res/work_$a" --result "$res/$a.json" --label "$a" --mounts "$G5_CML_MOUNTS:$T" | tail -1 | cut -c1-200
    rc=${PIPESTATUS[0]}; [ "$rc" = 0 ] || failed=1
    stamp "arm $a rc=$rc, $(df -h --output=used "$T" | tail -1) in /tmp"; }
for a in ${G5_PAN_ARMS:-p2 p3 p2b}; do
    pan "$a" "${a:1:1}"
    if [ "$a" != p2 ]; then
        podman-hpc run --rm --network host -v "$T:$T" -v "$here:$here" -e OMP_NUM_THREADS=1 --entrypoint /bin/bash localhost/colliderml/reco:20261106 \
            -c "source /opt/key4hep-shim.sh && source /opt/pandora-stack/install/setup_stack.sh > /dev/null; python3 $here/compare_reco_parts.py $T/p2/runs $T/$a/runs $runs" | sed "s/^/$a against p2: /" | tee -a "$res/identity.txt"
        [ "${PIPESTATUS[0]}" = 0 ] || failed=1
        rm -rf "${T:?}/$a"
    fi
done
python3 "$here/stage_split.py" "$res"/p[23]*.json | tee "$res/split_pandora.txt"
stamp "Pandora done, failed=$failed"; exit $failed
