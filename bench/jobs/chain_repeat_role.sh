#!/usr/bin/env bash
# The packed chain after Geant4 on one node, twice in one job, with and without the changes to tracking:
#   ref   the chain of job 62938932 (64 runs of 1,024 events) with the current pipeline code
#   new   the same with the particle writer of G5_WRITER_LIB and the system allocator for Arrow in tracking
#   nodrop  as new, but the cached pages of the chain's files stay in memory between the stages
#   drop    as new (another name, for a job that runs both)
# One arm after the other, in the order of G5_ARMS (default "new ref"; a second job swaps it). In all arms except nodrop the
# cached pages of the chain's files are dropped before every stage. The pipeline code is G5_CML_NEW in all arms.
# G5_SHA_PUBLISHED: checksums of all published files of an earlier chain; every one must be the same.
#   chain_repeat_role.sh <result dir>      (a role of bench/jobs/wp8_job.sh, one node; G5_DRYRUN=1: no stage is started)
#
# Scratch: an arm writes about 455 GB. G5_MAX_GB is the most that this job may hold there. The job does not start if one
# arm is expected to need more, and it stops after a stage that exceeds it. An arm's own output is removed at its end,
# if every stage ended well, all comparisons passed and the result files are there; otherwise it is kept and the job
# stops. Only the folder that this job made is removed. The job does not start while the folder of another such job exists.
# G5_MAX_TOTAL_GB, if set, limits the output of this and of other jobs together: the folders chain_repeat_* and numpy_pages_*
# on scratch. It is an estimate made before writing: another job can write after it. Before each stage, what they hold plus what the stage writes according to the manifest must be within it.
# After every stage the files are checked against the sizes in G5_MANIFEST (bench/chain/check_written.py), so that a
# refused write counts as a failure.
# Compared, content and (published files) bytes: tables of runs 0-15 and chunks 0-15 with WP3's reference, and all 66
# chunks of the second arm with those of the first.
res="${1:?result dir}"; export G5_NO_G4DATA=1; mkdir -p "/tmp/g5_g4data_$USER" "$res"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_CML_NEW:?}" "${G5_EVENT_IO:?}" "${G5_GOLDEN_RUNS:?}" "${G5_WRITER_LIB:?}" "${G5_MAX_GB:?most GB on scratch}" "${G5_MANIFEST:?}"
export G5_CML_REPO="$G5_CML_NEW" PYTHONWARNINGS=ignore
here="$G5_REPO_DIR/bench/chain"; EV=1024; N=64; EXPECT_GB="$(python3 -c 'import json, math, sys; print(math.ceil(sum(json.load(open(sys.argv[1])).values()) / 1e9))' "$G5_MANIFEST")"; arms="${G5_ARMS:-new ref}"; dry="${G5_DRYRUN:-}"
REF="$G5_WORK/../wp3/runs/chain/62886018"; TABLES="calo_cells calo_clusters pfos particles_full generator_particles"
S="$G5_SCRATCH/chain_repeat_${SLURM_JOB_ID:-dry}"
die() { stamp "FAILED: $*"; exit 1; }
[ "$G5_MAX_GB" -ge "$EXPECT_GB" ] || die "one arm needs about $EXPECT_GB GB on scratch, allowed are $G5_MAX_GB"
for o in "$G5_SCRATCH"/chain_repeat_*; do [ ! -e "$o" ] || die "output of another chain is still there: $o"; done
for f in "$G5_MANIFEST" "$G5_WRITER_LIB" "$REF/fp_tables_ref.json.gz" "$REF/fp_package_ref.json.gz" "$G5_GOLDEN_RUNS/$((N - 1))/edm4hep.root"; do [ -s "$f" ] || die "no $f"; done
# node-local: Gaudi's configuration database can't be locked on CFS
T="$(mktemp -d "${G5_TMP:-/tmp}/g5wp8chain.XXXXXX")"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/io"; cp -r "$G5_EVENT_IO/." "$T/io/" || die "event_io"; cp "$G5_WRITER_LIB" "$T/writer.so" || die "writer"
MNT="$G5_CML_MOUNTS:$T"; export G5_MOUNTS="$G5_MOUNTS:$G5_CML_MOUNTS"
{ git -C "$G5_CML_NEW" rev-parse HEAD; git -C "$G5_CML_NEW" status --porcelain; sha256sum "$G5_WRITER_LIB"; echo "arms: $arms"; } | tee "$res/code.txt"

mkdir "$S" && echo "${SLURM_JOB_ID:-dry}" > "$S/owner" || die "cannot make $S"
remove() {  # remove <dir below $S>: only in the folder that this job made
    [ "$(cat "$S/owner" 2>/dev/null)" = "${SLURM_JOB_ID:-dry}" ] && [ -n "$1" ] && [ -d "$S/$1" ] || die "will not remove $S/$1"
    rm -rf "${S:?}/${1:?}"; [ ! -e "$S/$1" ] || die "$S/$1 is still there"; }
probe() {  # can we still write 4 GB here?
    dd if=/dev/zero of="$S/probe" bs=64M count=64 conv=fsync 2> "$T/probe" && [ "$(stat -c %s "$S/probe")" = 4294967296 ] ||
        { cat "$T/probe"; die "cannot write to scratch"; }
    tail -1 "$T/probe"; unlink "$S/probe"; }
held() { python3 - "${@:-$S}" <<'P'
import math, os, sys
seen, s = set(), 0
for r, _, f in (w for d in sys.argv[1:] for w in os.walk(d)):
    for x in f:
        st = os.lstat(os.path.join(r, x))
        if st.st_ino not in seen:
            seen.add(st.st_ino); s += st.st_size
print(math.ceil(s / 1e9))
P
}
room() {  # room <stage>: stop before writing if the total would go above the limit
    [ -n "${G5_MAX_TOTAL_GB:-}" ] || return 0
    local d=() o now new; for o in "$G5_SCRATCH"/chain_repeat_* "$G5_SCRATCH"/numpy_pages_*; do [ -d "$o" ] && d+=("$o"); done
    now="$(held "${d[@]}")"
    new="$(python3 - "$here" "$G5_MANIFEST" "$1" <<'P'
import json, math, sys
sys.path.insert(0, sys.argv[1])
from check_written import stage_of
print(math.ceil(sum(n for f, n in json.load(open(sys.argv[2])).items() if stage_of(f) == sys.argv[3]) / 1e9))
P
)"
    [ -n "$now" ] && [ -n "$new" ] && [ "$new" -gt 0 ] || die "can't tell how much stage $1 will write"
    echo "before $1: $now GB held in ${#d[@]} folders, $new GB to write, limit $G5_MAX_TOTAL_GB" | tee -a "$res/scratch.txt"
    [ $((now + new)) -le "$G5_MAX_TOTAL_GB" ] || die "stage $1 would bring the total to $((now + new)) GB, nothing written, output so far kept in $S"; }
stage() {  # stage <arm> <stage> <units> <concurrency> <events per unit> [podman options]
    local tag="$1_$2" d="$S/$1/runs"; stamp "stage $tag"; room "$2"
    if [ -n "$dry" ]; then echo "would run units $3, $4 at once, podman options: ${6:-none}; $(wc -l < "$res/cfg_$tag.yaml") config lines"; return; fi
    if [ "$1" = nodrop ]; then grep -E "^(MemFree|Cached)" /proc/meminfo | sed "s/^/before $tag, no drop: /" | tee -a "$res/page_cache.txt"
    else python3 "$here/page_cache.py" drop "$d" | tee -a "$res/page_cache.txt"; [ "${PIPESTATUS[0]}" = 0 ] || die "cache drop before $tag"; fi
    python3 "$here/stage.py" "$2" --runs-dir "$d" --config "$res/cfg_$tag.yaml" --units "$3" --concurrency "$4" --events-per-unit "$5" \
        --work "$res/work_$tag" --result "$res/$tag.json" --label "$tag" --mounts "$MNT" --podman-extra "${6:-}" > "$T/$tag.out" 2>&1
    local rc=$?; [ $rc = 0 ] || { tail -5 "$T/$tag.out"; die "stage $tag, output kept in $S"; }
    python3 "$here/check_written.py" check "$S/$1" "$2" --manifest "$G5_MANIFEST" --logs "$res/work_$tag" || die "output of stage $tag, kept in $S"
    python3 "$here/stage_split.py" "$res/$tag.json" | tee -a "$res/split.txt" | tail -1
    local gb; gb="$(held)"; echo "$tag: $gb GB on scratch" | tee -a "$res/scratch.txt"
    [ "$gb" -le "$G5_MAX_GB" ] || die "$gb GB on scratch is over the limit of $G5_MAX_GB, output kept in $S"; }
compare() {  # compare <tag> <reference> <candidate>
    inimage python3 "$here/fingerprint.py" compare "$2" "$3" --json "$res/cmp_$1.json" > "$T/cmp" 2>&1; local rc=$?
    echo "$1: $(tail -1 "$T/cmp")"; [ $rc = 0 ] || { tail -6 "$T/cmp"; die "comparison $1, output kept in $S"; }; }
make() { local f="$res/fp_$1.json.gz"; [ ! -e "$f" ] || die "$f exists already"; inimage python3 "$here/fingerprint.py" make "${@:3}" --root "$2" -o "$res/fp_$1.json.gz" --workers 100 2>&1 | tail -1; [ "${PIPESTATUS[0]}" = 0 ] && [ -s "$f" ] || die "fingerprint $1"; }

first=""
for a in $arms; do
    d="$S/$a/runs"; x=""
    [ "$a" = ref ] || x="-e LD_PRELOAD=$T/writer.so -e ARROW_DEFAULT_MEMORY_POOL=system"
    bash "$here/link_runs.sh" "$G5_GOLDEN_RUNS" "$d" $N || die "links"
    cfg() { python3 "$here/make_config.py" "$1" --runs-dir "$d" --events-per-run $EV --runs $N --out "$res/cfg_${a}_$1.yaml" "${@:2}" > /dev/null || die "config $1"; }
    cfg digi --set threads=4 --set output_sim_with_tracks=false --set output_event_tracks=true --set "event_io_dir=$T/io"
    cfg pandora --set processes=2 --set merge_slices=false --set "work_root=$S/$a/pwork" --set input_name=edm4hep.root \
        --set event_tracks=true --set "event_io_dir=$T/io"
    cfg tables; cfg package
    arrow="-e ARROW_DEFAULT_MEMORY_POOL=system -e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2"
    if [ -n "${G5_MAX_TOTAL_GB:-}" ]; then    # the whole arm must fit, before its first file
        python3 - "$G5_MANIFEST" "$(held $(ls -d "$G5_SCRATCH"/chain_repeat_* "$G5_SCRATCH"/numpy_pages_* 2> /dev/null))" "$G5_MAX_TOTAL_GB" <<'P' || die "arm $a doesn't fit"
import json, math, sys
new, now, most = math.ceil(sum(json.load(open(sys.argv[1])).values()) / 1e9), int(sys.argv[2]), int(sys.argv[3])
print("arm: %d GB held, %d GB to write, %d in total, limit %d" % (now, new, now + new, most)); sys.exit(now + new > most)
P
    fi
    [ -n "$dry" ] || probe
    stage "$a" digi 0-$((N - 1)) $N $EV "$x"
    stage "$a" pandora 0-$((N - 1)) $N $EV
    stage "$a" tables 0-$((N - 1)) $N $EV "$arrow"
    stage "$a" package 0-65 66 1000 "$arrow"
    [ -n "$dry" ] && continue
    stamp "compare $a"
    f=(); for i in $(seq 0 15); do for t in $TABLES; do f+=("$d/$i/$t"); done; done
    make "${a}_tables" "$d" "${f[@]}"; compare "${a}_tables" "$REF/fp_tables_ref.json.gz" "$res/fp_${a}_tables.json.gz"
    if [ -n "${G5_SHA_PUBLISHED:-}" ]; then
        python3 "$here/sha_tree.py" make "$S/$a/parquet" -o "$res/sha_${a}_published.txt" > /dev/null &&
            python3 "$here/sha_tree.py" compare "$G5_SHA_PUBLISHED" "$res/sha_${a}_published.txt" --expect 660 | sed "s/^/$a published: /" |
            tee -a "$res/identity.txt"; [ "${PIPESTATUS[0]}" = 0 ] || die "published files of $a, output kept in $S"; fi
    make "${a}_package" "$S/$a" "$S/$a/parquet"
    # chunks 0-15 hold the same events as the reference; its chunk 16 stops at its 16,384 events
    python3 - "$REF/fp_package_ref.json.gz" "$res/fp_${a}_package.json.gz" "$T/ref16.json.gz" "$T/new16.json.gz" <<'P' || die "chunks 0-15"
import gzip, json, re, sys
for src, dst in ((sys.argv[1], sys.argv[3]), (sys.argv[2], sys.argv[4])):
    j = json.load(gzip.open(src, "rt"))
    j["files"] = {k: v for k, v in j["files"].items() if re.search(r"\.events00(0\d|1[0-5])\d*", k)}
    assert len(j["files"]) == 160, (src, len(j["files"]))
    json.dump(j, gzip.open(dst, "wt"))
P
    compare "${a}_package_0-15" "$T/ref16.json.gz" "$T/new16.json.gz"
    [ -z "$first" ] || compare "${a}_package_all" "$res/fp_${first}_package.json.gz" "$res/fp_${a}_package.json.gz"
    python3 - "$res"/cmp_"${a}"_package*.json <<'P' || die "published files of $a are not byte-identical, output kept in $S"
import json, sys
for p in sys.argv[1:]:
    r = json.load(open(p)); n, m = r["parquet_files"], r["parquet_files_byte_identical"]
    print(p.split("/")[-1], "byte-identical", m, "of", n); assert n == m and n > 0
P
    first="${first:-$a}"
    for f in {digi,pandora,tables,package}.json; do [ -s "$res/${a}_$f" ] || die "no result file ${a}_$f, output kept in $S"; done
    for f in fp_"$a"_{tables,package}.json.gz cmp_"$a"_tables.json cmp_"$a"_package_0-15.json; do [ -s "$res/$f" ] || die "no result file $f, output kept in $S"; done
    stamp "all comparisons of $a passed, removing $S/$a ($(held) GB)"
    remove "$a"
done
[ -z "$dry" ] || for a in $arms; do remove "$a"; done
unlink "$S/owner" && rmdir "$S" || die "$S is not empty"
stamp "job done"
