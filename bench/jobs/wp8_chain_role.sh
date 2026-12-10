#!/usr/bin/env bash
# WP8 step 2: the whole packed chain after Geant4, old against new, on the same golden events. Three nodes of one job:
#   node 0  new: tracking, Pandora, tables and packaging of 64 runs x 1,024 events, one stage after the other
#   node 3  as node 0 with the particle writer of idea R01 preloaded in tracking (G5_R01_PRELOAD)
#   node 1  old: tracking 64 runs x 4 threads, then Pandora 16 runs x 8 slices       (the best packed layouts of
#   node 2  old: tables of 48 runs, then packaging of 17 chunks, on WP3's scratch     bench/chain, jobs 62891067
#           chain (the two parts of the old chain run side by side to fit the limit)  and 62892009)
# New code: G5_CML_NEW, a checkout of ColliderML-Production with image/event_io built in G5_EVENT_IO.
# Column hashes of every table of runs 0-15 and of every published chunk 0-15 are compared with WP3's reference.
# G5_STAGES="tables package" G5_CHAIN_DIR=<scratch chain of an earlier job> repeats only those stages of node 0.
#   node 4  tables and packaging of an earlier chain with the page cache full and after dropping it
# G5_CHAIN_ARMS="0 3": which of these the nodes of the job run (default "0 1 2").
#   wp8_chain_role.sh <result dir>          (G5_DRYRUN=1 G5_NODE=<0|1|2>: no stage is started)
res="${1:?result dir}"; arms=(${G5_CHAIN_ARMS:-0 1 2}); node="${G5_NODE:-${arms[${SLURM_PROCID:-0}]}}"
mkdir -p "/tmp/g5_g4data_$USER" && touch "/tmp/g5_g4data_$USER/.complete"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_CML_REPO:?}" "${G5_CML_NEW:?}" "${G5_EVENT_IO:?}" "${G5_SRC:?}"
here="$G5_REPO_DIR/bench/chain"; mkdir -p "$res"; export PYTHONWARNINGS=ignore
S="${G5_CHAIN_DIR:-$G5_SCRATCH/chain_$SLURM_JOB_ID}"; EV=1024; N=64; MNT="$G5_CML_MOUNTS"
export G5_MOUNTS="$G5_MOUNTS:$G5_CML_MOUNTS"
cfg() { local s="$1" d="$2" o="$3"; shift 3
        python3 "$here/make_config.py" "$s" --runs-dir "$d" --events-per-run $EV --out "$o" "$@" > /dev/null; }
stage() {  # stage <tag> <stage> <runs dir> <units> <concurrency>
    local tag="$1" s="$2" d="$3" u="$4" k="$5" ev=$EV; [ "$s" = package ] && ev=1000
    stamp "stage $tag"
    if [ -n "${G5_DRYRUN:-}" ]; then echo "would run $s units $u, $k at once, config $(wc -l < "$res/cfg_$tag.yaml") lines, $(ls "$d" | wc -l) runs"; return; fi
    python3 "$here/stage.py" "$s" --runs-dir "$d" --config "$res/cfg_$tag.yaml" --units "$u" --concurrency "$k" \
        --events-per-unit $ev --work "$res/work_$tag" --result "$res/$tag.json" --label "$tag" --mounts "$MNT" --podman-extra "${X:-}" \
        | tail -1 | cut -c1-200; stamp "stage $tag rc=${PIPESTATUS[0]}"; }
compare() {  # compare <tag> <root> <reference fingerprint> <dirs...>
    local tag="$1" root="$2" ref="$3"; shift 3
    [ -n "${G5_DRYRUN:-}" ] && { ls -l "$ref" | cut -c1-200; return; }
    inimage python3 "$here/fingerprint.py" make "$@" --root "$root" -o "$res/fp_$tag.json.gz" --workers 100 2>&1 | tail -1
    inimage python3 "$here/fingerprint.py" compare "$ref" "$res/fp_$tag.json.gz" --json "$res/cmp_$tag.json" 2>&1 | tail -6; }
REF="$G5_WORK/../wp3/runs/chain"
case "$node" in
0|3)  export G5_CML_REPO="$G5_CML_NEW"
    # node-local: Gaudi opens its configuration database (SQLite) in the plugin directory, and SQLite cannot lock
    # files on CFS from a compute node ("disk I/O error", all units of job 62936079's first Pandora attempt)
    io="$(mktemp -d "/tmp/g5_event_io.XXXXXX")"; cp -r "$G5_EVENT_IO/." "$io/"; G5_EVENT_IO="$io"; MNT="$MNT:$io"
    A=new; DX=""      # node 3: the same with the particle writer of idea R01 (bench/jobs/r01_writer_build.sh)
    if [ "$node" = 3 ]; then A=r01; DX="-e LD_PRELOAD=${G5_R01_PRELOAD:?}"; [ -f "$G5_R01_PRELOAD" ] || exit 2; fi
    d="$S/$A/runs"; bash "$here/link_runs.sh" "${G5_GOLDEN_RUNS:-$G5_SRC/golden/runs}" "$d" $N
    cfg digi "$d" "$res/cfg_${A}_digi.yaml" --set threads=4 --set output_sim_with_tracks=false \
        --set output_event_tracks=true --set "event_io_dir=$G5_EVENT_IO"
    cfg pandora "$d" "$res/cfg_${A}_pandora.yaml" --set processes=2 --set merge_slices=false --set "work_root=$S/$A/pwork" \
        --set input_name=edm4hep.root --set event_tracks=true --set "event_io_dir=$G5_EVENT_IO"
    cfg tables "$d" "$res/cfg_${A}_tables.yaml"
    cfg package "$d" "$res/cfg_${A}_package.yaml" --set release_events=$((EV * N))
    want() { [[ " ${G5_STAGES:-digi pandora tables package} " = *" $1 "* ]]; }
    X="$DX"
    if want digi; then stage ${A}_digi digi "$d" 0-$((N - 1)) $N; fi
    X=""
    if want pandora; then stage ${A}_pandora pandora "$d" 0-$((N - 1)) $N; fi
    # Arrow: glibc's allocator, which the scripts tell to keep freed memory, and 2 threads instead of one per core
    X="-e ARROW_DEFAULT_MEMORY_POOL=system -e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2"
    if want tables; then stage ${A}_tables tables "$d" 0-$((N - 1)) $N; fi
    # 66 chunks of 1,000 events hold the 65,536 events; the last one holds 536
    if want package; then stage ${A}_package package "$d" 0-65 "${G5_PACKAGE_AT_ONCE:-66}"; fi
    f=(); for i in $(seq 0 15); do for t in calo_cells calo_clusters pfos particles_full generator_particles; do f+=("$d/$i/$t"); done; done
    compare ${A}_tables "$d" "$REF/62886018/fp_tables_ref.json.gz" "${f[@]}"
    # chunks 0-15 hold the same events as the reference; the reference's chunk 16 stops at its 16,384 events
    mkdir -p "$S/$A/same"; for p in "$S/$A/parquet"/*/*; do q="$S/$A/same/${p#$S/$A/}"; mkdir -p "$q"
        for f in "$p"/*.events000* "$p"/*.events001[0-5]*; do [ -f "$f" ] && ln -f "$f" "$q/"; done; done
    compare ${A}_package "$S/$A/same" "$REF/62886018/fp_package_ref.json.gz" "$S/$A/same/parquet" ;;
1)  d="$S/old/runs"; bash "$here/link_runs.sh" "${G5_GOLDEN_RUNS:-$G5_SRC/golden/runs}" "$d" $N
    cfg digi "$d" "$res/cfg_old_digi.yaml" --set threads=4
    cfg pandora "$d" "$res/cfg_old_pandora.yaml" --set processes=8 --set merge_slices=false --set "work_root=$S/old/pwork"
    stage old_digi digi "$d" 0-$((N - 1)) $N
    stage old_pandora pandora "$d" 0-15 16 ;;
2)  d="$S/old2/runs"; bash "$here/link_stage.sh" "$G5_SRC/chain_nm16/runs" "$d" 48
    # the tables of the linked run are replaced, not written through the links
    for i in $(seq 0 47); do for t in calo_cells calo_clusters pfos particles_full generator_particles; do [ ! -L "$d/$i/$t" ] || unlink "$d/$i/$t"; done; done
    cfg tables "$d" "$res/cfg_old_tables.yaml"
    stage old_tables tables "$d" 0-47 48
    cfg package "$G5_SRC/chain_nm16/runs" "$res/cfg_old_package.yaml" --set "parquet_dir=$S/old2/parquet"
    stage old_package package "$G5_SRC/chain_nm16/runs" 0-16 17 ;;
4)  # tables and packaging of an earlier chain (G5_CHAIN_DIR), with the page cache full and after dropping it
    # (it writes the tables and published files of that chain again, about 230 GB, over the existing ones)
    [ "${G5_OVERWRITE_OK:-}" = "$S" ] || { echo "set G5_OVERWRITE_OK=$S to write over that chain's outputs"; exit 2; }
    export G5_CML_REPO="$G5_CML_NEW"; d="$S/new/runs"; X="-e ARROW_DEFAULT_MEMORY_POOL=system -e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2"
    pc() { if [ -n "${G5_DRYRUN:-}" ]; then echo "would $1 the cache of $(ls -d "$d"/* | wc -l) runs"; else python3 "$here/page_cache.py" "$1" "$d"; fi; }
    for t in full_tables drop_tables drop_package full_package; do
        s="${t#*_}"; cfg "$s" "$d" "$res/cfg_$t.yaml" $([ "$s" = package ] && echo --set "release_events=$((EV * N))")
        pc fill; case "$t" in drop_*) pc drop ;; esac
        if [ "$s" = tables ]; then stage $t tables "$d" 0-$((N - 1)) $N; else stage $t package "$d" 0-65 66; fi
    done ;;
esac
stamp "node $node done"
