#!/usr/bin/env bash
# R01 (idea register): the price of the ACTS particle writer of the tracking stage. Three nodes of one job,
# one arm per node.
#   r01_role.sh <arm> <result dir>
# The 16 golden runs (1,024 events each, on scratch) are tracked at the v23 layout, 16 runs x 16 threads, in
# three arms that differ in the particle output only:
#   cur      the v23 configuration: RootParticleWriter with helix parameters, which propagates every charged
#            particle to the perigee under the writer's lock
#   nohelix  write_helix_parameters false: the same ROOT writer without the propagation (the perigee columns
#            that the later stages read are then not filled)
#   fix      the v23 configuration with the perigees computed before the writer takes its lock
#            (stack/patches/acts/particle-writer-perigee-outside-lock.patch), as a library to preload
#            (G5_R01_PRELOAD, made by bench/jobs/r01_writer_build.sh)
#   none     output_particles_root false: no particles.root (the bound for any writer)
# The cur node also runs Pandora (16 runs x 8 slices, without the merge). Every node then runs the tables and
# packaging of its arm, the other two on links to cur's Pandora outputs, to record what the later stages do
# without the perigees. Fingerprints of every arm's outputs at the end, without the Geant4 input and the large
# EDM4hep files that tracking and Pandora write (sim_with_tracks.root, reco_parts/).
# G5_R01_PANDORA=<runs dir>: Pandora outputs of an earlier job for the arms other than cur (default: cur of this job).
arm="${1:?arm}"; res="${2:?result dir}/r01"
mkdir -p "/tmp/g5_g4data_$USER" && touch "/tmp/g5_g4data_$USER/.complete"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_CML_REPO:?}" "${G5_CML_SETUP:?}" "${G5_CML_MOUNTS:?}"
here="$G5_REPO_DIR/bench/chain"
gold="${G5_R01_GOLDEN:-$G5_SCRATCH/../geant5_wp3/golden/runs}"
base="$G5_SCRATCH/$SLURM_JOB_ID/r01"
mkdir -p "$res"
export PYTHONWARNINGS=ignore
export G5_MOUNTS="$G5_MOUNTS:$G5_CML_MOUNTS"
EV=1024; EXTRA=""
cfg() { local s="$1" d="$2" o="$3"; shift 3; python3 "$here/make_config.py" "$s" --runs-dir "$d" --events-per-run $EV --out "$o" "$@" > /dev/null; }
stage() {  # stage <tag> <stage> <runs dir> <config> <units> <concurrency>
    local tag="$1" s="$2" d="$3" c="$4" u="$5" k="$6"
    local ev=$EV; [ "$s" = package ] && ev=1000
    stamp "stage $s ($tag)"
    python3 "$here/stage.py" "$s" --runs-dir "$d" --config "$c" --units "$u" --concurrency "$k" \
        --events-per-unit $ev --work "$res/work_$tag" --result "$res/$tag.json" --label "$tag" --podman-extra "$EXTRA" | tail -1
}
digi() {  # digi <arm> [--set ...]
    local arm="$1"; shift
    local d="$base/$arm/runs"
    bash "$here/link_runs.sh" "$gold" "$d" 16
    cfg digi "$d" "$res/cfg_digi_$arm.yaml" "$@"
    stage "digi_$arm" digi "$d" "$res/cfg_digi_$arm.yaml" 0-15 16
}
later() {  # later <arm>: tables and packaging on the arm's tracking outputs and cur's Pandora outputs
    local arm="$1" d="$base/$arm/runs"
    if [ "$arm" != cur ]; then
        [ -n "${G5_R01_PANDORA:-}" ] || until [ -f "$res/pandora_cur.json" ]; do sleep 10; done
        for i in $(seq 0 15); do ln -sfn "${G5_R01_PANDORA:-$base/cur/runs}/$i/reco_parts" "$d/$i/reco_parts"; done
    fi
    cfg tables "$d" "$res/cfg_tables_$arm.yaml"
    stage "tables_$arm" tables "$d" "$res/cfg_tables_$arm.yaml" 0-15 16
    cfg package "$d" "$res/cfg_package_$arm.yaml"
    stage "package_$arm" package "$d" "$res/cfg_package_$arm.yaml" 0-16 17
}
fingerprint() {  # fingerprint <arm>
    local arm="$1" d="$base/$arm/runs" f
    local files=()
    for i in $(seq 0 15); do
        for f in "$d/$i"/*; do
            case "$(basename "$f")" in edm4hep.root|sim_with_tracks.root|reco_parts|reco_edm4hep.root|*.json|*.log|*.txt|timing.csv) continue ;; esac
            files+=("$f")
        done
    done
    inimage python3 "$here/fingerprint.py" make "${files[@]}" $([ -d "$base/$arm/parquet" ] && echo "$base/$arm/parquet") \
        --root "$base/$arm" -o "$res/fp_$arm.json.gz" --workers 128 2>&1 | tail -2
}
case "$arm" in
cur)     digi cur ;;
fix)     EXTRA="-e LD_PRELOAD=${G5_R01_PRELOAD:?}"; digi fix; EXTRA="" ;;
nohelix) digi nohelix --set write_helix_parameters=false ;;
none)    digi none --set output_particles_root=false ;;
cur-*x*|fix-*x*)
    # Tracking only, at another layout: <cur|fix>-<runs>x<threads per run>; runs 16 and above are replicas with other
    # digitisation seeds. The fingerprints cover runs 0 to 15, for comparison with the 16 x 16 layout.
    [[ "$arm" = fix-* ]] && EXTRA="-e LD_PRELOAD=${G5_R01_PRELOAD:?}"
    lay="${arm#*-}"; n="${lay%x*}"; d="$base/$arm/runs"
    bash "$here/link_runs.sh" "$gold" "$d" "$n"
    cfg digi "$d" "$res/cfg_digi_$arm.yaml" --set threads="${lay#*x}"
    stage "digi_$arm" digi "$d" "$res/cfg_digi_$arm.yaml" 0-$((n - 1)) "$n"
    fingerprint "$arm"
    stamp "r01 $arm done"; exit 0 ;;
*)       echo "unknown arm $arm"; exit 2 ;;
esac
if [ "$arm" = cur ]; then
    d="$base/cur/runs"
    cfg pandora "$d" "$res/cfg_pandora_cur.yaml" --set work_root="$base/pwork" --set merge_slices=false --set processes=8
    stage pandora_cur pandora "$d" "$res/cfg_pandora_cur.yaml" 0-15 16
fi
later "$arm"
fingerprint "$arm"
stamp "r01 $arm done"
