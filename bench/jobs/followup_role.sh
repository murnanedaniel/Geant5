#!/usr/bin/env bash
# One node of the follow-up job. Usage: followup_role.sh <role> <result dir>
#   profile     perf profile, then Geant4 and DD4hep from source with a bit-identity check each
#   generation  event generation cost, one production-size MadGraph run on the whole node
#   crosscheck  the layout and input of the imported ledger row, on the pinned image
role="${1:?role}"
res="${2:?result dir}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/$role"
mkdir -p "$res" "$scr"
cd "$scr"
stamp "role $role, results in $res, commit $G5_GIT_COMMIT"
gate="$G5_REPO_DIR/bench/gate"
src="${G5_SOURCES:-$G5_WORK/cache/src}"

# 16 golden events, 8 threads, seed 1001: the run every build is compared on.
check_run() {
    local tag="$1"
    inimage python3 "$G5_REPO_DIR/stack/ddsim_golden.py" --input "$G5_INPUT" --output "$scr/$tag/edm4hep.root" \
        --events 16 --threads 8 --seed 1001 --bench-json "$scr/$tag/bench.json" > "$scr/$tag.log" 2>&1
    grep -E "G5_DDSIM_DONE|G5_LIBS" "$scr/$tag.log"
    inimage python3 "$gate/bitwise.py" fingerprint "$scr/$tag/edm4hep.root" -o "$res/fingerprint_$tag.json"
    cp "$scr/$tag/bench.json" "$res/plugin_$tag.json"
    grep -E "G5_LIBS" "$scr/$tag.log" > "$res/libs_$tag.txt"
    rm -f "$scr/$tag/edm4hep.root"
}

case "$role" in
profile)
    export G5_G4_SOURCE="$src/geant4-v11.3.2"
    bash "$G5_REPO_DIR/bench/perf_profile.sh" "$res" 16 2
    stamp "reference run on the image build"
    mkdir -p "$scr/stock" && check_run stock
    stamp "Geant4 from source"
    t0=$(date +%s)
    G5_MOUNTS="$G5_MOUNTS:$src" inimage "$G5_REPO_DIR/stack/build_geant4.sh" "$src/geant4-v11.3.2" /tmp/g5build/geant4 \
        /tmp/g5install/geant4-11.3.2-stock > "$res/build_geant4.log" 2>&1
    echo "build_geant4 rc=$? wall_s=$(( $(date +%s) - t0 ))" | tee "$res/build_geant4.status"
    export G5_G4_PREFIX=/tmp/g5install/geant4-11.3.2-stock
    mkdir -p "$scr/g4src" && check_run g4src
    inimage python3 "$gate/bitwise.py" compare "$res/fingerprint_stock.json" "$res/fingerprint_g4src.json" \
        --json "$res/bitwise_stock_vs_g4src.json" | tail -1
    stamp "DD4hep from source"
    t0=$(date +%s)
    G5_MOUNTS="$G5_MOUNTS:$src" inimage "$G5_REPO_DIR/stack/build_dd4hep.sh" "$src/DD4hep" /tmp/g5build/dd4hep \
        /tmp/g5install/dd4hep-a3fdbc43-g4src > "$res/build_dd4hep.log" 2>&1
    echo "build_dd4hep rc=$? wall_s=$(( $(date +%s) - t0 ))" | tee "$res/build_dd4hep.status"
    export G5_DD4HEP_PREFIX=/tmp/g5install/dd4hep-a3fdbc43-g4src
    mkdir -p "$scr/dd4hepsrc" && check_run dd4hepsrc
    inimage python3 "$gate/bitwise.py" compare "$res/fingerprint_stock.json" "$res/fingerprint_dd4hepsrc.json" \
        --json "$res/bitwise_stock_vs_dd4hepsrc.json" | tail -1
    # The installs are node-local (fast to write). Keep them as one tar file.
    mkdir -p "$G5_SCRATCH/install" && tar -cf "$G5_SCRATCH/install/from_source_${SLURM_JOB_ID:-nojob}.tar" -C /tmp g5install
    ;;
generation)
    bash "$G5_REPO_DIR/bench/generation/gen_ttbar_release1.sh" \
        "${G5_GEN_TARBALL:?set G5_GEN_TARBALL to the compiled MadGraph process tarball}" \
        "$scr/mg" "$res/generation.json" "${G5_GEN_EVENTS:-17500}"
    cp "$scr/mg/mg.log" "$res/generation_mg.log" 2>/dev/null
    cp "$scr/mg/cpu_samples.txt" "$res/generation_cpu_samples.txt" 2>/dev/null
    ;;
crosscheck)
    # The imported ledger row (6,517 events per node-hour) was measured on another input
    # file with 16 processes x 8 threads x 32 events. Repeat that layout on that file.
    x="${G5_XCHECK_INPUT:?set G5_XCHECK_INPUT to the HepMC3 file of the imported measurement}"
    bench single-thread --input "$x" --result "$res/xcheck_single_thread.json" --out-dir "$scr/t1" --events 16 \
        --label "input of the imported row"
    bench throughput --input "$x" --result "$res/xcheck_throughput_16x8.json" --out-dir "$scr/thr" \
        --procs 16 --threads 8 --events-per-proc 32 --label "input and layout of the imported row"
    ;;
*)
    # Any role of the baseline job can be repeated here.
    exec bash "$G5_REPO_DIR/bench/jobs/baseline_role.sh" "$role" "$res"
    ;;
esac
stamp "role $role done"
