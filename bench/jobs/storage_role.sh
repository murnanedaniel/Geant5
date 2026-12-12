#!/usr/bin/env bash
# Size of the published set with the options of decisions 0011 and 0012, and a lossless compact copy of it. One node:
#   1. Geant4 with the official options (limit, rule for open hits, readout window, electron drop; build, plugin and steering of the
#      83.6 runs), 16 processes of 1,024 events, files kept in the node's /tmp. The steering and bench.py come from G5_G4_TREE.
#   2. the changed stages after Geant4: 64 runs of 1,024 events, four runs per file, output on scratch (arm new)
#   3. packaging a second time from the same run tables with zstd instead of Snappy (only the packaging config changes)
#   4. sizes of every file (manifest_new.json), then the intermediate run files are removed
#   5. a compact copy of all published files (bench/chain/compact_copy.py), checked column by column, and with fingerprints
# Everything this job wrote on scratch is removed at the end, if the checks passed; otherwise it is kept and the job stops.
#   storage_role.sh <result dir>     (a role of bench/jobs/wp8_job.sh)   G5_DRYRUN=1: one Geant4 event, then configurations only
res="${1:?result dir}"; mkdir -p "$res"; dry="${G5_DRYRUN:-}"
[ -z "$dry" ] || export G5_NO_G4DATA=1
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
[ -z "$dry" ] || export G5_G4DATA="$(realpath "$G5_G4DATA_SRC")"
: "${G5_CML_NEW:?}" "${G5_EVENT_IO:?}" "${G5_WRITER_LIB:?}" "${G5_MAX_TOTAL_GB:?}" "${G5_MANIFEST:?}" "${T_TAR:?}" "${G5_PLUGIN_PATH:?}" "${G5_INPUT:?}" "${G5_G4_TREE:?}"
export PYTHONWARNINGS=ignore; here="$G5_REPO_DIR/bench/chain"; EV=1024; N=64; FILES=16; LEVEL="${G5_ZSTD_LEVEL:-9}"
S="$G5_SCRATCH/storage_${SLURM_JOB_ID:-dry}"
die() { stamp "FAILED: $*"; exit 1; }
for o in "$G5_SCRATCH"/storage_* "$G5_SCRATCH"/chain_window_* "$G5_SCRATCH"/chain_repeat_*; do [ ! -e "$o" ] || die "output of another job is there: $o"; done
for f in "$G5_MANIFEST" "$G5_WRITER_LIB" "$T_TAR" "$G5_G4_TREE/COMMIT"; do [ -s "$f" ] || die "no $f"; done
T="$(mktemp -d "${G5_TMP:-/tmp}/g5storage.XXXXXX")" || die "mktemp"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/io" "$T/in"; cp -r "$G5_EVENT_IO/." "$T/io/" || die "event_io"; cp "$G5_WRITER_LIB" "$T/writer.so" || die "writer"
MNT="$G5_CML_MOUNTS:$T"; export G5_MOUNTS="$G5_MOUNTS:$G5_CML_MOUNTS:$T"
git -C "$G5_CML_NEW" log -1 --format='pipeline code: %H %s' > "$res/code.txt"; git -C "$G5_CML_NEW" status --porcelain -uno >> "$res/code.txt"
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
held() {  # GB of the job output under G5_SCRATCH that the limit covers (these job families; other files there are not counted)
    local d=(); for x in "$G5_SCRATCH"/storage_* "$G5_SCRATCH"/chain_window_* "$G5_SCRATCH"/chain_repeat_* "$G5_SCRATCH"/compact_probe_*; do [ ! -e "$x" ] || d+=("$x"); done
    gb "${d[@]}"; }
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
        --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui '--steering-arg=/run/eventModulo~1' \
        --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 \
        --keep-output --label "input of storage_role" > "$res/geant4.log" 2>&1 || { tail -5 "$res/geant4.log"; exit 1; }
    (cd "$T/g4" && grep -HE "G5_(WINDOW|READOUT|NULLFIELD|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|EM_DROP|LIBS|DDSIM_DONE)" w*/log.txt) | cut -c1-300 > "$res/geant4_options.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/geant4.json" || exit 1
    for m in "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "G5_WINDOW limit_ns=25.5 " "G5_WINDOW_FINISH rule=2 " "G5_READOUT window_ns=25 " "G5_EM_DROP any_MeV=0,0,0,0 deep_MeV=0.3,0.3,0.3,0.3 factor=1 on=1" \
             "G5_CONSTANT_FIELD region" "G5_ZERO_FIELD mode=on" "G5_ELECTRON_MANAGER e- mode=lean" "G5_SLAB_WALK gamma" "G5_SLAB_WALK neutron"; do
        for i in $(seq 0 $((procs - 1))); do w="w$(printf %03d "$i")/log.txt:"
            grep -F "$w" "$res/geant4_options.txt" | grep -F "$m" > /dev/null || { echo "not in the log of worker $i: $m"; exit 1; }; done; done
    for i in $(seq 0 $((procs - 1))); do
        f="$T/g4/w$(printf %03d "$i")/edm4hep.root"; [ -s "$f" ] || { echo "no $f"; exit 1; }
        mkdir -p "$T/in/$i"; mv "$f" "$T/in/$i/edm4hep.root" || exit 1; done
    inimage python3 "$here/geant4_events.py" "$T/in" --files "$procs" --events "$ev" | tee -a "$res/code.txt" || exit 1
)

stage() {  # stage <arm> <stage> <units> <events per unit> <manifest> <low> <high> [podman options]
    local tag="$1_$2" d="$S/$1/runs" n rc; n=$((${3#0-} + 1)); stamp "stage $tag"
    if [ -n "$dry" ]; then echo "would run $n units of $4 events, podman options: ${8:-none}; $(wc -l < "$res/cfg_$tag.yaml") config lines"; return; fi
    grep -E "^(MemFree|Cached|Shmem):" /proc/meminfo | sed "s/^/before $tag: /" >> "$res/memory.txt"
    local tot=(); [ "$2" != package ] || tot=(--events-total $((N * EV)))
    python3 "$here/stage.py" "$2" --runs-dir "$d" --config "$res/cfg_$tag.yaml" --units "$3" --concurrency "$n" --events-per-unit "$4" "${tot[@]}" \
        --work "$res/work_$tag" --result "$res/$tag.json" --label "$tag" --mounts "$MNT" --podman-extra "${8:-}" > "$T/$tag.out" 2>&1
    rc=$?; [ $rc = 0 ] || { cp "$T/$tag.out" "$res/"; tail -5 "$T/$tag.out"; die "stage $tag, output kept in $S"; }
    python3 "$here/check_written.py" check "$S/$1" "$2" --manifest "$5" --ratio "$6" "$7" --logs "$res/work_$tag" || die "output of stage $tag, kept in $S"
    python3 "$here/stage_split.py" "$res/$tag.json" | tee -a "$res/split.txt" | tail -1 || die "times of stage $tag"; }

arm() {  # arm <name> <pipeline code> <manifest> <low> <high> <changed: yes or no>
    local a="$1" d="$S/$1/runs" m="$3" x="" arrow="-e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2" now new
    export G5_CML_REPO="$2"
    arrow="-e ARROW_DEFAULT_MEMORY_POOL=system $arrow"     # in tables and packaging of all arms, as in the earlier chains
    [ "$6" = no ] || x="-e LD_PRELOAD=$T/writer.so -e ARROW_DEFAULT_MEMORY_POOL=system"
    now="$(held)"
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
    inimage python3 "$here/published_rows.py" "$S/$a/parquet" --events $((N * EV)) | sed "s/^/$a: /" | tee -a "$res/rows.txt" || die "events of $a, output kept in $S"
    python3 "$here/sha_tree.py" make "$S/$a/parquet" -o "$res/sha_$a.txt" > /dev/null || die "checksums of $a, output kept in $S"
    inimage python3 "$here/fingerprint.py" make --root "$S/$a" -o "$res/fp_$a.json.gz" --workers 100 "$S/$a/parquet" > "$T/fp" 2>&1 || { tail -3 "$T/fp"; die "fingerprint of $a, output kept in $S"; }
    echo "$a: $(gb "$S/$a") GB written" | tee -a "$res/scratch.txt"; }

stamp "Geant4"; geant4 || die "Geant4"
[ -z "$dry" ] || for i in $(seq 1 $((FILES - 1))); do mkdir -p "$T/in/$i"; ln -s ../0/edm4hep.root "$T/in/$i/edm4hep.root"; done
stamp "input in $T/in: $(gb "$T/in") GB"; ls -l "$T"/in/*/edm4hep.root > "$res/geant4_files.txt"
arm new "$G5_CML_NEW" "$G5_MANIFEST" 0.3 1.05 yes
zs=""; [ "${G5_SKIP_ZSTD:-0}" != 1 ] || zs=1   # G5_SKIP_ZSTD=1: no second packaging with zstd
[ -n "$zs" ] || python3 "$here/make_config.py" package --runs-dir "$S/new/runs" --events-per-run $EV --runs $N --out "$res/cfg_new_package_zstd.yaml" \
    --set compression=zstd --set "parquet_dir=$S/new/parquet_zstd" > /dev/null || die "config package_zstd"
[ -n "$zs" ] || stamp "stage new_package_zstd"
# the second packaging writes about as much as the first: check the limit again before it
[ -n "$dry$zs" ] || { now="$(held)"; pub="$(gb "$S/new/parquet")"; echo "before the zstd packaging: $now GB held, about $pub GB to write, limit $G5_MAX_TOTAL_GB" | tee -a "$res/scratch.txt"
    [ $((now + pub)) -le "$G5_MAX_TOTAL_GB" ] || die "the zstd packaging doesn't fit on scratch, kept in $S"; }
if [ -z "$dry" ]; then
  if [ -z "$zs" ]; then
    python3 "$here/stage.py" package --runs-dir "$S/new/runs" --config "$res/cfg_new_package_zstd.yaml" --units 0-65 --concurrency 66 --events-per-unit 1000 --events-total $((N * EV)) \
        --work "$res/work_new_package_zstd" --result "$res/new_package_zstd.json" --label new_package_zstd --mounts "$MNT" \
        --podman-extra "-e ARROW_DEFAULT_MEMORY_POOL=system -e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2" > "$T/zstd.out" 2>&1 || { cp "$T/zstd.out" "$res/"; die "packaging with zstd"; }
    python3 "$here/stage_split.py" "$res/new_package_zstd.json" | tee -a "$res/split.txt" | tail -1 || die "times of the zstd packaging"
  fi
    python3 "$here/check_written.py" manifest "$S/new" -o "$res/manifest_new.json" || die "manifest"
  if [ -z "$zs" ]; then
    python3 - "$S/new/parquet_zstd" > "$res/sizes_zstd.json" <<'P' || die "sizes of the zstd packaging"
import json, os, sys
print(json.dumps({os.path.relpath(os.path.join(r, f), sys.argv[1]): os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(sys.argv[1]) for f in fs}, indent=0, sort_keys=True))
P
    inimage python3 "$here/published_rows.py" "$S/new/parquet_zstd" --events $((N * EV)) | sed "s/^/zstd: /" | tee -a "$res/rows.txt" || die "events of the zstd packaging, kept in $S"
    inimage python3 "$here/fingerprint.py" make --root "$S/new/parquet_zstd" -o "$res/fp_zstd.json.gz" --workers 100 "$S/new/parquet_zstd" > "$T/fp" 2>&1 || { tail -3 "$T/fp"; die "fingerprint zstd"; }
  fi
    inimage python3 "$here/fingerprint.py" make --root "$S/new/parquet" -o "$res/fp_published.json.gz" --workers 100 "$S/new/parquet" > "$T/fp" 2>&1 || { tail -3 "$T/fp"; die "fingerprint published"; }
  if [ -z "$zs" ]; then
    inimage python3 "$here/fingerprint.py" compare "$res/fp_published.json.gz" "$res/fp_zstd.json.gz" --json "$res/cmp_zstd.json" | tail -1 | sed "s/^/zstd packaging against published: /" | tee -a "$res/identity.txt" || die "fingerprint compare zstd"
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); sys.exit(not r["identical"])' "$res/cmp_zstd.json" || die "zstd packaging differs, kept in $S"
    remove new/parquet_zstd
  fi
    remove new/runs; remove new/pwork
    now="$(held)"; pub="$(gb "$S/new/parquet")"; echo "before the compact copy: $now GB held, at most $pub GB to write, limit $G5_MAX_TOTAL_GB" | tee -a "$res/scratch.txt"
    [ $((now + pub)) -le "$G5_MAX_TOTAL_GB" ] || die "the compact copy doesn't fit, kept in $S"
    stamp "compact copy, zstd level $LEVEL"
    inimage python3 "$here/compact_copy.py" "$S/new/parquet" "$S/new/compact" --result "$res/compact.json" --events $((N * EV)) --procs 32 --level "$LEVEL" ${G5_COMPACT_CHOOSE:+--choose} | tee -a "$res/identity.txt" \
        || die "compact copy, kept in $S"
    inimage python3 "$here/fingerprint.py" make --root "$S/new/compact" -o "$res/fp_compact.json.gz" --workers 100 "$S/new/compact" > "$T/fp" 2>&1 || { tail -3 "$T/fp"; die "fingerprint compact"; }
    inimage python3 "$here/fingerprint.py" compare "$res/fp_published.json.gz" "$res/fp_compact.json.gz" --json "$res/cmp_compact.json" | tail -1 | sed "s/^/compact copy against published: /" | tee -a "$res/identity.txt" || die "fingerprint compare compact"
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); sys.exit(not r["identical"])' "$res/cmp_compact.json" || die "compact copy differs, kept in $S"
    echo "after the checks: $(gb "$S") GB" | tee -a "$res/scratch.txt"
fi
remove new
unlink "$S/owner" && rmdir "$S" || die "$S is not empty"
stamp "job done"
