#!/usr/bin/env bash
# WP8: why the tables stage leaves half of its cores without work, and what its system time is. One node.
# 64 runs of 1,024 events, all at once, inputs read from an earlier chain on scratch. All tables go to the node's /tmp and
# are removed after their checksums are taken. Arms, each with the phase clock (bench/chain/tables_phases.py) and the
# thread sampler (bench/telemetry/thread_states.py):
#   base, base2  the stage as in the chain, inputs not in the page cache
#   warm         the same with the inputs in the page cache
#   few          8 runs at once
#   notrim       glibc keeps all freed memory
#   huge         glibc takes its memory in pages of 2 MiB (GLIBC_TUNABLES=glibc.malloc.hugetlb=2)
#   nothp, pin, nobalance   no huge pages; each run on one NUMA domain; no page migration by the kernel
#   full*        the page cache holds files the stage doesn't read (G5_CACHE_FILES, from a list), as after the earlier stages of
#                a chain: alone (full, full2), and with one setting each: fullnomadv (numpy doesn't ask for huge pages),
#                fullnothp, fullnobalance, fullpin
#   split        two processes per run: reconstructed tables, and truth tables
#   tables_wait_role.sh <result dir>     G5_RUNS, G5_ARMS, G5_EVENTS, G5_TMP: for a small test on a login node
res="${1:?result dir}"
export G5_NO_G4DATA=1
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_CML_NEW:?}" "${G5_SOURCE_RUNS:?runs directory of a chain to read}"
export G5_CML_REPO="$G5_CML_NEW" PYTHONWARNINGS=ignore
here="$G5_REPO_DIR/bench/chain"; mkdir -p "$res"; failed=0
runs="${G5_RUNS:-64}"; events="${G5_EVENTS:-1024}"; T="$(mktemp -d "${G5_TMP:-/tmp}/g5_wait.XXXXXX")"; trap 'rm -rf "$T"' EXIT
TAB="calo_cells calo_clusters pfos particles_full generator_particles"
git -C "$G5_CML_NEW" log -1 --format='pipeline code: %H' | tee "$res/pipeline_commit.txt"
{ uname -r; free -g; cat /sys/kernel/mm/transparent_hugepage/enabled /sys/kernel/mm/transparent_hugepage/defrag /proc/sys/kernel/numa_balancing /proc/sys/vm/nr_overcommit_hugepages; lscpu | grep -E "Model|NUMA|^CPU"; } > "$res/node.txt"
link() {  # link <dir> <runs>: run directories whose inputs are links to the chain, without its tables
    local i f b; for i in $(seq 0 $(($2 - 1))); do mkdir -p "$1/$i"; for f in "$G5_SOURCE_RUNS/$i"/*; do b="$(basename "$f")"
        case " $TAB " in *" $b "*) ;; *) case "$b" in *.json|timing*) ;; *) ln -s "$(readlink -f "$f")" "$1/$i/$b" ;; esac ;; esac; done; done; }
arm() {  # arm <name> <runs at once> <drop|keep> <container options>
    local a="$1" n="$2" cache="$3" extra="$4" d="$T/$1/runs" rc
    case " ${G5_ARMS:-base huge notrim split few warm base2} " in *" $a "*) ;; *) return ;; esac
    stamp "arm $a"; link "$d" "$n"
    python3 "$here/make_config.py" tables --runs-dir "$d" --events-per-run "$events" --out "$res/cfg_$a.yaml" > /dev/null || failed=1
    [ "$cache" = keep ] || python3 "$here/page_cache.py" drop "$d" | tee -a "$res/page_cache.txt"
    if [ "$cache" = fill ]; then    # the same start for each of these arms: dropped, then filled
        xargs python3 "$here/page_cache.py" drop < "$G5_CACHE_FILES" | tee -a "$res/page_cache.txt"
        xargs python3 "$here/page_cache.py" fill < "$G5_CACHE_FILES" | tee -a "$res/page_cache.txt"; fi
    { echo "== $a"; grep -E "MemFree|FilePages|AnonPages|AnonHuge" /sys/devices/system/node/node*/meminfo; grep Normal /proc/buddyinfo; } >> "$res/memory_before.txt"
    mkdir -p "$res/phases_$a"; rm -f "$T/stop"
    python3 "$here/../telemetry/thread_states.py" "$res/threads_$a.json" convert_ "$T/stop" 0.5 & local s=$!
    G5_PHASES_DIR="$res/phases_$a" python3 "$here/stage.py" tables --runs-dir "$d" --config "$res/cfg_$a.yaml" --units "0-$((n - 1))" \
        --concurrency "$n" --events-per-unit "$events" --work "$res/work_$a" --result "$res/$a.json" --label "$a" \
        --mounts "$G5_CML_MOUNTS:$T" --podman-extra "-e ARROW_DEFAULT_MEMORY_POOL=system -e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2 $extra" \
        | tail -1 | cut -c1-200
    rc=${PIPESTATUS[0]}; touch "$T/stop"; wait "$s"
    [ "$rc" = 0 ] || failed=1
    ( cd "$d" && ls -d */*/*.parquet | grep -E "/(${TAB// /|})/" | sort | xargs -P 32 -n 1 sha256sum | sort -k2 ) > "$res/sha_$a.txt"
    stamp "arm $a rc=$rc, $(wc -l < "$res/sha_$a.txt") tables, $(df -h --output=used "$T" | tail -1) in /tmp"
    rm -rf "$T/$a"; }
arm base   "$runs" drop ""
arm huge   "$runs" drop "-e GLIBC_TUNABLES=glibc.malloc.hugetlb=2"
arm notrim "$runs" drop "-e G5_MALLOC=notrim"
arm split  "$runs" drop "-e G5_SPLIT=1"
arm few    "$((runs < 8 ? runs : 8))" drop ""
arm warm   "$runs" keep ""
arm base2  "$runs" drop ""
arm pin       "$runs" drop "-e G5_NUMA=pin"
arm nobalance "$runs" drop "-e G5_NUMA=nobalance"
arm nothp     "$runs" drop "-e G5_THP=off"
arm base3  "$runs" drop ""
arm full          "$runs" fill ""
arm fullnomadv    "$runs" fill "-e NUMPY_MADVISE_HUGEPAGE=0"
arm fullnothp     "$runs" fill "-e G5_THP=off"
arm fullnobalance "$runs" fill "-e G5_NUMA=nobalance"
arm full2         "$runs" fill ""
arm fullpin       "$runs" fill "-e G5_NUMA=pin"
ref="${G5_SHA_REF:-$res/sha_base.txt}"     # the first 5 x <runs> tables of every arm, by path and checksum
for f in "$res"/sha_*.txt; do a="$(basename "$f" .txt)"; a="${a#sha_}"; n="$runs"; [ "$a" = few ] && n=$((runs < 8 ? runs : 8))
    python3 "$here/sha_tree.py" compare "$ref" "$f" --expect $((5 * n)) | sed "s/^/$a: /" | tee -a "$res/identity.txt"
    [ "${PIPESTATUS[0]}" = 0 ] || failed=1; done
python3 "$here/stage_split.py" $(for a in base base2 base3 warm few notrim huge split pin nobalance nothp full full2 fullnomadv fullnothp fullnobalance fullpin; do ls "$res/$a.json" 2>/dev/null; done) | tee "$res/split.txt"
stamp "tables done, failed=$failed"; rm -rf "$T"
if [ -n "${G5_THEN:-}" ]; then bash "$(dirname "${BASH_SOURCE[0]}")/$G5_THEN" "$res" || failed=1; fi     # another role on the same node
stamp "done, failed=$failed"; exit $failed
