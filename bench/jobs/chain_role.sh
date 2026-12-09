#!/usr/bin/env bash
# One node of the WP3 chain measurements. Usage: chain_role.sh <role>[+<role>...] <result dir>
# Roles joined with + run one after the other on the node; their fingerprints run after the last stage, so that
# they do not share the node with a measured stage.
#
# Paths: the reference layout writes to CFS, as the v23 production does ($G5_CFS); variants say where they write.
#   $G5_CFS/golden/runs/<w>/edm4hep.root      the golden unit, 16 runs x 1,024 stock events (CFS, as production)
#   $G5_SCRATCH/golden/runs/<w>/edm4hep.root  the same files on Lustre scratch
#
# Roles: see the case statement. A role name is <stage>_<variant>; every role writes <role>.json (stage.py) and,
# where its outputs are to be compared, fp_<role>.json.gz (fingerprint.py) into the result dir.
role="${1:?role}"
res="${2:?result dir}"
# The chain stages do not run Geant4: mark the node's Geant4 data as staged so that node_setup.sh does not spend
# minutes copying it (inimage only needs the directory to exist).
mkdir -p "/tmp/g5_g4data_$USER" && touch "/tmp/g5_g4data_$USER/.complete"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
here="$G5_REPO_DIR/bench/chain"
: "${G5_CFS:=$G5_WORK/cfs}"
mkdir -p "$res"
stamp "role $role, results in $res, commit $G5_GIT_COMMIT"
export PYTHONWARNINGS=ignore
EV=1024

cfg() {  # cfg <stage> <runs dir> <out> [--set k=v ...]
    local s="$1" d="$2" o="$3"; shift 3
    python3 "$here/make_config.py" "$s" --runs-dir "$d" --events-per-run $EV --out "$o" "$@" > /dev/null
}
stage() {  # stage <role tag> <stage> <runs dir> <config> <units> <concurrency> [stage.py options]
    local tag="$1" s="$2" d="$3" c="$4" u="$5" k="$6"; shift 6
    local ev=$EV; [ "$s" = package ] && ev=1000
    stamp "stage $s ($tag): units $u, $k at once, runs $d"
    python3 "$here/stage.py" "$s" --runs-dir "$d" --config "$c" --units "$u" --concurrency "$k" \
        --events-per-unit $ev --work "$res/work_$tag" --result "$res/$tag.json" --label "$tag" "$@" | tail -1
    stamp "stage $s ($tag) rc=${PIPESTATUS[0]}"
}
FPS=()
fp() { FPS+=("$(printf '%q ' "$@")"); }   # deferred to the end of the node's roles
fp_now() {  # fp_now <tag> <base> <dirs...>
    local tag="$1" base="$2"; shift 2
    stamp "fingerprint $tag"
    G5_MOUNTS="$G5_MOUNTS:/global/cfs/cdirs/m4958:/pscratch/sd/d/danieltm" \
        inimage python3 "$here/fingerprint.py" make "$@" --root "$base" -o "$res/fp_$tag.json.gz" --workers 128 2>&1 | tail -3
}
runs_list() { local d="$1" n="$2"; for i in $(seq 0 $((n - 1))); do echo "$d/$i"; done; }
golden_merge() {  # merge runs 4q..4q+3 of the golden unit on this node, copy to CFS, then wait for all 16
    local q="$1" g="$G5_SCRATCH/golden"
    stamp "merge golden runs $((4 * q))-$((4 * q + 3))"
    for w in $(seq $((4 * q)) $((4 * q + 3))); do
        t=$(printf "w%03d" "$w"); mkdir -p "$g/runs/$w" "$G5_CFS/golden/runs/$w"
        ( inimage podio-merge-files --output-file "$g/runs/$w/edm4hep.root" "$g/q0/g4/$t/edm4hep.root" \
            "$g/q1/g4/$t/edm4hep.root" "$g/q2/g4/$t/edm4hep.root" "$g/q3/g4/$t/edm4hep.root" > "$g/runs/$w/merge.log" 2>&1 \
          && cp "$g/runs/$w/edm4hep.root" "$G5_CFS/golden/runs/$w/edm4hep.root" \
          && sha256sum "$g/runs/$w/edm4hep.root" > "$g/runs/$w/sha256.txt" \
          && touch "$G5_CFS/golden/runs/$w/.done" ) &
    done
    wait
    until [ "$(ls "$G5_CFS"/golden/runs/*/.done 2>/dev/null | wc -l)" -ge 16 ]; do sleep 5; done
    stamp "golden merged"
}

IFS='+' read -r -a ROLES <<< "$role"
for role in "${ROLES[@]}"; do
stamp "start $role"
case "$role" in
# ---- phase B: digitisation and tracking ----------------------------------------------------------------------
digi_ref)      # v23 production packing: 16 runs per node, 16 threads each, everything on CFS
    golden_merge 0
    d="$G5_CFS/digi_ref/runs"; bash "$here/link_runs.sh" "$G5_CFS/golden/runs" "$d" 16
    cfg digi "$d" "$res/cfg_digi_ref.yaml"
    stage digi_ref digi "$d" "$res/cfg_digi_ref.yaml" 0-15 16
    fp digi_ref "$d" $(runs_list "$d" 16)
    ;;
digi_rep)      # the reference again, for run-to-run identity and timing noise
    golden_merge 1
    d="$G5_CFS/digi_rep/runs"; bash "$here/link_runs.sh" "$G5_CFS/golden/runs" "$d" 16
    cfg digi "$d" "$res/cfg_digi_rep.yaml"
    stage digi_rep digi "$d" "$res/cfg_digi_rep.yaml" 0-15 16
    fp digi_rep "$d" $(runs_list "$d" 16)
    ;;
digi_scratch)  # one change: inputs and outputs on Lustre scratch instead of CFS
    golden_merge 2
    d="$G5_SCRATCH/digi_scratch/runs"; bash "$here/link_runs.sh" "$G5_SCRATCH/golden/runs" "$d" 16
    cfg digi "$d" "$res/cfg_digi_scratch.yaml"
    stage digi_scratch digi "$d" "$res/cfg_digi_scratch.yaml" 0-15 16
    fp digi_scratch "$d" $(runs_list "$d" 16)
    ;;
digi_c32)      # one change: 32 runs per node (runs 16-31 are replicas with other seeds), 16 threads each, CFS
    golden_merge 3
    d="$G5_CFS/digi_c32/runs"; bash "$here/link_runs.sh" "$G5_CFS/golden/runs" "$d" 32
    cfg digi "$d" "$res/cfg_digi_c32.yaml"
    stage digi_c32 digi "$d" "$res/cfg_digi_c32.yaml" 0-31 32
    fp digi_c32 "$d" $(runs_list "$d" 16)
    ;;
# ---- phase C: Pandora, tables, packaging on the reference tracking outputs -------------------------------------
# The reference chain lives in $G5_CFS/chain_ref/runs: links to digi_ref's outputs, Pandora, tables and the
# packaged parquet written next to them on CFS, as in production. Pandora runs 8 runs per node (v23), so the
# reference takes two nodes (pandora_ref_a, pandora_ref_b), one wave each.
pandora_ref_a|pandora_ref_b|pandora_rep)
    case "$role" in pandora_ref_a) u=0-7; d="$G5_CFS/chain_ref/runs" ;; pandora_ref_b) u=8-15; d="$G5_CFS/chain_ref/runs" ;;
                    pandora_rep) u=0-7; d="$G5_CFS/chain_rep/runs" ;; esac
    [ -d "$d/15" ] || bash "$here/link_stage.sh" "$G5_CFS/digi_ref/runs" "$d" 16
    cfg pandora "$d" "$res/cfg_$role.yaml" --set work_root="$G5_SCRATCH/pwork/$role"
    stage "$role" pandora "$d" "$res/cfg_$role.yaml" "$u" 8
    a="${u%-*}"; b="${u#*-}"
    fp "$role" "$d" $(for i in $(seq $a $b); do echo "$d/$i/reco_edm4hep.root"; done)
    ;;
pandora_nomerge)  # one change: merge_slices false; the slices stay as reco_parts/ and the tables read them
    d="$G5_CFS/chain_nomerge/runs"; bash "$here/link_stage.sh" "$G5_CFS/digi_ref/runs" "$d" 16
    cfg pandora "$d" "$res/cfg_$role.yaml" --set work_root="$G5_SCRATCH/pwork/$role" --set merge_slices=false
    stage "$role" pandora "$d" "$res/cfg_$role.yaml" 0-7 8
    cfg tables "$d" "$res/cfg_tables_nomerge.yaml"
    stage tables_nomerge tables "$d" "$res/cfg_tables_nomerge.yaml" 0-7 8
    fp tables_nomerge "$d" $(for i in $(seq 0 7); do for t in calo_cells calo_clusters pfos particles_full generator_particles; do echo "$d/$i/$t"; done; done)
    ;;
tables_ref)       # after both Pandora halves: tables of all 16 runs at once (v23: 16 per node), then packaging
    d="$G5_CFS/chain_ref/runs"
    until [ -f "$res/pandora_ref_a.json" ] && [ -f "$res/pandora_ref_b.json" ]; do sleep 10; done
    cfg tables "$d" "$res/cfg_tables_ref.yaml"
    stage tables_ref tables "$d" "$res/cfg_tables_ref.yaml" 0-15 16
    cfg package "$d" "$res/cfg_package_ref.yaml"
    stage package_ref package "$d" "$res/cfg_package_ref.yaml" 0-16 17
    fp tables_ref "$d" $(for i in $(seq 0 15); do for t in calo_cells calo_clusters pfos particles_full generator_particles; do echo "$d/$i/$t"; done; done)
    fp package_ref "$G5_CFS/chain_ref" "$G5_CFS/chain_ref/parquet"
    ;;
fp4_digi_*)  # fingerprints of runs 0-3 of a tracking pool on CFS (reading a whole pool back from CFS does not fit a debug window)
    t="${role#fp4_}"; d="$G5_CFS/$t/runs"
    fp "${t}_runs0-3" "$d" $(runs_list "$d" 4)
    ;;
fp_digi_*)  # fingerprints of a tracking pool whose job ended first
    t="${role#fp_}"
    case "$t" in digi_scratch) d="$G5_SCRATCH/digi_scratch/runs" ;; *) d="$G5_CFS/$t/runs" ;; esac
    [ -f "$res/fp_$t.json.gz" ] || fp "$t" "$d" $(runs_list "$d" 16)
    ;;
tables_c*_scratch)  # tables packing on scratch: on the unmerged scratch Pandora outputs of pandora_nm_scratch
    n="${role#tables_c}"; n="${n%_scratch}"
    d="$G5_SCRATCH/$role/runs"; rm -rf "$d"; bash "$here/link_stage.sh" "$G5_SCRATCH/chain_nm16/runs" "$d" "$n"
    for i in $(seq 0 $((n - 1))); do rm -f "$d/$i"/{calo_cells,calo_clusters,pfos,particles_full,generator_particles}; done
    cfg tables "$d" "$res/cfg_$role.yaml"
    stage "$role" tables "$d" "$res/cfg_$role.yaml" 0-$((n - 1)) "$n"
    fp "$role" "$d" $(for i in $(seq 0 15); do for t in calo_cells calo_clusters pfos particles_full generator_particles; do echo "$d/$i/$t"; done; done)
    ;;
package_c17_scratch)  # packaging of the scratch chain (tables of tables_nm16_scratch), output on scratch
    d="$G5_SCRATCH/chain_nm16/runs"; o="$G5_SCRATCH/$role"; rm -rf "$o"; mkdir -p "$o"
    cfg package "$d" "$res/cfg_$role.yaml" --set parquet_dir="$o/parquet"
    stage "$role" package "$d" "$res/cfg_$role.yaml" 0-16 17
    fp "$role" "$o" "$o/parquet"
    ;;
package_c33)   # packaging of 32 runs (tables_c32: the 16 reference runs and 16 replicas), 33 chunks at once
    d="$G5_CFS/tables_c32/runs"; o="$G5_CFS/$role"; rm -rf "$o"; mkdir -p "$o"
    cfg package "$d" "$res/cfg_$role.yaml" --set parquet_dir="$o/parquet" --set release_events=32768
    stage "$role" package "$d" "$res/cfg_$role.yaml" 0-32 33
    fp "$role" "$o" "$o/parquet"
    ;;
tables_nm16)   # tables on the unmerged 16 x 8-slice Pandora outputs of pandora_nm_c16s8 (a rerun of the tables only)
    d="$G5_CFS/chain_nm16/runs"
    for i in $(seq 0 15); do rm -rf "$d/$i"/{calo_cells,calo_clusters,pfos,particles_full,generator_particles}; done
    cfg tables "$d" "$res/cfg_$role.yaml"
    stage "$role" tables "$d" "$res/cfg_$role.yaml" 0-15 16
    fp "$role" "$d" $(for i in $(seq 0 15); do for t in calo_cells calo_clusters pfos particles_full generator_particles; do echo "$d/$i/$t"; done; done)
    ;;
package_c17|package_c17_1c)  # packaging of the reference tables, 17 chunks at once, into its own parquet directory
    d="$G5_CFS/chain_ref/runs"; o="$G5_CFS/$role"; rm -rf "$o"; mkdir -p "$o"
    cfg package "$d" "$res/cfg_$role.yaml" --set parquet_dir="$o/parquet"
    extra=(); [[ "$role" == *_1c ]] && extra=(--one-container)
    stage "$role" package "$d" "$res/cfg_$role.yaml" 0-16 17 "${extra[@]}"
    fp "$role" "$o" "$o/parquet"
    ;;
tables_c*)     # tables packing point: tables_c<runs per node>, on the merged reference Pandora outputs (runs 16+ replicas)
    n="${role#tables_c}"
    d="$G5_CFS/$role/runs"; rm -rf "$d"; bash "$here/link_stage.sh" "$G5_CFS/chain_ref/runs" "$d" "$n"
    for i in $(seq 0 $((n - 1))); do rm -f "$d/$i"/{calo_cells,calo_clusters,pfos,particles_full,generator_particles}; done
    cfg tables "$d" "$res/cfg_$role.yaml"
    stage "$role" tables "$d" "$res/cfg_$role.yaml" 0-$((n - 1)) "$n"
    fp "$role" "$d" $(for i in $(seq 0 15); do for t in calo_cells calo_clusters pfos particles_full generator_particles; do echo "$d/$i/$t"; done; done)
    ;;
pandora_nm_c16s8)  # Pandora without the merge, 16 runs per node with 8 slices each (128 processes, as the reference)
    d="$G5_CFS/chain_nm16/runs"; rm -rf "$d"; bash "$here/link_stage.sh" "$G5_CFS/digi_ref/runs" "$d" 16
    cfg pandora "$d" "$res/cfg_$role.yaml" --set work_root="$G5_SCRATCH/pwork/$role" --set merge_slices=false --set processes=8
    stage "$role" pandora "$d" "$res/cfg_$role.yaml" 0-15 16
    cfg tables "$d" "$res/cfg_tables_nm16.yaml"
    stage tables_nm16 tables "$d" "$res/cfg_tables_nm16.yaml" 0-15 16
    fp tables_nm16 "$d" $(for i in $(seq 0 15); do for t in calo_cells calo_clusters pfos particles_full generator_particles; do echo "$d/$i/$t"; done; done)
    ;;
pandora_nm_scratch)  # Pandora without the merge, 16 runs x 8 slices, on the scratch tracking outputs (digi_scratch), then the
                     # tables of those runs, 16 at once, all on scratch: tables_nm16_scratch differs from tables_nm16 in
                     # the file system only
    d="$G5_SCRATCH/chain_nm16/runs"; rm -rf "$d"; bash "$here/link_stage.sh" "$G5_SCRATCH/digi_scratch/runs" "$d" 16
    cfg pandora "$d" "$res/cfg_$role.yaml" --set work_root="$G5_SCRATCH/pwork/$role" --set merge_slices=false --set processes=8
    stage "$role" pandora "$d" "$res/cfg_$role.yaml" 0-15 16
    cfg tables "$d" "$res/cfg_tables_nm16_scratch.yaml"
    stage tables_nm16_scratch tables "$d" "$res/cfg_tables_nm16_scratch.yaml" 0-15 16
    fp tables_nm16_scratch "$d" $(for i in $(seq 0 15); do for t in calo_cells calo_clusters pfos particles_full generator_particles; do echo "$d/$i/$t"; done; done)
    ;;
pandora_nm_cfswork)  # one change from pandora_nomerge: the slices are written inside the run directory (CFS), so
                     # keeping them as reco_parts/ is a rename and not a copy from scratch
    d="$G5_CFS/chain_nmcfs/runs"; rm -rf "$d"; bash "$here/link_stage.sh" "$G5_CFS/digi_ref/runs" "$d" 16
    cfg pandora "$d" "$res/cfg_$role.yaml" --set work_root=null --set merge_slices=false
    stage "$role" pandora "$d" "$res/cfg_$role.yaml" 0-7 8
    ;;
digi_c*_1c)    # one container per node for all runs of the node: digi_c<runs>t<threads>_1c
    spec="${role#digi_c}"; spec="${spec%_1c}"; n="${spec%%t*}"; t="${spec#*t}"
    d="$G5_CFS/$role/runs"; g="$G5_CFS/golden/runs"
    rm -rf "$d"; bash "$here/link_runs.sh" "$g" "$d" "$n"
    cfg digi "$d" "$res/cfg_$role.yaml" --set threads="$t"
    stage "$role" digi "$d" "$res/cfg_$role.yaml" 0-$((n - 1)) "$n" --one-container
    fp "$role" "$d" $(runs_list "$d" 16)
    ;;
digi_c*t*)     # generic packing point: digi_c<runs per node>t<threads per run>[_scratch], runs 16+ are replicas
    spec="${role#digi_c}"; n="${spec%%t*}"; rest="${spec#*t}"; t="${rest%%_*}"
    if [[ "$role" == *_scratch ]]; then d="$G5_SCRATCH/$role/runs"; g="$G5_SCRATCH/golden/runs"
    else d="$G5_CFS/$role/runs"; g="$G5_CFS/golden/runs"; fi
    rm -rf "$d"; bash "$here/link_runs.sh" "$g" "$d" "$n"
    cfg digi "$d" "$res/cfg_$role.yaml" --set threads="$t"
    stage "$role" digi "$d" "$res/cfg_$role.yaml" 0-$((n - 1)) "$n"
    fp "$role" "$d" $(runs_list "$d" 16)
    ;;
fp_pandora_ref|fp_pandora_rep)  # fingerprints of the merged Pandora outputs
    t="chain_${role#fp_pandora_}"; d="$G5_CFS/$t/runs"; n=16; [ "$t" = chain_rep ] && n=8
    fp "pandora_${role#fp_pandora_}" "$d" $(for i in $(seq 0 $((n - 1))); do echo "$d/$i/reco_edm4hep.root"; done)
    ;;
*)
    echo "unknown role $role"; exit 2 ;;
esac
stamp "stages of $role done"
done
for f in "${FPS[@]}"; do eval "fp_now $f"; done
stamp "roles ${ROLES[*]} done"
