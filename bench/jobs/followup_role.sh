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

check="$G5_REPO_DIR/bench/jobs/check_build.sh"

case "$role" in
profile)
    # Sources go to node-local disk first: configuring and compiling from the shared file
    # system took three times as long.
    mkdir -p /tmp/g5src
    [ -d /tmp/g5src/geant4-v11.3.2 ] || tar -xzf "$src/geant4.tar.gz" -C /tmp/g5src
    [ -d /tmp/g5src/DD4hep ] || (cd "$src" && tar -cf - --exclude=.git DD4hep) | tar -xf - -C /tmp/g5src
    src=/tmp/g5src
    export G5_G4_SOURCE="$src/geant4-v11.3.2"
    bash "$G5_REPO_DIR/bench/perf_profile.sh" "$res" 16 2
    # Reference for the build checks: the image build, one thread. It runs next to the
    # Geant4 build; only its output matters, not its speed.
    stamp "reference run on the image build (background) and Geant4 from source"
    bash "$check" stock "$res" > "$res/check_stock.log" 2>&1 &
    ref_pid=$!
    t0=$(date +%s)
    inimage "$G5_REPO_DIR/stack/build_geant4.sh" "$src/geant4-v11.3.2" /tmp/g5build/geant4 \
        /tmp/g5install/geant4-11.3.2-stock > "$res/build_geant4.log" 2>&1
    echo "build_geant4 rc=$? wall_s=$(( $(date +%s) - t0 ))" | tee "$res/build_geant4.status"
    wait $ref_pid
    cat "$res/check_stock.log"
    export G5_G4_PREFIX=/tmp/g5install/geant4-11.3.2-stock
    stamp "check of the Geant4 build (background) and DD4hep from source"
    G5_CHECK_CORE=121 bash "$check" g4src "$res" "$res/fingerprint_stock.json" > "$res/check_g4src.log" 2>&1 &
    g4_pid=$!
    t0=$(date +%s)
    inimage "$G5_REPO_DIR/stack/build_dd4hep.sh" "$src/DD4hep" /tmp/g5build/dd4hep \
        /tmp/g5install/dd4hep-a3fdbc43-g4src > "$res/build_dd4hep.log" 2>&1
    echo "build_dd4hep rc=$? wall_s=$(( $(date +%s) - t0 ))" | tee "$res/build_dd4hep.status"
    wait $g4_pid
    cat "$res/check_g4src.log"
    export G5_DD4HEP_PREFIX=/tmp/g5install/dd4hep-a3fdbc43-g4src
    stamp "check of the DD4hep build"
    G5_CHECK_CORE=122 bash "$check" dd4hepsrc "$res" "$res/fingerprint_stock.json" 2>&1 | tee "$res/check_dd4hepsrc.log"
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
longrun)
    # One run at production scale: 16 x 8, 1,024 events per process (all processes simulate
    # the golden events, each with its own seed). About an hour. It gives the long-run rate
    # directly, without the start-up and end-of-run effects of the short repeats.
    bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_longrun.json" --out-dir "$scr/longrun" \
        --procs 16 --threads 8 --events-per-proc 1024 --same-events --seed 3001 --label "stock 16x8 long run"
    mkdir -p "$res/plugin_longrun" && for d in "$scr"/longrun/*/; do cp "$d/bench.json" "$res/plugin_longrun/$(basename "$d").json"; done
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
