#!/usr/bin/env bash
# The four stages after Geant4 on files made with the official options of decision 0011, all on one node:
#   1. Geant4, 16 processes of 1,024 events (as arm "finish" of window_timing_node.sh), files kept in the node's /tmp. The steering
#      and bench.py come from G5_G4_TREE, an export of the commit in its file COMMIT, because they must fit the plugin
#   2. arm new      the changed stages: G5_CML_NEW, the particle writer of G5_WRITER_LIB, system allocator for Arrow in tracking
#      arm ref      the same files through the unchanged stages: G5_CML_REF, none of the changes
#      arm nowindow the changed stages on 16 files without limit and window (G5_OLD_RUNS), which are copied to the same place first
# An arm is 64 runs of 1,024 events, four runs per Geant4 file, all read from /tmp. Outputs go to scratch. Cached pages are not dropped.
# The published files of new and ref must be byte-identical, those of nowindow must be those in G5_SHA_OLD.
#   chain_window_role.sh <result dir>      (a role of bench/jobs/wp8_job.sh, one node)
#   G5_DRYRUN=1: one Geant4 event in one process, then configurations and checks only. G5_INSTALL, G5_TMP: instead of /tmp
#
# An arm's output on scratch is removed at its end if its checks passed, otherwise it is kept and the job stops. Two arms don't fit on
# scratch, so new is removed before ref runs: if the two differ, the files of ref are left, with the checksums and fingerprints of both.
# The Geant4 files in /tmp are gone after the job, so links to them in a kept arm no longer resolve. Before an arm starts,
# what the folders chain_window_*, chain_repeat_* and numpy_pages_* hold plus one arm must be within G5_MAX_TOTAL_GB (estimate).
# nowindow starts only if G5_LIMIT_S leaves G5_ARM_S seconds.
res="${1:?result dir}"; mkdir -p "$res"; dry="${G5_DRYRUN:-}"
[ -z "$dry" ] || export G5_NO_G4DATA=1     # a dry run reads the datasets where they are
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
[ -z "$dry" ] || export G5_G4DATA="$(realpath "$G5_G4DATA_SRC")"
: "${G5_CML_NEW:?}" "${G5_CML_REF:?}" "${G5_EVENT_IO:?}" "${G5_OLD_RUNS:?}" "${G5_WRITER_LIB:?}" "${G5_MAX_TOTAL_GB:?}" "${G5_MANIFEST:?}" "${G5_MANIFEST_REF:?}"
: "${G5_SHA_OLD:?}" "${T_TAR:?}" "${G5_PLUGIN_PATH:?}" "${G5_INPUT:?}" "${G5_G4_TREE:?}"
export PYTHONWARNINGS=ignore; here="$G5_REPO_DIR/bench/chain"; EV=1024; N=64; FILES=16
S="$G5_SCRATCH/chain_window_${SLURM_JOB_ID:-dry}"
die() { stamp "FAILED: $*"; exit 1; }
for o in "$G5_SCRATCH"/chain_window_* "$G5_SCRATCH"/chain_repeat_*; do [ ! -e "$o" ] || die "output of another chain is there: $o"; done
for f in "$G5_MANIFEST" "$G5_MANIFEST_REF" "$G5_WRITER_LIB" "$G5_SHA_OLD" "$T_TAR" "$G5_G4_TREE/COMMIT" "$G5_OLD_RUNS/$((FILES - 1))/edm4hep.root"; do [ -s "$f" ] || die "no $f"; done
T="$(mktemp -d "${G5_TMP:-/tmp}/g5window.XXXXXX")"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/io" "$T/in"; cp -r "$G5_EVENT_IO/." "$T/io/" || die "event_io"; cp "$G5_WRITER_LIB" "$T/writer.so" || die "writer"
MNT="$G5_CML_MOUNTS:$T"; export G5_MOUNTS="$G5_MOUNTS:$G5_CML_MOUNTS:$T"
for r in "$G5_CML_NEW" "$G5_CML_REF"; do git -C "$r" log -1 --format='pipeline code: %H %s'; git -C "$r" status --porcelain -uno; done > "$res/code.txt"
sha256sum "$G5_WRITER_LIB" "$G5_PLUGIN_PATH"/*.so "$T_TAR" "$G5_INPUT" >> "$res/code.txt"; echo "Geant4 steering: $(cat "$G5_G4_TREE/COMMIT")" >> "$res/code.txt"; cat "$res/code.txt"
mkdir "$S" && echo "${SLURM_JOB_ID:-dry}" > "$S/owner" || die "cannot make $S"
gb() { python3 - "$@" <<'P'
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
remove() {  # only below the folder that this job made
    [ "$(cat "$S/owner" 2>/dev/null)" = "${SLURM_JOB_ID:-dry}" ] && [ -n "$1" ] && [ -d "$S/$1" ] || die "will not remove $S/$1"
    rm -rf "${S:?}/${1:?}"; [ ! -e "$S/$1" ] || die "$S/$1 is still there"; }

geant4() (  # a subshell: these settings are for Geant4 only
    inst="${G5_INSTALL:-/tmp/g5install}"; mkdir -p "$inst"; procs=$FILES ev=$EV; [ -z "$dry" ] || { procs=1; ev=1; }
    tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
    tar -xf "$T_TAR" -C "$inst" || exit 1
    b="$(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"; export G5_G4_PREFIX="$inst/$b-g4" G5_DD4HEP_PREFIX="$inst/$b-dd4hep"
    export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
    G5_GIT_COMMIT="$(cat "$G5_G4_TREE/COMMIT")" "$G5_G4_TREE/stack/run_in_image.sh" python3 "$G5_G4_TREE/bench/bench.py" throughput --input "$G5_INPUT" --result "$res/geant4.json" --out-dir "$T/g4" --procs "$procs" --threads 16 --pin compact \
        --events-per-proc "$ev" --same-events --seed 3001 --slab-walk both --steering-arg=--electron-manager --steering-arg=lean \
        --steering-arg=--zero-field --steering-arg=on --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit \
        --keep-output --label "input of chain_window" > "$res/geant4.log" 2>&1 || { tail -5 "$res/geant4.log"; exit 1; }
    (cd "$T/g4" && grep -HE "G5_(WINDOW|READOUT|NULLFIELD|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|LIBS|DDSIM_DONE)" w*/log.txt) | cut -c1-300 > "$res/geant4_options.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/geant4.json" || exit 1
    [ "$(grep -c "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "$res/geant4_options.txt")" = "$procs" ] || { echo "other libraries"; exit 1; }
    python3 "$G5_REPO_DIR/bench/gate/window_arms.py" arm "$res/geant4_options.txt" --exact yes --window yes --rule hit --workers "$procs" || exit 1
    for i in $(seq 0 $((procs - 1))); do
        f="$T/g4/w$(printf %03d "$i")/edm4hep.root"; [ -s "$f" ] || { echo "no $f"; exit 1; }
        mkdir -p "$T/in/$i"; mv "$f" "$T/in/$i/edm4hep.root" || exit 1; done
    inimage python3 "$here/geant4_events.py" "$T/in" --files "$procs" --events "$ev" | tee -a "$res/code.txt"; [ "${PIPESTATUS[0]}" = 0 ] || exit 1
)

stage() {  # stage <arm> <stage> <units> <events per unit> <manifest> <low> <high> [podman options]
    local tag="$1_$2" d="$S/$1/runs" n rc; n=$((${3#0-} + 1)); stamp "stage $tag"
    if [ -n "$dry" ]; then echo "would run $n units of $4 events, podman options: ${8:-none}; $(wc -l < "$res/cfg_$tag.yaml") config lines"; return; fi
    grep -E "^(MemFree|Cached|Shmem):" /proc/meminfo | sed "s/^/before $tag: /" >> "$res/memory.txt"
    python3 "$here/stage.py" "$2" --runs-dir "$d" --config "$res/cfg_$tag.yaml" --units "$3" --concurrency "$n" --events-per-unit "$4" \
        --work "$res/work_$tag" --result "$res/$tag.json" --label "$tag" --mounts "$MNT" --podman-extra "${8:-}" > "$T/$tag.out" 2>&1
    rc=$?; [ $rc = 0 ] || { cp "$T/$tag.out" "$res/"; tail -5 "$T/$tag.out"; die "stage $tag, output kept in $S"; }
    python3 "$here/check_written.py" check "$S/$1" "$2" --manifest "$5" --ratio "$6" "$7" --logs "$res/work_$tag" || die "output of stage $tag, kept in $S"
    python3 "$here/stage_split.py" "$res/$tag.json" | tee -a "$res/split.txt" | tail -1; [ "${PIPESTATUS[0]}" = 0 ] || die "times of stage $tag"; }

arm() {  # arm <name> <pipeline code> <manifest> <low> <high> <changed: yes or no>
    local a="$1" d="$S/$1/runs" m="$3" x="" arrow="-e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2" now new
    export G5_CML_REPO="$2"
    arrow="-e ARROW_DEFAULT_MEMORY_POOL=system $arrow"     # in tables and packaging of all arms, as in the earlier chains
    [ "$6" = no ] || x="-e LD_PRELOAD=$T/writer.so -e ARROW_DEFAULT_MEMORY_POOL=system"
    now="$(gb $(ls -d "$G5_SCRATCH"/chain_window_* "$G5_SCRATCH"/chain_repeat_* "$G5_SCRATCH"/numpy_pages_* 2> /dev/null))"
    new="$(python3 -c 'import json, math, sys; print(math.ceil(sum(json.load(open(sys.argv[1])).values()) / 1e9))' "$m")"
    echo "arm $a: $now GB held on scratch, an estimated $new GB to write, limit $G5_MAX_TOTAL_GB" | tee -a "$res/scratch.txt"
    [ $((now + new)) -le "$G5_MAX_TOTAL_GB" ] || die "arm $a doesn't fit on scratch, nothing written"
    bash "$here/link_runs.sh" "$T/in" "$d" $N || die "links"
    cfg() { python3 "$here/make_config.py" "$1" --runs-dir "$d" --events-per-run $EV --runs $N --out "$res/cfg_${a}_$1.yaml" "${@:2}" > /dev/null || die "config $1"; }
    cfg digi --set threads=4 --set output_sim_with_tracks=false --set output_event_tracks=true --set "event_io_dir=$T/io"
    cfg pandora --set processes=2 --set merge_slices=false --set "work_root=$S/$a/pwork" --set input_name=edm4hep.root \
        --set event_tracks=true --set "event_io_dir=$T/io"
    cfg tables; cfg package
    stage "$a" digi 0-$((N - 1)) $EV "$m" "$4" "$5" "$x"
    stage "$a" pandora 0-$((N - 1)) $EV "$m" "$4" "$5"
    stage "$a" tables 0-$((N - 1)) $EV "$m" "$4" "$5" "$arrow"
    stage "$a" package 0-65 1000 "$m" "$4" "$5" "$arrow"
    [ -z "$dry" ] || return 0
    stamp "check $a"
    inimage python3 "$here/published_rows.py" "$S/$a/parquet" --events $((N * EV)) | sed "s/^/$a: /" | tee -a "$res/rows.txt"; [ "${PIPESTATUS[0]}" = 0 ] || die "events of $a, output kept in $S"
    python3 "$here/sha_tree.py" make "$S/$a/parquet" -o "$res/sha_$a.txt" > /dev/null || die "checksums of $a, output kept in $S"
    inimage python3 "$here/fingerprint.py" make --root "$S/$a" -o "$res/fp_$a.json.gz" --workers 100 "$S/$a/parquet" > "$T/fp" 2>&1 || { tail -3 "$T/fp"; die "fingerprint of $a, output kept in $S"; }
    echo "$a: $(gb "$S/$a") GB written" | tee -a "$res/scratch.txt"; }
same() {  # same <label> <reference list> <list>
    python3 "$here/sha_tree.py" compare "$2" "$3" --expect 660 | sed "s/^/$1: /" | tee -a "$res/identity.txt"; return "${PIPESTATUS[0]}"; }

stamp "Geant4"; geant4 || die "Geant4"
[ -z "$dry" ] || for i in $(seq 1 $((FILES - 1))); do mkdir -p "$T/in/$i"; ln -s ../0/edm4hep.root "$T/in/$i/edm4hep.root"; done
stamp "input in $T/in: $(gb "$T/in") GB"
arm new "$G5_CML_NEW" "$G5_MANIFEST" 0.3 1.05 yes; remove new
arm ref "$G5_CML_REF" "$G5_MANIFEST_REF" 0.3 1.05 no
if [ -z "$dry" ]; then
    same "changed against unchanged stages" "$res/sha_ref.txt" "$res/sha_new.txt" || {
        inimage python3 "$here/fingerprint.py" compare "$res/fp_ref.json.gz" "$res/fp_new.json.gz" --json "$res/cmp.json" | tail -20; die "published files differ, those of ref kept in $S"; }; fi
remove ref
left=$((${G5_LIMIT_S:-9000} - SECONDS)); rc=0
if [ "$left" -lt "${G5_ARM_S:-2100}" ]; then stamp "arm nowindow not started, $left s left"; rc=1
else
    rm -rf "${T:?}/in" "${T:?}/g4"; mkdir "$T/in"
    if [ -n "$dry" ]; then bash "$here/link_runs.sh" "$G5_OLD_RUNS" "$T/in" $FILES; else
        for i in $(seq 0 $((FILES - 1))); do mkdir "$T/in/$i"; cp -L "$G5_OLD_RUNS/$i/edm4hep.root" "$T/in/$i/" & pids[i]=$!; done
        for i in $(seq 0 $((FILES - 1))); do wait "${pids[i]}" || die "copy of input $i"; done
        for i in $(seq 0 $((FILES - 1))); do [ -s "$T/in/$i/edm4hep.root" ] && [ "$(stat -c %s "$T/in/$i/edm4hep.root")" = "$(stat -L -c %s "$G5_OLD_RUNS/$i/edm4hep.root")" ] || die "size of input $i"; done
        inimage python3 "$here/geant4_events.py" "$T/in" --files "$FILES" --events "$EV" || die "events of the old inputs"; fi
    stamp "input in $T/in: $(gb "$T/in") GB"
    arm nowindow "$G5_CML_NEW" "$G5_MANIFEST" 0.97 1.03 yes
    [ -n "$dry" ] || same "files without window against the earlier chain" "$G5_SHA_OLD" "$res/sha_nowindow.txt" || die "published files of nowindow, kept in $S"
    remove nowindow
fi
unlink "$S/owner" && rmdir "$S" || die "$S is not empty"
stamp "job done"; exit $rc
