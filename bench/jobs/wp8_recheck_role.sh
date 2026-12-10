#!/usr/bin/env bash
# WP8: tables and packaging of runs 0 to 15 again with the current code, compared with WP3's reference, then a test of
# the tables stage with the page cache full. One node. All tables and published files go to node-local /tmp (memory),
# and only hashes, timings and logs are kept. Inputs are read from an earlier chain on scratch, nothing is written there.
#   wp8_recheck_role.sh <result dir>     (G5_DRYRUN=1: no stage is started)
res="${1:?result dir}"
export G5_NO_G4DATA=1; mkdir -p "/tmp/g5_g4data_$USER"     # mounted by the image wrapper
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_CML_NEW:?}" "${G5_CHAIN_DIR:?scratch directory of the chain to read}" "${G5_CACHE_FILES:?files to fill the cache with}"
export G5_CML_REPO="$G5_CML_NEW" PYTHONWARNINGS=ignore
failed=0
here="$G5_REPO_DIR/bench/chain"; mkdir -p "$res"; git -C "$G5_CML_NEW" log -1 --format='pipeline code: %H' | tee "$res/pipeline_commit.txt"
git -C "$G5_CML_NEW" status --porcelain | tee -a "$res/pipeline_commit.txt"
T="$(mktemp -d /tmp/g5_wp8.XXXXXX)"; trap 'rm -rf "$T"' EXIT
export G5_MOUNTS="$G5_MOUNTS:$G5_CML_MOUNTS"
src="$G5_CHAIN_DIR/new/runs"; TAB="calo_cells calo_clusters pfos particles_full generator_particles"
link() {  # link <dir> <runs>: run directories in /tmp whose inputs are links to the chain, without its tables
    local i f b; for i in $(seq 0 $(($2 - 1))); do mkdir -p "$1/$i"; for f in "$src/$i"/*; do b="$(basename "$f")"
        case " $TAB " in *" $b "*) ;; *) case "$b" in *.json|timing*) ;; *) ln -s "$(readlink -f "$f")" "$1/$i/$b" ;; esac ;; esac; done; done; }
stage() {  # stage <tag> <stage> <runs dir> <units> <concurrency> <events per unit>
    stamp "stage $1"; [ -n "${G5_DRYRUN:-}" ] && { echo "would run $2 units $4, $5 at once, $(ls "$3" | wc -l) runs, $(ls "$3/0" | wc -l) inputs each"; return; }
    python3 "$here/stage.py" "$2" --runs-dir "$3" --config "$res/cfg_$1.yaml" --units "$4" --concurrency "$5" --events-per-unit "$6" \
        --work "$res/work_$1" --result "$res/$1.json" --label "$1" --mounts "$G5_CML_MOUNTS:$T" \
        --podman-extra "-e ARROW_DEFAULT_MEMORY_POOL=system -e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2" | tail -1 | cut -c1-120
    local rc=${PIPESTATUS[0]}; [ "$rc" = 0 ] || failed=1
    stamp "stage $1 rc=$rc, /tmp $(df -h --output=used /tmp | tail -1)"; }
cfg() { local s="$1" d="$2" o="$3"; shift 3; python3 "$here/make_config.py" "$s" --runs-dir "$d" --events-per-run 1024 --out "$o" "$@" > /dev/null; }
compare() {  # compare <tag> <root> <dirs...>
    [ -n "${G5_DRYRUN:-}" ] && { echo "would compare $1"; return; }
    local tag="$1" root="$2"; shift 2
    inimage python3 "$here/fingerprint.py" make "$@" --root "$root" -o "$res/fp_$tag.json.gz" --workers 64 2>&1 | tail -1
    inimage python3 "$here/fingerprint.py" compare "$G5_WORK/../wp3/runs/chain/62886018/fp_${tag}_ref.json.gz" "$res/fp_$tag.json.gz" \
        --json "$res/cmp_$tag.json" 2>&1 | tail -3; [ "${PIPESTATUS[0]}" = 0 ] || failed=1; }
# 1. identity, runs 0-15 and all 17 chunks of the 16,384-event release the reference holds
d="$T/id/runs"; link "$d" 16
cfg tables "$d" "$res/cfg_tables.yaml"; cfg package "$d" "$res/cfg_package.yaml"
stage tables tables "$d" 0-15 16 1024
f=(); for i in $(seq 0 15); do for t in $TAB; do f+=("$d/$i/$t"); done; done; compare tables "$d" "${f[@]}"
stage package package "$d" 0-16 17 1000
compare package "$T/id" "$T/id/parquet"
rm -rf "$T/id"
# 2. the tables of 48 runs with the cache dropped, filled with files the stage does not read, and dropped again
for a in drop1 full drop2; do
    d="$T/$a/runs"; link "$d" 48; cfg tables "$d" "$res/cfg_cache_$a.yaml"
    if [ -n "${G5_DRYRUN:-}" ]; then echo "would prepare the cache ($a), $(ls $G5_CACHE_FILES | wc -l) files to fill it"; else
        # drop always; the inputs are then read from scratch in every arm
        python3 "$here/page_cache.py" drop "$d" $G5_CACHE_FILES | tee -a "$res/page_cache.txt" || failed=1
        if [ "$a" = full ]; then python3 "$here/page_cache.py" fill $G5_CACHE_FILES | tee -a "$res/page_cache.txt" || failed=1; fi; fi
    grep -E "^(allocstall|pgscan_direct |pgsteal_direct )" /proc/vmstat | sed "s/^/$a before /" >> "$res/vmstat.txt"
    stage cache_$a tables "$d" 0-47 48 1024
    grep -E "^(allocstall|pgscan_direct |pgsteal_direct )" /proc/vmstat | sed "s/^/$a after /" >> "$res/vmstat.txt"
    rm -rf "$T/$a"
done
stamp "recheck done, failed=$failed"; exit $failed
