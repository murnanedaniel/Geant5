#!/usr/bin/env bash
# WP8: the tables and packaging stages with and without numpy's request for huge pages, in the state a chain leaves: the page
# cache full of files of earlier stages, the tables written to scratch. One node, 64 runs of 1,024 events.
# The cached pages of the runs are dropped before every arm.
#   old      numpy asks for huge pages (its default), also in packaging; cache then filled before the tables, no drop before packaging
#   new      numpy doesn't ask, the same state
#   newdrop  numpy doesn't ask, cache not filled, cached pages dropped before packaging too
#   enc, encdrop  as new and newdrop, with the pipeline code of G5_CML_ENC (faster grouping and encoding of the run tables). Its
#            run tables hold other bytes, so only their number and the published files are compared, which contain all of them
# The native tables and Pandora files come from an earlier chain and are only read. The published files go to the node's /tmp
# and are always removed with it, also when a check fails; their checksums stay in the result directory.
# After each arm the checksums of all tables and of all published files are compared with references. Only if they agree are
# the files of this arm removed from the job's own scratch directory; otherwise they are kept.
#   numpy_pages_role.sh <result dir>     G5_PAGE_ARMS (order), G5_RUNS, G5_EVENTS, G5_CHUNKS, G5_TMP: for a small test
res="${1:?result dir}"
export G5_NO_G4DATA=1
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_CML_NEW:?}" "${G5_SOURCE_RUNS:?}" "${G5_CACHE_FILES:?}" "${G5_SHA_TABLES:?}" "${G5_SHA_PUBLISHED:?}"
export PYTHONWARNINGS=ignore
here="$G5_REPO_DIR/bench/chain"; mkdir -p "$res"; failed=0
runs="${G5_RUNS:-64}"; events="${G5_EVENTS:-1024}"; chunks="${G5_CHUNKS:-66}"
S="$G5_SCRATCH/numpy_pages_${SLURM_JOB_ID:-dry}"; [ ! -e "$S" ] || { echo "$S exists"; exit 1; }
mkdir -p "$S"; T="$(mktemp -d "${G5_TMP:-/tmp}/g5_pages.XXXXXX")"; trap 'rm -rf "$T"' EXIT
TAB="calo_cells calo_clusters pfos particles_full generator_particles"
for r in "$G5_CML_NEW" ${G5_CML_ENC:-}; do git -C "$r" log -1 --format='pipeline code: %H %s'; git -C "$r" status --porcelain -uno; done | tee "$res/pipeline_commit.txt"
stage() {  # stage <tag> <stage> <units> <at once> <events per unit> <container options>
    local pat=convert_ rc s; [ "$2" = package ] && pat=package_native
    stamp "stage $1"; rm -f "$T/stop"
    python3 "$here/../telemetry/thread_states.py" "$res/threads_$1.json" "$pat" "$T/stop" 0.5 & s=$!
    python3 "$here/stage.py" "$2" --runs-dir "$d" --config "$res/cfg_$1.yaml" --units "$3" --concurrency "$4" --events-per-unit "$5" \
        --work "$res/work_$1" --result "$res/$1.json" --label "$1" --mounts "$G5_CML_MOUNTS:$T" \
        --podman-extra "-e ARROW_DEFAULT_MEMORY_POOL=system -e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2 $6" | tail -1 | cut -c1-100
    rc=${PIPESTATUS[0]}; touch "$T/stop"; wait "$s"
    grep -E "^(MemFree|Cached)" /proc/meminfo | sed "s/^/after $1: /" >> "$res/memory.txt"
    stamp "stage $1 rc=$rc"; return "$rc"; }
compare() { python3 "$here/sha_tree.py" compare "$2" "$3" --expect "$4" | sed "s/^/$1: /" | tee -a "$res/identity.txt"; return "${PIPESTATUS[0]}"; }
cache() { python3 "$here/page_cache.py" "$@" | tee -a "$res/page_cache.txt"; [ "${PIPESTATUS[0]}" = 0 ]; }
cached_files() { xargs python3 "$here/page_cache.py" "$1" < "$G5_CACHE_FILES" | tee -a "$res/page_cache.txt"; [ "${PIPESTATUS[0]}" = 0 ]; }
for a in ${G5_PAGE_ARMS:-old new newdrop}; do
    left=$((${G5_LIMIT_S:-1800} - SECONDS))
    if [ "$left" -lt "${G5_ARM_S:-560}" ]; then stamp "arm $a not started, $left s left"; failed=1; break; fi
    d="$S/$a/runs"; ok=1; export G5_CML_REPO="$G5_CML_NEW"
    case "$a" in enc*) export G5_CML_REPO="${G5_CML_ENC:?}" ;; esac
    for i in $(seq 0 $((runs - 1))); do mkdir -p "$d/$i"; for f in "$G5_SOURCE_RUNS/$i"/*; do b="$(basename "$f")"
        case " $TAB " in *" $b "*) ;; *) case "$b" in timing*) ;; *) ln -s "$(readlink -f "$f")" "$d/$i/$b" ;; esac ;; esac; done; done
    python3 "$here/make_config.py" tables --runs-dir "$d" --events-per-run "$events" --runs "$runs" \
        --out "$res/cfg_${a}_tables.yaml" > /dev/null || ok=0
    python3 "$here/make_config.py" package --runs-dir "$d" --events-per-run "$events" --runs "$runs" \
        --out "$res/cfg_${a}_package.yaml" --set "parquet_dir=$T/$a/parquet" > /dev/null || ok=0
    case "$a" in old*) e="-e NUMPY_MADVISE_HUGEPAGE=1"; p="$e" ;; *) e=""; p="-e NUMPY_MADVISE_HUGEPAGE=0" ;; esac
    cache drop "$d" && cached_files drop || ok=0
    case "$a" in *drop*) ;; *) cached_files fill || ok=0 ;; esac
    [ "$ok" = 1 ] || { failed=1; stamp "arm $a FAILED in its preparation, files kept in $S/$a"; break; }
    mkdir -p "$T/$a"
    stage "${a}_tables" tables "0-$((runs - 1))" "$runs" "$events" "$e" || ok=0
    case "$a" in *drop*) cache drop "$d" || ok=0 ;; esac
    stage "${a}_package" package "0-$((chunks - 1))" "$chunks" 1000 "$p" || ok=0
    stamp "compare $a"
    if [ -n "${G5_MANIFEST:-}" ]; then
        python3 "$here/check_written.py" check "$S/$a" tables --logs "$res/work_${a}_tables" \
            --manifest "$(case "$a" in enc*) echo "${G5_MANIFEST_ENC:?}" ;; *) echo "$G5_MANIFEST" ;; esac)" || ok=0; fi
    python3 "$here/sha_tree.py" make "$d" -o "$res/sha_${a}_tables.txt" --only "${TAB// /,}" || ok=0
    python3 "$here/sha_tree.py" make "$T/$a/parquet" -o "$res/sha_${a}_published.txt" || ok=0
    case "$a" in enc*) [ "$(wc -l < "$res/sha_${a}_tables.txt")" = $((5 * runs)) ] || ok=0 ;;
        *) compare "${a}_tables" "$G5_SHA_TABLES" "$res/sha_${a}_tables.txt" $((5 * runs)) || ok=0 ;; esac
    compare "${a}_published" "$G5_SHA_PUBLISHED" "$res/sha_${a}_published.txt" $((10 * chunks)) || ok=0
    rm -rf "${T:?}/$a"
    if [ "$ok" = 1 ]; then rm -rf "${S:?}/$a"; [ ! -e "$S/$a" ] || { failed=1; stamp "arm $a passed, but $S/$a could not be removed"; break; }; stamp "arm $a passed, its files removed"
    else failed=1; stamp "arm $a FAILED a check, files kept in $S/$a"; break; fi
done
rmdir "$S" 2> /dev/null
python3 "$here/stage_split.py" $(for a in ${G5_PAGE_ARMS:-old new newdrop}; do ls "$res/${a}"_{tables,package}.json 2> /dev/null; done) | tee "$res/split.txt"
stamp "done, failed=$failed"; exit $failed
